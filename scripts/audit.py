#!/usr/bin/env python3
"""Rank a frozen frame and compare recorded numerical claims. Python 3.9+."""

import argparse
import csv
import hashlib
import io
import json
import re
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORTALS = ("NEON", "USGS")
STATUSES = ("agrees", "differs", "uncheckable", "rounding_boundary")
SALT = "websci27-ci-v1"
OUTFIELDS = [
    "claim_id",
    "cohort",
    "portal",
    "unit_id",
    "measure",
    "unit",
    "prose_value",
    "display_normalized",
    "page_result",
    "page_gap",
    "replay_status",
    "replay_normalized",
    "replay_vs_prose",
    "replay_vs_display",
]


def read(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def csvtext(rows, fields):
    f = io.StringIO(newline="")
    w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return f.getvalue()


def emit(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.encode("utf-8"))


def dec(s):
    try:
        d = Decimal(str(s))
    except (ValueError, InvalidOperation) as e:
        raise ValueError(f"Invalid number {s!r}") from e
    if not d.is_finite():
        raise ValueError(f"Nonfinite number {s!r}")
    return d


def norm(s, source_unit, target_unit):
    if s == "":
        return None
    d = dec(s)
    if source_unit == target_unit and target_unit:
        return d
    if source_unit == "fraction" and target_unit == "%":
        return d * 100
    if source_unit == "%" and target_unit == "fraction":
        return d / 100
    raise ValueError(f"Declare common units for {source_unit!r} and {target_unit!r}.")


def compare(x, y, places, exact=False):
    if x is None or y is None:
        return "uncheckable"
    if exact:
        return "agrees" if x == y else "differs"
    gap = abs(x - y)
    tol = Decimal("0.5").scaleb(-int(places))
    if gap == tol:
        return "rounding_boundary"
    return "agrees" if gap < tol else "differs"


def number(d):
    return "" if d is None else format(d, "f")


def rank(eligible, excluded, target):
    if target < 1:
        raise ValueError("Target per portal must be positive")
    seen = set()
    urls = set()
    ordered = []
    for row in eligible:
        k = row["unit_id"]
        url = row["canonical_url"].strip()
        if not k or not url or row["portal"] not in PORTALS:
            raise ValueError("Missing unit, URL or supported portal")
        if k in seen or url in urls:
            raise ValueError(f"Duplicate or mirror in frame: {k}")
        seen.add(k)
        urls.add(url)
        if row["eligibility"] not in ("include", "exclude", "unknown"):
            raise ValueError(f"Invalid eligibility: {k}")
        if row["eligibility"] != "include" and not row["reason"].strip():
            raise ValueError(f"Record screening reason: {k}")
        if k in excluded or url in excluded:
            continue
        if row["eligibility"] != "include":
            continue
        digest = hashlib.sha256((SALT + "|" + url).encode()).hexdigest()
        ordered.append((row["portal"], digest, k, url))
    ranked = []
    counts = Counter()
    for p, h, k, url in sorted(ordered):
        counts[p] += 1
        n = counts[p]
        ranked.append(
            dict(
                portal=p,
                rank=n,
                unit_id=k,
                canonical_url=url,
                sha256_rank=h,
                main=int(n <= target),
                replay_planned=int(n <= min(2, target)),
            )
        )
    return ranked


def judge(r, replay):
    if r["portal"] not in PORTALS or r["cohort"] not in ("main", "discovery"):
        raise ValueError("Unknown cohort/portal")
    if (
        not r["source_url"].startswith("https://")
        or not r["locator"]
        or not r["unit_id"]
        or not r["evidence_note"]
    ):
        raise ValueError(f"Missing source details for {r['claim_id']}")
    exact = r["prose_places"] == "exact"
    if not exact and not re.fullmatch(r"[0-9]{1,2}", r["prose_places"]):
        raise ValueError("Declare decimal places or exact")
    p = dec(r["prose_value"])
    d = norm(r["display_value"], r["display_unit"], r["unit"])
    status = (replay or {}).get("status", "not_attempted")
    if status not in ("not_attempted", "blocked", "reexecuted"):
        raise ValueError("Invalid replay status")
    v = None
    if status == "blocked" and not replay["note"].strip():
        raise ValueError("Blocked replays require a reason")
    if status == "reexecuted":
        if not all(
            replay[k].strip() for k in ("value", "unit", "script", "environment", "note")
        ) or not re.fullmatch(r"[0-9a-f]{64}", replay["input_sha256"]):
            raise ValueError(
                "A replay needs its value, unit, code, input fingerprint, environment and note"
            )
        v = norm(replay["value"], replay["unit"], r["unit"])
    if replay and status != "reexecuted" and replay["value"]:
        raise ValueError("Only re-executions may supply values")
    # A display may itself be rounded, e.g. 0.1475; compare the rerun in display units and precision.
    cmpdisplay = "uncheckable"
    if d is not None and v is not None:
        raw = norm(replay["value"], replay["unit"], r["display_unit"])
        display_places = -dec(r["display_value"]).as_tuple().exponent
        cmpdisplay = compare(
            dec(r["display_value"]), raw, display_places, exact and r["unit"] == r["display_unit"]
        )
    return {
        **{k: r[k] for k in OUTFIELDS[:7]},
        "display_normalized": number(d),
        "page_result": compare(p, d, r["prose_places"], exact),
        "page_gap": number(None if d is None else abs(p - d)),
        "replay_status": status,
        "replay_normalized": number(v),
        "replay_vs_prose": compare(p, v, r["prose_places"], exact),
        "replay_vs_display": cmpdisplay,
    }


def write_reports(root, target=6):
    root = Path(root)
    paths = [
        root / x
        for x in (
            "data/frames/frames.csv",
            "data/frames/candidates.csv",
            "data/discovery_units.csv",
            "data/claims/claims.csv",
            "data/claims/replays.csv",
        )
    ]
    _, candidates, hold, claims, runs = map(read, paths)
    known = {x[k] for x in hold for k in ("unit_id", "url")}
    ordered = rank(candidates, known, target)
    expected = {r["unit_id"]: r for r in ordered if r["main"]}
    if len({r["claim_id"] for r in claims}) != len(claims) or any(
        not r["claim_id"] for r in claims
    ):
        raise ValueError("Claim IDs must be nonempty and unique")
    byid = {r["claim_id"]: r for r in runs}
    if len(byid) != len(runs) or not set(byid) <= set(r["claim_id"] for r in claims):
        raise ValueError("Duplicate or unknown replay ID")
    main_seen = set()
    rows = []
    for r in claims:
        if r["cohort"] == "main":
            unit = r["unit_id"]
            chosen = expected.get(unit)
            if not re.fullmatch(r"[0-9a-f]{64}", r.get("page_sha256", "")) or not re.fullmatch(
                r"\d{4}-\d{2}-\d{2}", r.get("snapshot_date", "")
            ):
                raise ValueError("Main entries need a dated page fingerprint")
            if (
                unit in main_seen
                or unit in known
                or r["source_url"] in known
                or not chosen
                or chosen["portal"] != r["portal"]
                or chosen["canonical_url"] != r["source_url"]
            ):
                raise ValueError(
                    f"Main unit not unique in the selected frame or URL differs: {unit}"
                )
            main_seen.add(unit)
        rows.append(judge(r, byid.get(r["claim_id"])))
    ordkeys = [
        "portal",
        "rank",
        "unit_id",
        "canonical_url",
        "sha256_rank",
        "main",
        "replay_planned",
    ]
    emit(root / "results/ranked_frame.csv", csvtext(ordered, ordkeys))
    emit(root / "results/claims.csv", csvtext(rows, OUTFIELDS))
    counts = Counter(r["page_result"] for r in rows if r["cohort"] == "main")
    missing = len(expected) - len(main_seen)
    summary = {
        "selected_main": len(expected),
        "main_coded": len(main_seen),
        "main_pending": missing,
        "discovery_claims": sum(r["cohort"] == "discovery" for r in rows),
        "main_page_outcomes": {k: counts[k] for k in STATUSES},
        "main_replay_planned": sum(r["replay_planned"] for r in ordered),
        "main_reexecuted": sum(
            r["cohort"] == "main" and r["replay_status"] == "reexecuted" for r in rows
        ),
        "main_blocked": sum(
            r["cohort"] == "main" and r["replay_status"] == "blocked" for r in rows
        ),
        "screening": dict(sorted(Counter(r["eligibility"] for r in candidates).items())),
    }
    by_portal = {}
    for portal in PORTALS:
        selected = {u for u, e in expected.items() if e["portal"] == portal}
        planned = {u for u in selected if expected[u]["replay_planned"]}
        rr = [r for r in rows if r["cohort"] == "main" and r["portal"] == portal]
        replay_rr = [r for r in rr if r["unit_id"] in planned]
        pg = Counter(r["page_result"] for r in rr)
        rs = Counter(r["replay_status"] for r in replay_rr)
        raw = Counter(r["replay_vs_prose"] for r in replay_rr if r["replay_status"] == "reexecuted")
        by_portal[portal] = {
            "listed": sum(r["portal"] == portal for r in candidates),
            "eligible": sum(r["portal"] == portal for r in ordered),
            "selected": len(selected),
            "coded": len(rr),
            **{k: pg[k] for k in STATUSES},
            "planned": len(planned),
            "completed": rs["reexecuted"],
            "blocked": rs["blocked"],
            "not_attempted": len(planned) - rs["reexecuted"] - rs["blocked"],
            "raw_agrees": raw["agrees"],
            "raw_differs": raw["differs"],
            "raw_boundary": raw["rounding_boundary"],
        }
    summary["by_portal"] = by_portal
    emit(root / "results/summary.json", json.dumps(summary, indent=2) + "\n")
    if not expected:
        tex = "No main-sample tutorials have been selected. The discovery example is reported separately.\n"
    elif missing:
        tex = f"Main-sample coding is incomplete ({len(main_seen)} of {len(expected)} selected tutorials).\n"
    else:
        table = [
            r"\begin{table}[t]",
            r"\caption{Catalog screening and page agreement. Each selected tutorial contributes one claim.}",
            r"\label{tab:main}",
            r"\centering",
            r"\small",
            r"\begin{tabular}{lrr}",
            r"\toprule",
            r"Outcome & NEON & USGS \\",
            r"\midrule",
        ]
        for label, key in [
            ("URLs listed", "listed"),
            ("Eligible tutorials", "eligible"),
            ("Tutorials audited", "selected"),
            (None, None),
            ("Page agrees", "agrees"),
            ("Page differs", "differs"),
            ("Page uncheckable", "uncheckable"),
            ("Rounding boundary", "rounding_boundary"),
        ]:
            if key is None:
                table.append(r"\midrule")
            else:
                table.append(
                    label + " & " + " & ".join(str(by_portal[p][key]) for p in PORTALS) + r" \\"
                )
        table.extend([r"\bottomrule", r"\end{tabular}", r"\end{table}"])
        tex = "\n".join(table) + "\n"
    emit(root / "exports/main_table.tex", tex)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--target-per-portal", type=int, default=6)
    args = parser.parse_args()
    print(json.dumps(write_reports(args.root, args.target_per_portal), indent=2))
