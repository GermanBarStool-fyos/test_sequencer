from datetime import datetime
import traceback
from test_sequencer.test_controller import Test
from test_sequencer.test_utils import AssertionData


class StopStep(Exception):
    """Fail this step but continue sequence"""

class StopSequence(Exception):
    """Abort the rest of this sequence"""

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
        if step.passing == False:
            self.passing = False


def sequence(fn):
    test = Test()
    def wrapper():
        return fn()
    wrapper.__name__ = fn.__name__  # preserve original function name
    test.register_sequence(wrapper)
    return wrapper


def step(fn):
    test = Test()

    def wrapper(*args, **kwargs):
        step_result = StepResult(fn.__name__)
        test._current_step = step_result

        step_result.start()
        try:
            fn(*args, **kwargs)
        except StopStep:
            step_result.fail("Step stopped")
        except Exception:
            step_result.fail(traceback.format_exc())
        finally:
            step_result.end()
            test._current_sequence.add_step(step_result)
            test._current_step = None

    wrapper.__name__ = fn.__name__
    return wrapper


def log(msg):
    test = Test()
    test._current_step.log(msg)


def measure(name, value):
    test = Test()
    test._current_step.measure(name, value)