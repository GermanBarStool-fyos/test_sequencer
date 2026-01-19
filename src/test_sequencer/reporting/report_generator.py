import json
from datetime import datetime
from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    from test_sequencer.test_controller import Test

def _dt(dt: Any):
    """Helper: serialize datetime or return None"""
    if isinstance(dt, datetime):
        return dt.isoformat()
    return None


def export_test_result_to_json(test: "Test", filepath: str):
    """
    Serialize the entire TestResult hierarchy to a JSON file.
    """

    test_result = test.result

    data = {
        "test": {
            "name": test_result.test_name,
            "passing": test_result.passing,
            "serial_number": test_result.serial_number,
            "drawing_number": test_result.drawing_number,
            "drawing_rev": test_result.drawing_rev,
            "sequences": []
        }
    }

    for seq in test_result.sequences:
        seq_data = {
            "name": seq.name,
            "passing": seq.passing,
            "start_time": _dt(seq.start_time),
            "end_time": _dt(seq.end_time),
            "duration_s": seq.duration_s,
            "steps": []
        }

        for step in seq.steps:
            step_data = {
                "name": step.name,
                "passing": step.passing,
                "start_time": _dt(step.start_time),
                "end_time": _dt(step.end_time),
                "duration_s": step.duration_s,
                "measurements": step.measurements,
                "logs": step.logs,
                "assertions": step.assertions,
                "error": step.error
            }

            seq_data["steps"].append(step_data)

        data["test"]["sequences"].append(seq_data)

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

    return filepath