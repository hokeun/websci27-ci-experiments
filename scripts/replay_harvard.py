#!/usr/bin/env python3
"""Recompute the missing-temperature count from the linked teaching archive."""

import argparse
import csv
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile
from zoneinfo import ZoneInfo

from audit import emit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--receipt", required=True, type=Path)
    args = parser.parse_args()
    record = json.loads(args.record.read_text())
    digest = sha256(args.archive.read_bytes()).hexdigest()
    if digest != record["storage"]["archive_sha256"]:
        parser.error("Archive fingerprint differs from the case record")
    with ZipFile(args.archive) as archive:
        content = archive.read(record["storage"]["member"])

    selection = record["analysis"]
    zone = ZoneInfo(selection["timezone"])
    start = datetime.fromisoformat(selection["first_local_timestamp"])
    stop = datetime.fromisoformat(selection["end_exclusive_local_timestamp"])
    end_of_day = selection["end_of_day_suffix"]
    candidate_rows = nonexistent = missing = missing_excluding_nonexistent = 0
    for row in csv.DictReader(io.StringIO(content.decode("utf-8"), newline="")):
        label = row[selection["timestamp_field"]]
        if label.endswith(end_of_day):
            stamp = datetime.fromisoformat(label.removesuffix(end_of_day)) + timedelta(days=1)
        else:
            stamp = datetime.fromisoformat(label)
        if not start <= stamp < stop:
            continue
        candidate_rows += 1
        local = stamp.replace(tzinfo=zone)
        valid = local.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None) == stamp
        nonexistent += not valid
        is_missing = row[selection["value_field"]].strip() in selection["missing_values"]
        missing += is_missing
        missing_excluding_nonexistent += valid and is_missing
    result = {
        "archive_sha256": digest,
        "observation_csv_sha256": sha256(content).hexdigest(),
        "case_record_sha256": sha256(args.record.read_bytes()).hexdigest(),
        "local_timestamp_window_rows": candidate_rows,
        "nonexistent_eastern_time_rows": nonexistent,
        "missing_when_preserving_all_local_labels": missing,
        "rows_after_excluding_nonexistent_local_times": candidate_rows - nonexistent,
        "missing_after_excluding_nonexistent_local_times": missing_excluding_nonexistent,
    }
    emit(args.receipt, json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
