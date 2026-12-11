"""Run one native case from the experiments root. Published receipts are append-only."""
import argparse
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import subprocess
import tempfile
import time

HERE = Path(__file__).resolve().parent
CASES = ("field-spectra", "bird-occupancy", "filtered-phosphorus", "january-discharge")
A = {
    "field-spectra": "data/reconstructions/A/neon-spectra-month.json",
    "bird-occupancy": "data/reconstructions/A/neon-birds-month.json",
    "filtered-phosphorus": "data/reconstructions/A/usgs-samples-filtered.json",
    "january-discharge": "data/reconstructions/A/usgs-daily-series.json",
}
PROBES = {
    "field-spectra": "RELEASE-2026 DP1.30012.001 / RMNP / 2020-07 / expanded",
    "bird-occupancy": "RELEASE-2026 DP1.10003.001 / BARR / 2017-07 first required site-month for all listed sites",
}


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def load(path):
    return json.loads(Path(path).read_text())


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def native(args, start):
    remaining = 600 - (time.monotonic() - start)
    process = subprocess.run(["Rscript", "--vanilla", str(HERE / "native_compute.R"), *map(str, args)],
                             capture_output=True, text=True, check=False, timeout=max(0, remaining),
                             env=dict(os.environ, TZ="UTC", LC_ALL="C"))
    if process.returncode:
        raise RuntimeError(process.stderr.strip())
    return dict(line.split("\t", 1) for line in process.stdout.splitlines())


def project_json(path, destination):
    """Serialize all returned features for the R reader without statistical selection."""
    payload = load(path)
    if any(link.get("rel") == "next" for link in payload.get("links", [])):
        raise ValueError("Incomplete response with a next page")
    rows = [feature["properties"] for feature in payload["features"]]
    if payload.get("numberReturned", len(rows)) != len(rows):
        raise ValueError("Incomplete feature collection")
    required = ("monitoring_location_id", "parameter_code", "statistic_id", "unit_of_measure",
                "time_series_id", "time", "value", "approval_status")
    with destination.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, required, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row[key] for key in required})


def verified_file(receipt):
    path = Path(receipt["local_file"])
    if digest(path) != receipt["sha256"]:
        raise ValueError("Captured input differs from its acquisition receipt: " + str(path))
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("condition", choices=["A", "B", "extra"])
    parser.add_argument("case", choices=CASES + ("harvard-missing", "unfiltered-phosphorus"))
    parser.add_argument("out", type=Path, help="new JSON receipt; paths in the records are experiment-root relative")
    args = parser.parse_args()
    case, arm = args.case, args.condition
    if (arm == "extra") != (case not in CASES):
        parser.error("Harvard and the unfiltered count are outside the paired cases")
    if args.out.exists():
        parser.error("Choose a new output filename")
    plan = load(HERE / "plan-seal.json")
    if digest(HERE / plan["file"]) != plan["sha256"]:
        raise ValueError("Protocol seal mismatch")
    start = time.monotonic()
    report = dict(claim_id=case, condition=arm, started_at_utc=now(), budget_seconds=600,
                  package_setup_seconds=0, plan_sha256=plan["sha256"],
                  environment_sha256=digest(HERE / "environment.txt"),
                  r_script_sha256=digest(HERE / "native_compute.R"), runner_sha256=digest(__file__),
                  python_adapter_version=platform.python_version(), seed=None,
                  historical_status="blocked", historical_value=None, current_value=None,
                  denominator=None, unit=None)
    if arm == "B":
        record_path = HERE / "records" / (case + ".json")
        record = load(record_path)
        if any(digest(HERE / "A" / name) != h for name, h in load(HERE / "A-seal.json")["files"].items()):
            raise ValueError("A receipts differ from seal")
        provenance = record["acquisition_receipt"]
        report["answer_free_record_sha256"] = digest(record_path)
    elif case in CASES:
        provenance = A[case]
    elif case == "harvard-missing":
        provenance = "data/reconstructions/B/harvard-teaching-archive.json"
    else:
        provenance = "data/reconstructions/B/usgs-phosphorus-unfiltered.json"
    receipt = load(provenance)
    report.update(query=receipt["url"], acquisition_receipt=provenance,
                  acquisition_receipt_sha256=digest(provenance))
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        selected = temp / "selected.csv"
        if case in PROBES:
            out = native(["probe", receipt["url"], temp / "response"], start)
            status = int(out["http_status"])
            if status == 200:
                raise RuntimeError("The required listing is available; continue release download and analysis before classifying this case")
            report.update(http_event="new official site-month GET", http_status=status,
                          release_and_subset=PROBES[case], native=out, input_sha256=None,
                          transformed_sha256=None, reason="Required release observations not obtained from the site-month request.")
        else:
            input_path = verified_file(receipt)
            report.update(http_event="previously captured response, verified locally",
                          http_status=receipt["http_status"], captured_at_utc=receipt["finished_at"],
                          input_sha256=digest(input_path))
            if arm == "B" and record["input_sha256"] != report["input_sha256"]:
                raise ValueError("Input differs from B record")
            if case == "january-discharge":
                if arm == "B":
                    # The receipt points to the original Parquet asset. Re-stage it in temporary storage.
                    staged = temp / "daily.json"
                    staging_receipt = temp / "staging.json"
                    stage_script = Path("scripts/stage_usgs_parquet.py")
                    subprocess.run([os.sys.executable, str(stage_script), str(input_path), str(staged),
                                    "--receipt", str(staging_receipt)], capture_output=True, check=True,
                                   timeout=max(0, 600 - (time.monotonic() - start)))
                    if digest(staged) != record["staged_sha256"]:
                        raise ValueError("Restaging differs from B record")
                    report.update(staged_json_sha256=digest(staged), stage_script_sha256=digest(stage_script),
                                  parquet_adapter_version=load(staging_receipt)["pyarrow"])
                    input_path = staged
                projection = temp / "all_rows.csv"
                project_json(input_path, projection)
                report["all_returned_rows_csv_sha256"] = digest(projection)
                out = native(["discharge", projection, selected], start)
            elif case == "harvard-missing":
                out = native(["harvard", input_path, selected], start)
            else:
                fraction = "unfiltered" if case == "unfiltered-phosphorus" else "filtered"
                out = native(["phosphorus", input_path, fraction, selected], start)
            report.update(native=out, transformed_sha256=out["transformed_sha256"])
            if case == "harvard-missing":
                keys = ["local_timestamp_window_rows", "nonexistent_eastern_time_rows",
                        "missing_when_preserving_all_local_labels", "rows_after_excluding_nonexistent_local_times",
                        "missing_after_excluding_nonexistent_local_times"]
                report.update({key: int(out[key]) for key in keys})
                report.update(historical_status="reexecuted archive", historical_value=int(out[keys[2]]),
                              denominator=int(out[keys[0]]), unit="missing air-temperature entries",
                              reason="Versioned teaching ZIP and observation member verified.")
            else:
                value = float(out["value"]) if case == "january-discharge" else int(out["value"])
                report.update(current_value=value, denominator=int(out["denominator"]), unit=out["unit"],
                              reason="Captured current-service observations. The tutorial-render input version is unidentified.")
    report.update(finished_at_utc=now(), elapsed_seconds=round(time.monotonic() - start, 3))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=True)
        stream.write("\n")
    print(case, arm, report["http_status"], report["historical_status"], report["current_value"],
          report["historical_value"], report["denominator"])


if __name__ == "__main__":
    main()
