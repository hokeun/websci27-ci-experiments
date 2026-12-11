"""Complete condition B using a dedicated preinstalled Parquet decoder and the common native R analysis."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time

from run_case import HERE, digest, load, now, verified_file

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--decoder", required=True, help="Python interpreter with PyArrow 24.0.0")
parser.add_argument("out", type=Path)
args = parser.parse_args()
if args.out.exists():
    parser.error("Choose a new output receipt")
started = now()
start = time.monotonic()
seal = load(HERE / "A-seal.json")
assert all(digest(HERE / "A" / name) == h for name, h in seal["files"].items())
record_path = HERE / "records/january-discharge.json"
record = load(record_path)
assert digest(record_path) == load(HERE / "B-preparation.json")["records_sha256"][record_path.name]
source = load(record["acquisition_receipt"])
path = verified_file(source)
assert digest(path) == record["input_sha256"]
plan = load(HERE / "plan-seal.json")
assert digest(HERE / plan["file"]) == plan["sha256"]

def timed(cmd):
    return subprocess.run(list(map(str, cmd)), text=True, capture_output=True, check=True,
                          env=dict(os.environ, TZ="UTC", LC_ALL="C"),
                          timeout=max(0, 600 - (time.monotonic() - start))).stdout.strip()

with tempfile.TemporaryDirectory() as tmp:
    temp = Path(tmp)
    all_rows = temp / "all.csv"
    january = temp / "january.csv"
    selected = temp / "approved.csv"
    decoder_version, arrow_version, input_rows = timed(
        [args.decoder, HERE / "parquet_rows.py", path, all_rows]).split()
    out = dict(line.split("\t", 1) for line in timed([
        "Rscript", "--vanilla", HERE / "parquet_subset.R", "discharge", january, selected,
        all_rows, HERE / "native_compute.R"]).splitlines())
    # Separately verify that the earlier adapter produced the originally fingerprinted staged JSON.
    staged = temp / "daily.json"
    stage_script = Path("scripts/stage_usgs_parquet.py")
    timed([args.decoder, stage_script, path, staged, "--receipt", temp / "staging.json"])
    assert digest(staged) == record["staged_sha256"]
    report = dict(claim_id=record["case_id"], condition="B", started_at_utc=started,
                  budget_seconds=600, package_setup_seconds=0, plan_sha256=plan["sha256"],
                  environment_sha256=digest(HERE/"environment.txt"), r_script_sha256=digest(HERE/"native_compute.R"),
                  runner_sha256=digest(__file__), python_adapter_version=platform.python_version(),
                  seed=None, historical_status="blocked", historical_value=None,
                  current_value=float(out["value"]), denominator=int(out["denominator"]), unit=out["unit"],
                  query=source["url"], acquisition_receipt=record["acquisition_receipt"],
                  acquisition_receipt_sha256=digest(record["acquisition_receipt"]),
                  answer_free_record_sha256=digest(record_path), http_event="previously captured response, verified locally",
                  http_status=source["http_status"], captured_at_utc=source["finished_at"],
                  input_sha256=digest(path), native=out, transformed_sha256=out["transformed_sha256"],
                  parquet_decoder_python=decoder_version, parquet_adapter_version=arrow_version,
                  parquet_rows=int(input_rows), all_parquet_rows_csv_sha256=digest(all_rows),
                  parquet_decoder_sha256=digest(HERE/"parquet_rows.py"),
                  r_selection_sha256=digest(HERE/"parquet_subset.R"),
                  january_projection_sha256=digest(january), staged_json_sha256=digest(staged),
                  stage_script_sha256=digest(stage_script),
                  reason="Captured current-service observations. The tutorial-render input version is unidentified.",
                  retry="The common Python 3.9.6 worker had no PyArrow. The preinstalled separate Python 3.12.0 / PyArrow decoder serialized the entire file. R selected the dates and series and averaged approved rows.",
                  finished_at_utc=now(), elapsed_seconds=round(time.monotonic()-start, 3))
args.out.parent.mkdir(parents=True, exist_ok=True)
with args.out.open("x") as stream:
    json.dump(report, stream, indent=2)
    stream.write("\n")
print(report["claim_id"], report["current_value"], report["denominator"], report["parquet_rows"])
