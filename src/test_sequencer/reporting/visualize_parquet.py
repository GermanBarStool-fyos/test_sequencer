import pandas as pd
from pathlib import Path
from typing import Union
from test_sequencer.reporting import REPORT_DIR

def visualize_parquet(parqeut_file: Union[str, Path], csv_file: Union[str, Path]):
    df = pd.read_parquet(parqeut_file)
    print(df.head())
    df.to_csv(csv_file)

if __name__ == "__main__":
    parquet_file_path = REPORT_DIR / "report.parquet"
    csv_output_path = REPORT_DIR / "report.csv"
    visualize_parquet(parqeut_file=parquet_file_path, csv_file=csv_output_path)
