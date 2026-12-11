"""Rebuild the frozen audit and the retrospective evidence for the manuscript offline."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from audit import write_reports
from paired_summary import write as write_pairs

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "experiments/v1-baseline"
FROZEN = (
    "exports/main_table.tex",
    "results/claims.csv",
    "results/ranked_frame.csv",
    "results/summary.json",
    "results/paired_summary.json",
)
SELECTION = ROOT / "experiments/v2-source-checks/frame-sensitivity"
TRACE = ROOT / "experiments/v2-source-checks/source-trace"


def identical(actual, reference):
    if actual.read_bytes() != reference.read_bytes():
        raise ValueError(f"Regeneration differs from the reference: {reference.name}")


def reproduce(output):
    output = output.resolve()
    if output == ROOT or (ROOT in output.parents and (ROOT / "build") not in output.parents):
        raise ValueError("Use build/reviewer or a directory outside the source tree for output.")
    output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"], cwd=ROOT, check=True
    )
    with tempfile.TemporaryDirectory(dir=output.parent, prefix="rebuild-") as temp:
        work = Path(temp)
        for name in ("frames", "claims"):
            shutil.copytree(ROOT / "data" / name, work / "data" / name)
        shutil.copy2(ROOT / "data/discovery_units.csv", work / "data")
        write_reports(work)
        write_pairs(work)
        for name in FROZEN:
            identical(work / name, ROOT / name)
        subprocess.run(
            [
                sys.executable,
                "-B",
                str(ROOT / "scripts/frame_sensitivity.py"),
                "--repo",
                str(ROOT),
                "--out",
                str(work / "frame-sensitivity"),
            ],
            check=True,
        )
        selection_files = [
            Path("frame-sensitivity") / name
            for name in ("scenarios.csv", "summary.json", "agreement-bounds.json")
        ]
        for rel in selection_files:
            identical(work / rel, SELECTION / rel.name)
        subprocess.run(
            [
                sys.executable,
                str(BASELINE / "paired-runs/offline_check.py"),
                str(work / "native"),
                "--parquet-python",
                sys.executable,
            ],
            check=True,
            cwd=ROOT,
        )
        identical(work / "native/paired.csv", BASELINE / "paired-runs/paired.csv")
        subprocess.run(
            [sys.executable, str(BASELINE / "palmer/reproduce.py"), str(work / "palmer")],
            check=True,
            cwd=ROOT,
        )

        station_result = work / "source-trace/usgs.json"
        subprocess.run([sys.executable, str(TRACE / "page_evidence.py")], check=True, cwd=ROOT)
        subprocess.run(
            [sys.executable, str(TRACE / "usgs/check.py"), "--output", str(station_result)],
            check=True,
            cwd=ROOT,
        )
        subprocess.run([sys.executable, str(TRACE / "harvard/check.py")], check=True, cwd=ROOT)
        subprocess.run(
            [
                sys.executable,
                str(ROOT / "experiments/v3-portal-replay/neon-portal/check.py"),
                "--output",
                str(work / "neon-portal.json"),
            ],
            check=True,
            cwd=ROOT,
        )

        # Figure and table values come from the verified ledgers and receipts.
        os.environ.setdefault("MPLCONFIGDIR", str(work / "mpl-cache"))
        os.environ.setdefault("XDG_CACHE_HOME", str(work / "cache"))
        from paper_figures import render, source_table, usgs_quantities, workflow

        render(ROOT, work, work / "figures")
        workflow(work / "figures")
        usgs_quantities(station_result, work / "results/claims.csv", work / "figures")
        source_table(
            station_result,
            TRACE / "harvard/archive-summary.json",
            work / "exports/source-comparison.tex",
        )
        for rel in ("figures/claim-outcomes.csv", "exports/source-comparison.tex"):
            identical(work / rel, ROOT / "review/expected" / Path(rel).name)
        # Publish named results only, after all checks pass. Outputs can be regenerated in place.
        outputs = list(map(Path, FROZEN)) + selection_files
        outputs += [
            Path("figures") / f"{stem}.{ext}"
            for stem in ("claim-workflow", "claim-outcomes", "usgs-quantities")
            for ext in ("pdf", "svg")
        ]
        outputs += list(
            map(
                Path,
                (
                    "figures/claim-outcomes.csv",
                    "exports/source-comparison.tex",
                    "neon-portal.json",
                    "source-trace/usgs.json",
                    "native/native_checks.json",
                    "native/paired.csv",
                    "palmer/package/receipt.csv",
                    "palmer/archive/comparison.csv",
                    "palmer/archive/native-order-digest.csv",
                    "palmer/archive/traced-row.csv",
                ),
            )
        )
        checks = {
            "frozen_files_matched": list(FROZEN),
            "selection_files_matched": [p.name for p in selection_files],
            "paired_cases": 4,
            "native_arm_runs_checked": 8,
            "page_evidence": "9 reviewed claims; 3 complete HTML bodies, 6 verified excerpts and 9 offline locators",
            "usgs_check": "two stations, two complete widgets, diagnosed examples and independent station, unit and interval tests",
            "harvard_check": "timestamp-join and R parser receipts; full replay with Figshare file 3701572",
            "rmnp_portal_check": "both RMNP export receipts, common product inventory, sample assignments and seven displayed counts",
            "barr_portal_check": "observations and release catalog reproduce the displayed BARR 2017 cell in Python and R",
            "palmer_check": "native-order digest before package comparison, followed by keyed cell comparisons",
        }
        (work / "checks.json").write_text(json.dumps(checks, indent=2) + "\n")
        outputs.append(Path("checks.json"))
        for rel in outputs:
            target = output / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as f:
                f.write((work / rel).read_bytes())
                staging = f.name
            os.replace(staging, target)
    print("The audit results and all 64 eligibility assignments match the recorded results.")
    print("Regenerated the three paper figures and both tables from the verified evidence.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "build/reviewer")
    reproduce(parser.parse_args().output)
