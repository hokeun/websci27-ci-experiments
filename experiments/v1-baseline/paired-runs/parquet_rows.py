"""Decode all rows and the fields needed for the discharge case; no row predicates."""
import argparse
import csv
import platform
import pyarrow
from pyarrow import parquet

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source")
parser.add_argument("csv")
args = parser.parse_args()
columns = ("monitoring_location_id", "parameter_code", "statistic_id", "unit_of_measure",
           "time_series_id", "time", "value", "approval_status")
table = parquet.read_table(args.source, columns=list(columns))
with open(args.csv, "w", newline="") as stream:
    writer = csv.DictWriter(stream, columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(table.to_pylist())
print(platform.python_version(), pyarrow.__version__, table.num_rows)
