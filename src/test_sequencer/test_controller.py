import asyncio
import logging
import sys
import traceback
from pathlib import Path
from types import SimpleNamespace, TracebackType
from typing import Any, Dict, List, Optional, Tuple, Type, Union

from test_sequencer import sequence_step
from test_sequencer.exceptions import EndTest
from test_sequencer.reporting import REPORT_DIR
from test_sequencer.reporting.report_generator import (
    export_test_result_to_json,
)

_ExcInfo = Tuple[Optional[Type[BaseException]], Optional[BaseException], Optional[TracebackType]]

logger = logging.getLogger(__name__)


class TestResult:
    def __init__(self, name: str, serial_number: str):
        self.test_name = name
        self.passing = True
        self.sequences: List[sequence_step.SequenceResult] = []
        self.serial_number = serial_number
        self.drawing_number = "example_drawing_number"
        self.drawing_rev = "A"

    def add_sequence(self, seq):
        self.sequences.append(seq)
        if not seq.passing:
            self.passing = False


class Test:
    _instance: Optional["Test"] = None

    name: str
    result: TestResult
    _current_step: Any
    _sequences: list
    _contexts: list
    ctx: SimpleNamespace
    _store: Dict[str, Any]
    _text_report_path: Path
    _json_report_path: Path
    _current_sequence: Optional[sequence_step.SequenceResult]

    def __new__(cls):
        if cls._instance is None:
            raise RuntimeError("Test has not been created yet. " "Call Test.create(...) first.")
        return cls._instance

    def __init__(self):
        pass

    @classmethod
    def create(
        cls,
        name: str = "Test",
        report_dir: Union[str, Path] = REPORT_DIR,
        serial_number: str = "no_serial_number",
        context=None,
    ) -> "Test":
        if cls._instance is not None:
            raise RuntimeError("Test already created")

        self = super().__new__(cls)
        cls._instance = self

        report_dir = Path(report_dir)

        self.name = name.replace(" ", "_")
        self.result = TestResult(name, serial_number=serial_number)
        self._current_step = None
        self._sequences = []
        self._contexts = (
            [context] if context is not None and not isinstance(context, list) else (context or [])
        )
        self.ctx = SimpleNamespace()
        self._store = {}
        self._text_report_path = (
            report_dir
            / f"test_report_{self.name}_{self.result.serial_number.replace(' ', '_')}.txt"
        )
        self._json_report_path = (
            report_dir
            / f"test_report_{self.name}_{self.result.serial_number.replace(' ', '_')}.json"
        )

        self._initialize_report()
        logger.info(f"report location: {self._text_report_path}")
        return self

    @classmethod
    def destroy(cls):
        if cls._instance:
            del cls._instance
        cls._instance = None

    def _initialize_report(self):
        with open(self._text_report_path, "w") as report:
            report.close()

    def _report_line(self, line: str):
        with open(self._text_report_path, "a") as report:
            report.write(line + "\n")

    def register_sequence(self, fn):
        self._sequences.append(fn)

    def run(self):
        """Synchronous entry point. Runs the test in a new event loop."""
        try:
            asyncio.run(self._run())
        finally:
            Test.destroy()

    async def run_async(self):
        """Async entry point. Use when already inside a running event loop."""
        try:
            await self._run()
        finally:
            Test.destroy()

    async def _run(self):
        # Test-level setup
        test_entered = []
        test_setup_failed = False

        for cm_or_factory in self._contexts:
            try:
                cm = sequence_step._resolve_cm(cm_or_factory)
                await sequence_step._enter_cm(cm)
                test_entered.append(cm)
            except Exception:
                self.result.passing = False
                seq = sequence_step.SequenceResult("test_setup")
                seq.start()
                s = sequence_step.StepResult("test_setup_failed")
                s.start()
                s.fail("Test setup failed:\n" + traceback.format_exc())
                s.end()
                seq.add_step(s)
                seq.end()
                self.result.add_sequence(seq)
                test_setup_failed = True
                break

        if not test_setup_failed:
            for seq_fn in self._sequences:
                end_test_flag = False
                seq_result = sequence_step.SequenceResult(seq_fn.__name__)
                self._current_sequence: Optional[sequence_step.SequenceResult] = seq_result
                seq_result.start()

                seq_contexts = getattr(seq_fn, "_contexts", [])
                entered = []
                body_exc_info: _ExcInfo = (None, None, None)

                try:
                    # Sequence-level setup
                    seq_setup_failed = False
                    for cm_or_factory in seq_contexts:
                        try:
                            cm = sequence_step._resolve_cm(cm_or_factory)
                            await sequence_step._enter_cm(cm)
                            entered.append(cm)
                        except Exception:
                            seq_result.passing = False
                            s = sequence_step.StepResult("sequence_setup")
                            s.start()
                            s.fail("Setup failed:\n" + traceback.format_exc())
                            s.end()
                            seq_result.add_step(s)
                            seq_setup_failed = True
                            break

                    if not seq_setup_failed:
                        try:
                            await seq_fn()
                        except sequence_step.StopSequence:
                            seq_result.passing = False
                            s = sequence_step.StepResult("sequence aborted")
                            s.fail("Sequence aborted early")
                            seq_result.add_step(s)
                            body_exc_info = sys.exc_info()
                        except EndTest as e:
                            seq_result.passing = False
                            s = sequence_step.StepResult("manual end test")
                            s.start()
                            s.fail(str(e))
                            s.end()
                            seq_result.add_step(s)
                            end_test_flag = True
                            body_exc_info = sys.exc_info()
                        except Exception:
                            seq_result.passing = False
                            s = sequence_step.StepResult("sequence_exception")
                            s.fail(traceback.format_exc())
                            seq_result.add_step(s)
                            body_exc_info = sys.exc_info()

                    # Sequence-level teardown
                    for cm in reversed(entered):
                        try:
                            await sequence_step._exit_cm(cm, *body_exc_info)
                        except Exception:
                            seq_result.passing = False
                            s = sequence_step.StepResult("sequence_teardown")
                            s.start()
                            s.fail("Teardown failed:\n" + traceback.format_exc())
                            s.end()
                            seq_result.add_step(s)

                finally:
                    seq_result.end()
                    self.result.add_sequence(seq_result)
                    self._current_sequence = None
                    if end_test_flag:
                        break
                    if not seq_result.passing and getattr(seq_fn, "_end_test_on_fail", False):
                        break

        # Test-level teardown
        for cm in reversed(test_entered):
            try:
                await sequence_step._exit_cm(cm, None, None, None)
            except Exception:
                self.result.passing = False
                seq = sequence_step.SequenceResult("test_teardown")
                seq.start()
                s = sequence_step.StepResult("test_teardown_failed")
                s.start()
                s.fail("Test teardown failed:\n" + traceback.format_exc())
                s.end()
                seq.add_step(s)
                seq.end()
                self.result.add_sequence(seq)

        self._print_report()

    def end(self, reason: Optional[str] = None, failing: bool = True):
        """End the test immediately. Can be called from a step or sequence."""
        if failing:
            self.result.passing = False
        raise EndTest(reason or "Test ended early")

    def _print_report(self):
        self._report_line("\n" + "=" * 80)
        self._report_line(
            f"TEST: {self.result.test_name} -> {'pass' if self.result.passing else 'fail'}"
        )
        self._report_line("=" * 80)

        for seq in self.result.sequences:
            self._report_line(f"\nSEQUENCE: {seq.name} -> {'pass' if seq.passing else 'fail'}")
            self._report_line(f"  START    : {seq.start_time}")
            self._report_line(f"  END      : {seq.end_time}")
            self._report_line(f"  DURATION : {seq.duration_s:.3f}s")

            for step in seq.steps:
                self._report_line(f"  STEP: {step.name}")
                self._report_line(f"    PASSING   : {step.passing}")
                self._report_line(f"    START    : {step.start_time}")
                self._report_line(f"    END      : {step.end_time}")
                if step.duration_s is None:
                    self._report_line("    DURATION : N/A")
                else:
                    self._report_line(f"    DURATION : {step.duration_s:.3f}s")

                if step.measurements:
                    self._report_line("    MEASUREMENTS:")
                    for k, v in step.measurements.items():
                        self._report_line(f"      {k}: {v}")

                if step.logs:
                    self._report_line("    LOGS:")
                    for log in step.logs:
                        self._report_line(f"      - {log}")
                if step.assertions:
                    self._report_line("    ASSERTIONS:")
                    for assertion in step.assertions:
                        self._report_line(f"      - NAME      : {assertion.get('name')}")
                        self._report_line(f"        TYPE      : {assertion.get('type')}")
                        self._report_line(f"        MEASURED  : {assertion.get('measured_value')}")
                        self._report_line(f"        THRESHOLD : {assertion.get('threshold')}")
                        self._report_line(
                            f"        PASS      : {assertion.get('passing_assertion')}"
                        )
                if step.error:
                    self._report_line("    ERROR:")
                    self._report_line(step.error)

        self._report_line("\n" + "=" * 80)
        self._report_line("END OF TEST")
        self._report_line("=" * 80)

        export_test_result_to_json(test=self, filepath=str(self._json_report_path))