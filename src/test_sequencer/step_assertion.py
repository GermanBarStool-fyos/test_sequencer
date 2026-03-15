from typing import Any, Callable

from test_sequencer.test_controller import Test
from test_sequencer.test_utils import (
    AssertionData,
    AssertionType,
)


class AssertionFailure(Exception):
    """Exception raised for assertion failures"""

    def __init__(self, assertion_data: AssertionData, message=None):
        if message is None:
            message = (
                f"{assertion_data.name}, type: {assertion_data.type}, "
                f"failed with value of {assertion_data.measured_value}, "
                f"threshold was {assertion_data.threshold}"
            )
        super().__init__(message)
        self.message = message


def _run_assertion(
    *,
    name: str,
    value: Any,
    threshold: Any,
    assertion_type: AssertionType,
    comparator: Callable[[Any, Any], bool],
    error_on_fail: bool,
):
    test = Test()
    step = test._current_step
    step.measure(key=name, value=value)

    try:
        passing = bool(comparator(value, threshold))
    except Exception as e:
        passing = False
        step.log(f"Failure during assertion ({name}): {e}")

    assertion_data = AssertionData(
        name=name,
        type=assertion_type.value,
        measured_value=value,
        threshold=threshold,
        passing_assertion=passing,
    )

    step.step_assert(assertion_data=assertion_data)

    if not passing:
        failure = AssertionFailure(assertion_data)
        step.fail(error=None)
        step.log(failure.message)
        if error_on_fail:
            raise failure


def assert_greater_than(name, value, threshold, error_on_fail=False):
    _run_assertion(
        name=name,
        value=value,
        threshold=threshold,
        assertion_type=AssertionType.GREATER_THAN,
        comparator=lambda v, t: v > t,
        error_on_fail=error_on_fail,
    )


def assert_less_than(name, value, threshold, error_on_fail=False):
    _run_assertion(
        name=name,
        value=value,
        threshold=threshold,
        assertion_type=AssertionType.LESS_THAN,
        comparator=lambda v, t: v < t,
        error_on_fail=error_on_fail,
    )


def assert_between(name, value, threshold, error_on_fail=False):
    _run_assertion(
        name=name,
        value=value,
        threshold=threshold,
        assertion_type=AssertionType.BETWEEN,
        comparator=lambda v, t: t[0] < v < t[1],
        error_on_fail=error_on_fail,
    )


def assert_equal_to(name, value, threshold, error_on_fail=False):
    _run_assertion(
        name=name,
        value=value,
        threshold=threshold,
        assertion_type=AssertionType.EQUAL_TO,
        comparator=lambda v, t: v == t,
        error_on_fail=error_on_fail,
    )


def assert_not_equal_to(name, value, threshold, error_on_fail=False):
    _run_assertion(
        name=name,
        value=value,
        threshold=threshold,
        assertion_type=AssertionType.NOT_EQUAL_TO,
        comparator=lambda v, t: v != t,
        error_on_fail=error_on_fail,
    )


def assert_is(name, value, threshold, error_on_fail=False):
    _run_assertion(
        name=name,
        value=value,
        threshold=threshold,
        assertion_type=AssertionType.IS,
        comparator=lambda v, t: v is t,
        error_on_fail=error_on_fail,
    )


def assert_is_not(name, value, threshold, error_on_fail=False):
    _run_assertion(
        name=name,
        value=value,
        threshold=threshold,
        assertion_type=AssertionType.IS_NOT,
        comparator=lambda v, t: v is not t,
        error_on_fail=error_on_fail,
    )