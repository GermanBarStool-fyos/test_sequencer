from datetime import datetime
import traceback
from functools import wraps

from test_sequencer.test_controller import Test, EndTest
from test_sequencer.test_utils import AssertionData


class StopStep(Exception):
    """Fail this step but continue sequence"""


class StopSequence(Exception):
    """Abort the rest of this sequence"""


# --------------------------------------------------------------------------- #
# Results
# --------------------------------------------------------------------------- #

class StepResult:
    def __init__(self, name):
        self.name = name
        self.passing = True
        self.start_time = None
        self.end_time = None
        self.duration_s = None
        self.error = None
        self.logs = []
        self.measurements = {}
        self.assertions = []

    def start(self):
        self.start_time = datetime.now()

    def end(self):
        self.end_time = datetime.now()
        self.duration_s = (self.end_time - self.start_time).total_seconds()

    def log(self, msg):
        self.logs.append(msg)

    def measure(self, key, value):
        self.measurements[key] = value

    def step_assert(self, assertion_data: AssertionData):
        self.assertions.append(assertion_data.to_dict())

    def fail(self, error):
        self.passing = False
        self.error = error


class SequenceResult:
    def __init__(self, name):
        self.name = name
        self.passing = True
        self.start_time = None
        self.end_time = None
        self.duration_s = None
        self.steps = []

    def start(self):
        self.start_time = datetime.now()

    def end(self):
        self.end_time = datetime.now()
        self.duration_s = (self.end_time - self.start_time).total_seconds()

    def add_step(self, step: StepResult):
        self.steps.append(step)
        if not step.passing:
            self.passing = False


# --------------------------------------------------------------------------- #
# Step decorator
# --------------------------------------------------------------------------- #

def step(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        test = Test()
        step_result = StepResult(fn.__name__)
        test._current_step = step_result

        step_result.start()
        try:
            fn(*args, **kwargs)
        except EndTest:
            raise
        except StopStep:
            step_result.fail("Step stopped")
        except StopSequence:
            raise
        except Exception:
            step_result.fail(traceback.format_exc())
        finally:
            step_result.end()
            if test._current_sequence:
                test._current_sequence.add_step(step_result)
            test._current_step = None

    return wrapper


# --------------------------------------------------------------------------- #
# Sequence context manager
# --------------------------------------------------------------------------- #

class Sequence:
    def __init__(self, test: "Test", name: str, setup=None, teardown=None):
        self.test = test
        self.name = name
        self.setup = setup
        self.teardown = teardown

    def __enter__(self):
        self.seq_result = SequenceResult(self.name)
        self.test._current_sequence = self.seq_result
        self.seq_result.start()

        try:
            if self.setup:
                self.setup()
        except StopSequence as e:
            # Record intent but allow teardown to still run
            step = StepResult("sequence_setup_stop")
            step.start()
            step.fail(str(e))
            step.end()
            self.seq_result.add_step(step)
        except Exception:
            step = StepResult("sequence_setup_failure")
            step.start()
            step.fail(traceback.format_exc())
            step.end()
            self.seq_result.add_step(step)

        return self

    def __exit__(self, exc_type, exc, tb):
        try:
            if self.teardown:
                self.teardown()
        except StopSequence as e:
            step = StepResult("sequence_teardown_stop")
            step.start()
            step.fail(str(e))
            step.end()
            self.seq_result.add_step(step)
            raise
        except Exception:
            step = StepResult("sequence_teardown_failure")
            step.start()
            step.fail(traceback.format_exc())
            step.end()
            self.seq_result.add_step(step)
        finally:
            # Only record a sequence-level exception if it didn't come from a step
            if exc and self.test._current_step is None:
                step = StepResult("sequence_exception")
                step.start()
                step.fail("".join(traceback.format_exception(exc_type, exc, tb)))
                step.end()
                self.seq_result.add_step(step)
                self.seq_result.passing = False

            self.seq_result.end()
            self.test.result.add_sequence(self.seq_result)
            self.test._current_sequence = None

        return False  # never swallow exceptions


# --------------------------------------------------------------------------- #
# Helpers for steps
# --------------------------------------------------------------------------- #

def log(msg):
    test = Test()
    if test._current_step:
        test._current_step.log(msg)


def measure(name, value):
    test = Test()
    if test._current_step:
        test._current_step.measure(name, value)


def step_assert(assertion_data: AssertionData):
    test = Test()
    if test._current_step:
        test._current_step.step_assert(assertion_data)
