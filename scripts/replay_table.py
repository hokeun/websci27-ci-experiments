#!/usr/bin/env python3
"""Recompute a statistic on a local, pinned CSV. A record contains no target result."""

import argparse
import csv
import hashlib
import json
import re
import sys
from decimal import Decimal
from pathlib import Path


def scope_keys(obj, required):
    if not isinstance(obj, dict) or set(obj) != set(required):
        raise ValueError("Unexpected or missing record fields: " + ", ".join(sorted(required)))


def word(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Nonempty text required")
    return value


def run(record, path):
    scope_keys(record, ["acquisition", "exchange", "storage", "analysis"])
    a, e, s, m = [record[k] for k in ("acquisition", "exchange", "storage", "analysis")]
    scope_keys(a, ["product", "site_or_population", "period", "field_unit"])
    scope_keys(e, ["source", "query"])
    scope_keys(s, ["release_or_snapshot", "input_sha256"])
    scope_keys(
        m,
        [
            "filters",
            "operation",
            "column",
            "test_value",
            "missing_values",
            "denominator",
            "output_unit",
            "code_version",
        ],
    )
    for value in [
        *a.values(),
        *e.values(),
        *s.values(),
        m["denominator"],
        m["output_unit"],
        m["code_version"],
    ]:
        word(value)
    if not re.fullmatch(r"[a-f0-9]{64}", s["input_sha256"]):
        raise ValueError("A SHA-256 of the actual computation input is required")
    h = hashlib.sha256(path.read_bytes()).hexdigest()
    if h != s["input_sha256"]:
        raise ValueError("Input fingerprint differs from versioned record")
    op = m["operation"]
    if op not in {"missing_fraction", "value_fraction", "mean", "count"}:
        raise ValueError("Unsupported operation")
    if not isinstance(m["filters"], dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in m["filters"].items()
    ):
        raise ValueError("Filters must be column-to-value strings")
    if not isinstance(m["missing_values"], list) or not all(
        isinstance(x, str) for x in m["missing_values"]
    ):
        raise ValueError("List the missing-value spellings")
    if op in {"missing_fraction", "value_fraction"} and m["output_unit"] not in {"fraction", "%"}:
        raise ValueError("Declare fraction or percent")
    if op == "mean" and m["output_unit"] != a["field_unit"]:
        raise ValueError("A mean retains input units")
    if op == "count" and m["output_unit"] != "count":
        raise ValueError("Count unit required")
    if op == "value_fraction" and not isinstance(m["test_value"], str):
        raise ValueError("Provide the categorical value being counted")
    if op != "value_fraction" and m["test_value"] is not None:
        raise ValueError("Unused test_value must be null")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        ds = csv.DictReader(stream)
        cols = ds.fieldnames or []
        if len(cols) != len(set(cols)):
            raise ValueError("Duplicate column names")
        needed = set(m["filters"])
        if op != "count":
            needed.add(word(m["column"]))
        if not needed <= set(cols):
            raise ValueError("Input columns are missing")
        selected = []
        for row in ds:
            if None in row or None in row.values():
                raise ValueError("Malformed CSV row")
            if all(row[k] == v for k, v in m["filters"].items()):
                selected.append(row.get(m["column"], ""))
    n = len(selected)
    denominator = n
    if op == "mean" and m["denominator"] != "selected_nonmissing_rows":
        raise ValueError("Mean uses nonmissing selected rows")
    if op != "mean" and m["denominator"] != "all_selected_rows":
        raise ValueError("The fraction/count uses all selected rows")
    if op == "count":
        out = Decimal(n)
    elif op == "mean":
        values = [Decimal(x) for x in selected if x not in m["missing_values"]]
        if not values or not all(x.is_finite() for x in values):
            raise ValueError("No finite mean available")
        denominator = len(values)
        out = sum(values) / denominator
    else:
        if not n:
            raise ValueError("Empty fraction denominator")
        count = (
            sum(x in m["missing_values"] for x in selected)
            if op == "missing_fraction"
            else sum(x == m["test_value"] for x in selected)
        )
        out = Decimal(count) / n * (100 if m["output_unit"] == "%" else 1)
    return {
        "statistic": op,
        "computed_value": str(out),
        "unit": m["output_unit"],
        "selected_rows": n,
        "denominator_rows": denominator,
        "input_sha256": h,
        "record_sha256": hashlib.sha256(
            json.dumps(record, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "python": sys.version.split()[0],
        "release_or_snapshot": s["release_or_snapshot"],
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("record", type=Path)
    p.add_argument("csv", type=Path)
    p.add_argument("--receipt", type=Path)
    q = p.parse_args()
    try:
        result = (
            json.dumps(run(json.loads(q.record.read_text()), q.csv), indent=2, sort_keys=True)
            + "\n"
        )
    except Exception as err:
        p.exit(2, "No reconstruction recorded: " + str(err) + "\n")
    if q.receipt:
        q.receipt.parent.mkdir(parents=True, exist_ok=True)
        q.receipt.write_text(result)
    print(result, end="")
