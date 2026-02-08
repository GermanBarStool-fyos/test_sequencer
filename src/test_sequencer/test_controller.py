import traceback
from typing import Optional, Union
from pathlib import Path
from test_sequencer import sequence_step

from test_sequencer.reporting import REPORT_DIR
from test_sequencer.reporting.report_generator import export_test_result_to_json

class EndTest(Exception):
    """Abort entire test"""

class TestResult:
    def __init__(self, name: str, serial_number: str):
        self.test_name = name
        self.passing = True
        self.sequences = []
        self.serial_number = serial_number
        self.drawing_number = "example_drawing_number"
        self.drawing_rev = "A"


    def add_sequence(self, seq):
        self.sequences.append(seq)
        if seq.passing == False:
            self.passing = False


class Test:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            raise RuntimeError(
                "Test has not been created yet. "
                "Call Test.create(...) first."
            )
        return cls._instance

    def __init__(self):
        # __init__ will be called every time Test() is invoked,
        # but we do NOT want to reinitialize.
        pass

    @classmethod
    def create(
        cls,
        name: str = "Test",
        report_dir: Union[str, Path] = REPORT_DIR,
        serial_number: str = "no_serial_number"
    ):
        if cls._instance is not None:
            raise RuntimeError("Test already created")

        self = super().__new__(cls)
        cls._instance = self

        report_dir = Path(report_dir)

        self.name = name.replace(" ","_")
        self.result = TestResult(name, serial_number=serial_number)
        self._current_step = None
        self._sequences = []
        self._text_report_path = report_dir / f"test_report_{self.name}_{self.result.serial_number.replace(" ","_")}.txt"
        self._json_report_path = report_dir / f"test_report_{self.name}_{self.result.serial_number.replace(" ","_")}.json"

        self._initialize_report()

        return self

    @classmethod
    def stop_test(cls):
        if cls._instance:
            del cls._instance
        cls._instance = None # Optional: set back to None for clarity/safety


    def _initialize_report(self):
        with open(self._text_report_path, "w") as report:
            report.close()

    def _report_line(self, line: str):
        with open(self._text_report_path, "a") as report:
            report.write(line + "\n")

    def register_sequence(self, fn):
        self._sequences.append(fn)

    def start_test(self):
        for seq_fn in self._sequences:
            end_test_flag = False
            seq_result = sequence_step.SequenceResult(seq_fn.__name__)
            self._current_sequence = seq_result

            seq_result.start()

            try:
                seq_fn()
            except sequence_step.StopSequence:
                seq_result.passing = False
                step = sequence_step.StepResult("sequence aborted")
                step.fail("Sequence aborted early")
                seq_result.add_step(step)
            except EndTest as e:
                seq_result.passing = False
                step = sequence_step.StepResult("manual end test")
                step.start()
                step.fail(str(e))
                step.end()
                seq_result.add_step(step)
                end_test_flag = True
            except Exception:
                seq_result.passing = False
                step = sequence_step.StepResult("sequence_exception")
                step.fail(traceback.format_exc())
                seq_result.add_step(step)
            finally:
                seq_result.end()
                self.result.add_sequence(seq_result)
                self._current_sequence = None
                if end_test_flag:
                    break

        self._print_report()

    def end(self, reason: Optional[str] = None, failing: bool = True):
        """
        End the test immediately.

        Can be called from a step or sequence.
        """
        if failing:
            self.result.passing = False

        raise EndTest(reason or "Test ended early")
    
    def _print_report(self):
        self._report_line("\n" + "=" * 80)
        self._report_line(f"TEST: {self.result.test_name} -> {self.result.passing}")
        self._report_line("=" * 80)

        for seq in self.result.sequences:
            self._report_line(f"\nSEQUENCE: {seq.name} -> {seq.passing}")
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
                        self._report_line(f"        PASS      : {assertion.get('passing_assertion')}")
                if step.error:
                    self._report_line("    ERROR:")
                    self._report_line(step.error)

        self._report_line("\n" + "=" * 80)
        self._report_line("END OF TEST")
        self._report_line("=" * 80)

        export_test_result_to_json(test=self, filepath=self._json_report_path)
