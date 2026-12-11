#!/usr/bin/env python3
"""Stage January daily observations from the public USGS site Parquet asset."""

import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path

import pyarrow
from pyarrow import parquet

from audit import emit
from replay_usgs import DISCHARGE_SITE


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--receipt", required=True, type=Path)
    args = parser.parse_args()

    filters = [
        ("monitoring_location_id", "=", DISCHARGE_SITE),
        ("parameter_code", "=", "00060"),
        ("statistic_id", "=", "00003"),
        ("time", ">=", date(2024, 1, 1)),
        ("time", "<=", date(2024, 1, 31)),
    ]
    rows = parquet.read_table(args.source, filters=filters).to_pylist()
    features = [{"properties": row} for row in sorted(rows, key=lambda row: row["time"])]
    staging = json.dumps({"features": features}, default=lambda value: value.isoformat(), sort_keys=True) + "\n"
    emit(args.output, staging)
    record = {
        "raw_parquet_sha256": sha256(args.source.read_bytes()).hexdigest(),
        "input_sha256": sha256(args.output.read_bytes()).hexdigest(),
        "pyarrow": pyarrow.__version__,
        "rows": len(features),
        "selection": [list(item[:2]) + [str(item[2])] for item in filters],
    }
    emit(args.receipt, json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    main()
