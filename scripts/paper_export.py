"""Build the paper's figures and tables and record their inputs."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
VERSIONS = ("v1-baseline", "v2-source-checks", "v3-portal-replay")
BASELINE, VALIDATION, PORTAL = (ROOT / "experiments" / version for version in VERSIONS)
FIGURES = ("claim-workflow", "claim-outcomes", "usgs-quantities")
TABLES = ("main_table.tex", "source-comparison.tex")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def evidence_files():
    for folder, pattern in (
        (ROOT / "data/claims", "*.csv"),
        (ROOT / "data/frames", "*.csv"),
        (ROOT / "data/design", "*.json"),
        (ROOT / "results", "*"),
        (ROOT / "review/expected", "*"),
        (BASELINE / "paired-runs", "*.json"),
        (BASELINE / "palmer/sources", "*.csv"),
        (BASELINE / "palmer/package-run", "receipt.csv"),
        (BASELINE / "palmer/archive-run", "comparison.csv"),
        (BASELINE / "palmer/native-order-run", "*.csv"),
        (VALIDATION / "frame-sensitivity", "*"),
    ):
        yield from (path for path in folder.glob(pattern) if path.is_file())
    for relative in (
        "data/discovery_units.csv",
        "review/page-evidence/index.csv",
        "review/page-evidence/index.html",
        "scripts/audit.py",
        "scripts/paired_summary.py",
        "scripts/frame_sensitivity.py",
        "scripts/paper_figures.py",
        "scripts/reproduce.py",
        "requirements.txt",
    ):
        yield ROOT / relative
    for relative in (
        "paired-runs/paired.csv",
        "renderings/phosphorus.json",
        "palmer/archive_replay.R",
        "palmer/reproduce.py",
    ):
        yield BASELINE / relative
    for folder in (VALIDATION / "source-trace", VALIDATION / "rmnp-portal", PORTAL / "neon-portal"):
        for path in folder.rglob("*"):
            if (
                path.suffix.lower() in {".csv", ".json", ".r", ".rmd", ".py", ".md", ".txt"}
                and path.is_file()
            ):
                yield path


def sync(paper):
    manuscript = paper / "main.tex"
    if not manuscript.is_file():
        raise ValueError(f"No manuscript found in {paper}")
    if (
        manuscript.read_text(encoding="utf-8").count(r"\input{generated/source-comparison.tex}")
        != 1
    ):
        raise ValueError("The manuscript must include the generated source-comparison table.")
    subprocess.run([sys.executable, str(ROOT / "scripts/reproduce.py")], check=True, cwd=ROOT)
    build = ROOT / "build/reviewer"
    assets = {
        f"figures/{name}.{ext}": f"figures/{name}.{ext}"
        for name in FIGURES
        for ext in ("pdf", "svg")
    }
    assets.update({f"exports/{name}": f"generated/{name}" for name in TABLES})
    for source, target in assets.items():
        dest = paper / target
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(build / source, dest)
    manifest = {
        "version": "final",
        "experiment_versions": VERSIONS,
        "source_files_sha256": {str(p.relative_to(ROOT)): digest(p) for p in evidence_files()},
        "paper_assets_sha256": {target: digest(paper / target) for target in assets.values()},
    }
    (paper / "generated/evidence-version.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paper", nargs="?", type=Path, default=ROOT.parent / "websci27-ci-paper")
    parser.add_argument(
        "--target-per-portal", type=int, choices=(6,), default=6, help=argparse.SUPPRESS
    )
    sync(parser.parse_args().paper.resolve())
