#!/usr/bin/env python3
"""Recompute the two selected USGS quantities from observation rows."""

import argparse
import csv
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json
from pathlib import Path
import sys

from audit import emit


PHOSPHORUS = "Phosphorus as phosphorus, water, filtered"
PHOSPHORUS_SITE = "USGS-04183500"
DISCHARGE_SITE = "USGS-02037500"


def filtered_phosphorus(path):
    with path.open(newline="", encoding="utf-8-sig") as f:
        table = csv.DictReader(f)
        if not {"Result_CharacteristicUserSupplied", "Location_Identifier"} <= set(table.fieldnames or []):
            raise ValueError("Expected a USGS samples results table")
        observations = list(table)
    if any(row["Location_Identifier"] != PHOSPHORUS_SITE or row["Result_CharacteristicUserSupplied"] != PHOSPHORUS
           for row in observations):
        raise ValueError("Result rows include an unexpected station or characteristic")
    keys = [row.get("Result_MeasureIdentifier") for row in observations]
    if all(keys) and len(keys) != len(set(keys)):
        raise ValueError("Expected distinct result identifiers")
    return {
        "value": str(len(observations)), "unit": "count", "denominator_rows": len(observations),
        "selection": f"{PHOSPHORUS_SITE}, {PHOSPHORUS}, all returned result rows",
        "change_dates": sorted({row["LastChangeDate"] for row in observations if row.get("LastChangeDate")}),
    }


def january_discharge(path):
    payload = json.loads(path.read_text())
    if any(link["rel"] == "next" for link in payload.get("links", [])):
        raise ValueError("Daily data response has uncollected pages")
    start, end = date(2024, 1, 1), date(2024, 1, 31)
    observations = [row["properties"] for row in payload["features"]]
    days = [date.fromisoformat(row["time"]) for row in observations]
    if len(set(days)) != len(days) or not all(start <= day <= end for day in days):
        raise ValueError("Expected distinct observations within the January 2024 interval")
    fields = ("monitoring_location_id", "parameter_code", "statistic_id", "unit_of_measure")
    if any(tuple(row[k] for k in fields) != (DISCHARGE_SITE, "00060", "00003", "ft^3/s") for row in observations):
        raise ValueError("Daily observations differ from the published station, series or unit")
    approved = [row for row in observations if row.get("approval_status", "").lower() == "approved"]
    values = [Decimal(row["value"]) for row in approved]
    if not values or not all(value.is_finite() for value in values):
        raise ValueError("Expected finite daily means for approved observations")
    mean = sum(values) / len(values)
    return {
        "value": str(mean.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)),
        "unit": "ft^3/s", "denominator_rows": len(values), "daily_sum": str(sum(values)),
        "returned_rows": len(days), "calendar_days": (end - start).days + 1,
        "last_modified": sorted({row["last_modified"] for row in approved if row.get("last_modified")}),
        "time_series_ids": sorted({row["time_series_id"] for row in approved}),
        "selection": f"{DISCHARGE_SITE}, 00060/00003, approved daily means, 2024-01-01 through 2024-01-31",
    }


CASES = {"phosphorus": filtered_phosphorus, "discharge": january_discharge}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES)
    parser.add_argument("input", type=Path)
    parser.add_argument("--receipt", required=True, type=Path)
    parser.add_argument("--record", type=Path, help="Verify the augmented record's pinned local copy before calculation")
    args = parser.parse_args()
    digest = sha256(args.input.read_bytes()).hexdigest()
    if args.record:
        record = json.loads(args.record.read_text())
        if record["case"] != args.case or record["storage"]["input_sha256"] != digest:
            parser.error("Observation input differs from the augmented record")
    report = CASES[args.case](args.input)
    report.update(input_sha256=digest, python=sys.version.split()[0],
                  script_sha256=sha256(Path(__file__).read_bytes()).hexdigest())
    if args.record:
        report["record_sha256"] = sha256(args.record.read_bytes()).hexdigest()
    payload = json.dumps(report, indent=2) + "\n"
    emit(args.receipt, payload)
    print(payload, end="")


if __name__ == "__main__":
    main()
