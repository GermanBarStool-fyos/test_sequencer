import sys
import traceback
from datetime import datetime
from types import TracebackType
from typing import List, Optional, Tuple, Type

from test_sequencer.exceptions import (
    EndTest,
    StopSequence,
    StopStep,
)
from test_sequencer.test_utils import AssertionData


def _get_test():
    """Lazy import to break circular dependency with test_controller."""
    from test_sequencer.test_controller import Test

    return Test()


_ExcInfo = Tuple[Optional[Type[BaseException]], Optional[BaseException], Optional[TracebackType]]


class StepResult:
    def __init__(self, name):
        self.name = name
        self.passing = True
        self.start_time: Optional[datetime] = None
        self.end_time: Optional[datetime] = None
        self.duration_s: Optional[float] = None
        self.error = None
        self.logs: List[str] = []
        self.measurements = {}
        self.assertions = []

    def start(self):
        self.start_time = datetime.now()

    def end(self):
        self.end_time = datetime.now()
        if self.start_time is not None:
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
        self.start_time: Optional[datetime] = None
        self.end_time: Optional[datetime] = None
        self.duration_s: Optional[float] = None
        self.steps = []

    def start(self):
        self.start_time = datetime.now()

    def end(self):
        self.end_time = datetime.now()
        if self.start_time is not None:
            self.duration_s = (self.end_time - self.start_time).total_seconds()
        else:
            self.duration_s = 0

    def add_step(self, step: StepResult):
        self.steps.append(step)
        if not step.passing:
            self.passing = False


def _to_context_list(context):
    if context is None:
        return []
    return context if isinstance(context, list) else [context]


def _resolve_cm(obj):
    """
    Resolve a context manager entry to a ready-to-enter CM instance.

    Pass a callable (lambda or zero-argument function) to get a fresh CM on
    every execution. Pass an already-instantiated CM to reuse the same instance.

    context=lambda: MyDevice()          # fresh instance each run
    context=lambda: powered_dut(psu)    # fresh generator each run
    context=MyDevice()                  # shared instance (used as-is)
    """
    return obj() if callable(obj) else obj


async def _enter_cm(cm):
    """Enter a sync or async context manager."""
    if hasattr(cm, "__aenter__"):
        return await cm.__aenter__()
    return cm.__enter__()


async def _exit_cm(cm, *exc_info):
    """Exit a sync or async context manager."""
    if hasattr(cm, "__aexit__"):
        await cm.__aexit__(*exc_info)
    else:
        cm.__exit__(*exc_info)


def sequence(fn=None, *, context=None, end_test_on_fail=False):
    def decorator(fn):
        test = _get_test()
        contexts = _to_context_list(context)

        async def wrapper():
            return await fn()

        wrapper.__name__ = fn.__name__
        wrapper._contexts = contexts  # type: ignore[attr-defined]
        wrapper._end_test_on_fail = end_test_on_fail  # type: ignore[attr-defined]
        test.register_sequence(wrapper)
        return wrapper

    if fn is not None:
        return decorator(fn)
    return decorator


def step(fn=None, *, context=None, end_test_on_fail=False):
    def decorator(fn):
        test = _get_test()
        contexts = _to_context_list(context)

        async def wrapper(*args, **kwargs):
            step_result = StepResult(fn.__name__)
            test._current_step = step_result
            step_result.start()

            reraise = None
            entered = []

            try:
                # Setup phase
                setup_failed = False
                for cm_or_factory in contexts:
                    try:
                        cm = _resolve_cm(cm_or_factory)
                        await _enter_cm(cm)
                        entered.append(cm)
                    except Exception:
                        step_result.fail("Setup failed:\n" + traceback.format_exc())
                        setup_failed = True
                        break

                exc_info: _ExcInfo = (None, None, None)

                # Body phase
                if not setup_failed:
                    try:
                        await fn(*args, **kwargs)
                    except StopStep:
                        step_result.fail("Step stopped")
                    except (StopSequence, EndTest) as e:
                        reraise = e
                        exc_info = sys.exc_info()
                    except Exception:
                        step_result.fail(traceback.format_exc())
                        exc_info = sys.exc_info()

                # Teardown phase
                for cm in reversed(entered):
                    try:
                        await _exit_cm(cm, *exc_info)
                    except Exception:
                        td_err = "Teardown failed:\n" + traceback.format_exc()
                        if step_result.passing:
                            step_result.fail(td_err)
                        else:
                            step_result.error = (step_result.error or "") + "\n" + td_err

            finally:
                step_result.end()
                test._current_sequence.add_step(step_result)  # type: ignore[union-attr]
                test._current_step = None

            if reraise is not None:
                raise reraise

            if end_test_on_fail and not step_result.passing:
                raise EndTest(f"Step '{fn.__name__}' failed with end_test_on_fail")

        wrapper.__name__ = fn.__name__
        return wrapper

    if fn is not None:
        return decorator(fn)
    return decorator


def log(msg):
    test = _get_test()
    test._current_step.log(msg)


def measure(name, value):
    test = _get_test()
    test._current_step.measure(name, value)


def store(key: str, value):
    """Store a value in the test-scoped data store."""
    test = _get_test()
    test._store[key] = value


def retrieve(key: str):
    """Retrieve a value from the test-scoped data store."""
    test = _get_test()
    return test._store[key]