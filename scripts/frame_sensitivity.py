#!/usr/bin/env python3
"""Recompute the frozen tutorial draw under every eligibility assignment to the six uncertain NEON entries."""
import argparse
import csv
import hashlib
import importlib.util
import itertools
import json
from collections import Counter
from pathlib import Path


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def members(rows, field, provider=None):
    return tuple(r["unit_id"] for r in rows
                 if int(r[field]) and (provider is None or r["portal"] == provider))


def agreement_bounds(scenarios_path, claims_path, original_neon, original_usgs):
    """Intersect each stored draw with the frozen page decisions. The entrants have no codes."""
    main = [claim for claim in read_csv(claims_path) if claim["cohort"] == "main"]
    outcomes = {claim["unit_id"]: claim["page_result"] for claim in main}
    original = set(original_neon) | set(original_usgs)
    if set(outcomes) != original or len(main) != len(original):
        raise ValueError("Expected one existing page decision for each original tutorial.")
    if not set(outcomes.values()) <= {"agrees", "differs", "uncheckable"}:
        raise ValueError("Unrecognized page decision.")
    draws = sorted({tuple(row["neon_main"].split("|")) for row in read_csv(scenarios_path)})
    bounds = []
    for draw in draws:
        selected = set(draw) | set(original_usgs)
        if len(selected) != len(original):
            raise ValueError("The sample size changed in a stored draw.")
        entrants = sorted(selected - original)
        retained_agreements = sum(outcomes[unit] == "agrees" for unit in selected & original)
        bounds.append({"neon_in_rank_order": list(draw), "uncoded_entrants": entrants,
                       "displaced_original_units": sorted(original - selected),
                       "minimum_agreements": retained_agreements,
                       "maximum_agreements": retained_agreements + len(entrants)})
    return {"type": "logical bounds under existing page coding and unknown entrant outcomes",
            "claims_per_draw": len(original), "minimum_agreements": min(r["minimum_agreements"] for r in bounds),
            "maximum_agreements": max(r["maximum_agreements"] for r in bounds), "draws": bounds,
            "scenarios_sha256": hashlib.sha256(scenarios_path.read_bytes()).hexdigest(),
            "claims_sha256": hashlib.sha256(claims_path.read_bytes()).hexdigest()}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", type=Path, required=True, help="Experiments checkout or exported reviewer snapshot")
    p.add_argument("--out", type=Path, required=True, help="Directory for draws, summary and agreement bounds")
    a = p.parse_args()
    root = a.repo.resolve()
    files = ["data/frames/candidates.csv", "data/discovery_units.csv", "results/ranked_frame.csv", "scripts/audit.py"]
    paths = [root / f for f in files]
    missing = [f for f, path in zip(files, paths) if not path.is_file()]
    if missing:
        p.error("Missing inputs: " + ", ".join(missing))
    candidates, held_out, frozen = map(read_csv, paths[:3])
    spec = importlib.util.spec_from_file_location("frozen_audit", paths[3])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    excluded = {row[col] for row in held_out for col in ("url", "unit_id")}
    uncertain_rows = [r for r in candidates if r["eligibility"] == "unknown" and
                      r["unit_id"] not in excluded and r["canonical_url"].strip() not in excluded]
    if len(uncertain_rows) != 6 or any(r["portal"] != "NEON" for r in uncertain_rows):
        p.error("Expected the frozen frame with six uncertain NEON entries. Check the input version.")
    ids = sorted(r["unit_id"] for r in uncertain_rows)
    baseline = module.rank(candidates, excluded, 6)
    def normalized(rows):
        return [(r["portal"], int(r["rank"]), r["unit_id"], r["canonical_url"], r["sha256_rank"],
                 int(r["main"]), int(r["replay_planned"])) for r in rows]
    if normalized(baseline) != normalized(frozen):
        p.error("The all-excluded baseline differs from the archived ranking.")
    original = members(baseline, "main", "NEON")
    original_pairs = members(baseline, "replay_planned")
    original_usgs = members(baseline, "main", "USGS")
    if (len(original), len(original_usgs), len(original_pairs)) != (6, 3, 4):
        p.error("Unexpected frozen membership or paired-case denominator.")
    results = []
    overlaps = Counter()
    draws, possible_entrants = set(), set()
    for mask in itertools.product((0, 1), repeat=len(ids)):
        included = {key for key, flag in zip(ids, mask) if flag}
        scenario = [dict(r, eligibility="include") if r["unit_id"] in included else r for r in candidates]
        ordered = module.rank(scenario, excluded, 6)
        neon = members(ordered, "main", "NEON")
        paired = members(ordered, "replay_planned")
        if members(ordered, "main", "USGS") != original_usgs:
            raise ValueError("A NEON-only change altered the USGS draw.")
        overlap = len(set(neon) & set(original))
        overlaps[overlap] += 1
        draws.add(neon)
        possible_entrants.update(set(neon) - set(original))
        results.append(dict(mask="".join(map(str, mask)), included_uncertain="|".join(sorted(included)),
                            neon_main="|".join(neon), original_neon_retained=overlap,
                            paired_all_portals="|".join(paired), original_pairs_unchanged=int(paired == original_pairs)))
    summary = {"type": "retrospective selection sensitivity", "scenarios": len(results),
               "uncertain_ids_in_mask_order": ids, "original_neon_main": list(original),
               "original_usgs_main": list(original_usgs), "original_paired": list(original_pairs),
               "scenarios_by_number_of_original_neon_tutorials_retained": dict(sorted(overlaps.items())),
               "distinct_neon_draws": len(draws),
               "scenarios_with_original_four_paired_cases": sum(r["original_pairs_unchanged"] for r in results),
               "possible_new_neon_tutorials": sorted(possible_entrants),
               "input_sha256": {f: hashlib.sha256(path.read_bytes()).hexdigest() for f, path in zip(files, paths)}}
    a.out.mkdir(parents=True, exist_ok=True)
    with (a.out / "scenarios.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=results[0].keys(), lineterminator="\n")
        w.writeheader()
        w.writerows(results)
    (a.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    scenarios_path = a.out / "scenarios.csv"
    stored_path = root / "experiments/v2-source-checks/frame-sensitivity/scenarios.csv"
    if stored_path.exists() and scenarios_path.read_bytes() != stored_path.read_bytes():
        raise ValueError("Regenerated eligibility draws differ from the archived draws.")
    bounds = agreement_bounds(stored_path if stored_path.exists() else scenarios_path,
                              root / "results/claims.csv", original, original_usgs)
    (a.out / "agreement-bounds.json").write_text(json.dumps(bounds, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"scenarios": len(results), "overlap_counts": dict(sorted(overlaps.items())),
                      "distinct_neon_draws": len(draws),
                      "agreement_bounds": [bounds["minimum_agreements"], bounds["maximum_agreements"]],
                      "unchanged_four_pairs": summary["scenarios_with_original_four_paired_cases"]}))


if __name__ == "__main__":
    main()
