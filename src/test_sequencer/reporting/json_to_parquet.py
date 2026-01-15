import json
from pathlib import Path
from enum import Enum
from typing import Dict, Any, List
import pandas as pd

from test_sequencer.reporting import REPORT_DIR


def convert_controlled_keys(column_name: str, value):
    """
    Convert values based on fully-qualified flattened column name.
    """

    controlled_suffixes = {
        "_threshold": str,
        "_measured_value": str,
    }

    for suffix, converter in controlled_suffixes.items():
        if column_name.endswith(suffix):
            return converter(value)

    return value


class ReportLevels(Enum):
    TEST = "test"
    SEQUENCE = "sequence"
    STEP = "step"
    ASSERTION = "assertion"


def flatten_dict(
    d: dict,
    level: str,
    parent_key: str | None = None,
    sep: str = "_"
) -> dict:
    """
    Flattens a dict and prefixes every column with its report level.
    """
    items = {}

    for k, v in d.items():
        if parent_key:
            new_key = f"{parent_key}{sep}{k}"
        else:
            new_key = f"{level}{sep}{k}"

        if isinstance(v, dict):
            items.update(
                flatten_dict(
                    d=v,
                    level=level,
                    parent_key=new_key,
                    sep=sep
                )
            )
        else:
            items[new_key] = convert_controlled_keys(new_key, v)

    return items

def flatten_test_json_to_assertions(json_path: str | Path) -> pd.DataFrame:
    """
    Flattens a test result JSON file to assertion-level rows.
    """

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    rows: List[Dict[str, Any]] = []

    test_block = data.get("test", {})
    test_ctx = flatten_dict(test_block, level=ReportLevels.TEST.value)
    test_ctx.pop("test_sequences", None)

    for seq in test_block.get("sequences", []):
        seq_ctx = flatten_dict(seq, level=ReportLevels.SEQUENCE.value)
        seq_ctx.pop("sequence_steps", None)

        for step in seq.get("steps", []):
            step_ctx = flatten_dict(step, level=ReportLevels.STEP.value)
            step_ctx.pop("step_assertions", None)

            for assertion in step.get("assertions", []):
                assertion_ctx = flatten_dict(
                    assertion,
                    level=ReportLevels.ASSERTION.value
                )

                row = {}
                row.update(test_ctx)
                row.update(seq_ctx)
                row.update(step_ctx)
                row.update(assertion_ctx)

                rows.append(row)

    return pd.DataFrame(rows)

# Write parquet

def write_assertions_parquet(
    json_path: str | Path,
    parquet_path: str | Path
):
    df = flatten_test_json_to_assertions(json_path)

    if df.empty:
        raise ValueError("No assertion data found in JSON")

    df.to_parquet(
        parquet_path,
        engine="pyarrow",
        index=False
    )

    return parquet_path


if __name__ == "__main__":
    json_path = REPORT_DIR / "report.json"
    parquet_path = REPORT_DIR / "report.parquet"
    write_assertions_parquet(
        json_path=json_path,
        parquet_path=parquet_path,
    )
