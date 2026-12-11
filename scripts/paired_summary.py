"""Summarize the two timed conditions for each prespecified tutorial."""

from collections import Counter
from decimal import Decimal
import json
import re

from audit import PORTALS, ROOT, emit, read

OUTCOMES = ("both", "A_only", "B_only", "neither", "unfinished")


def validate_attempt(attempt):
    status = attempt["attempt_status"]
    if status not in {"reconstructed", "blocked", "not_attempted"}:
        raise ValueError(f"Unknown attempt status: {status}")
    if status == "reconstructed":
        required = (
            "release_or_snapshot",
            "code_or_receipt",
            "unit",
            "denominator",
            "computed_value",
        )
        if not all(attempt[field].strip() for field in required):
            raise ValueError(
                "Completed runs need an identified input, receipt, unit, denominator and value"
            )
        if (
            not re.fullmatch(r"[0-9a-f]{64}", attempt["input_sha256"])
            or not Decimal(attempt["computed_value"]).is_finite()
        ):
            raise ValueError("Completed runs require an input checksum and a finite value")
    elif attempt["computed_value"]:
        raise ValueError("Only completed runs can supply a value")
    elif status == "blocked" and not (
        attempt["reason"].strip() and attempt["blocking_phase"].strip()
    ):
        raise ValueError("Blocked runs require a reason and phase")


def summarize(ranked, claims, attempts):
    selected = {
        row["unit_id"]: row["portal"] for row in ranked if str(row["replay_planned"]) == "1"
    }
    claim_units = {
        row["claim_id"]: row["unit_id"]
        for row in claims
        if row["cohort"] == "main" and row["unit_id"] in selected
    }
    statuses = {}
    for attempt in attempts:
        unit = claim_units.get(attempt["claim_id"])
        condition = attempt["condition"]
        if (
            unit is None
            or selected[unit] != attempt["portal"]
            or condition not in {"A", "B"}
            or attempt["planned"] != "1"
        ):
            raise ValueError("The run does not identify a prespecified case and condition")
        if (unit, condition) in statuses:
            raise ValueError(f"Duplicate run for {unit}, condition {condition}")
        validate_attempt(attempt)
        statuses[unit, condition] = attempt["attempt_status"]

    counts = {portal: Counter() for portal in PORTALS}
    completed = {
        (True, True): "both",
        (True, False): "A_only",
        (False, True): "B_only",
        (False, False): "neither",
    }
    for unit, portal in selected.items():
        baseline = statuses.get((unit, "A"), "not_attempted")
        augmented = statuses.get((unit, "B"), "not_attempted")
        if "not_attempted" in (baseline, augmented):
            outcome = "unfinished"
        else:
            outcome = completed[baseline == "reconstructed", augmented == "reconstructed"]
        counts[portal][outcome] += 1
    return {
        portal: {**{key: totals[key] for key in OUTCOMES}, "planned": sum(totals.values())}
        for portal, totals in counts.items()
    }


def write(root=ROOT):
    summary = summarize(
        read(root / "results/ranked_frame.csv"),
        read(root / "data/claims/claims.csv"),
        read(root / "data/claims/paired_runs.csv"),
    )
    emit(root / "results/paired_summary.json", json.dumps(summary, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    print(json.dumps(write(), indent=2))
