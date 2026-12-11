"""Check the four paired cases and repeat the USGS calculations on saved service responses."""
import argparse
import csv
import gzip
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from run_case import HERE, digest, load, native, project_json

CASES = ("field-spectra", "bird-occupancy", "filtered-phosphorus", "january-discharge")
COLUMNS = ("claim_id", "condition", "historical_status", "current_value", "denominator", "unit",
           "http_status", "http_event", "input_sha256", "transformed_sha256", "elapsed_seconds")


def same(value, expected, label):
    if value != expected:
        raise ValueError("Verification failed for " + label)


def check_seals():
    plan = load(HERE / "plan-seal.json")
    same(digest(HERE / plan["file"]), plan["sha256"], "predeclaration digest")
    a = load(HERE / "A-seal.json")
    b = load(HERE / "B-preparation.json")
    same(digest(HERE / "A-seal.json"), b["after_A_seal_sha256"], "A seal used in B")
    for name, h in a["files"].items():
        same(digest(HERE / "A" / name), h, "A/" + name)
    for name, h in b["records_sha256"].items():
        same(digest(HERE / "records" / name), h, "records/" + name)
    rows = []
    for arm in "AB":
        for case in CASES:
            row = load(HERE / arm / (case + ".json"))
            same(row["claim_id"], case, "paired identity")
            same(row["condition"], arm, "evidence condition")
            same(row["plan_sha256"], plan["sha256"], "paired protocol")
            same(row["r_script_sha256"], digest(HERE/"native_compute.R"), "R code")
            same(row["environment_sha256"], digest(HERE/"environment.txt"), "environment")
            runner = "parquet_case.py" if arm == "B" and case == "january-discharge" else "run_case.py"
            same(row["runner_sha256"], digest(HERE/runner), "case runner")
            if arm == "A":
                if not plan["sealed_at_utc"] < row["started_at_utc"] <= row["finished_at_utc"] < a["sealed_at_utc"]:
                    raise ValueError("A ran outside recorded stage")
            else:
                same(row["answer_free_record_sha256"], b["records_sha256"][case+".json"], "B input")
                if not a["sealed_at_utc"] <= b["records_ready_at_utc"] < row["started_at_utc"]:
                    raise ValueError("B ran outside recorded stage")
            same(row["historical_status"], "blocked", "historical classification")
            same(row["historical_value"], None, "historical estimate")
            if case in CASES[:2]:
                same(row["http_status"], 403, "NEON access status")
                same(row["current_value"], None, "blocked estimate")
                same(row["denominator"], None, "blocked denominator")
            rows.append(row)
    return rows


def check_result(actual, expected, fields):
    for field in fields:
        same(actual[field], expected["native"][field], expected["claim_id"] + " " + field)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--harvard-zip", type=Path, help="Figshare file 3701572 for counting missing Harvard Forest temperatures")
    parser.add_argument("--parquet-python", help="also decode the original included Parquet with PyArrow 24.0.0")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if any(args.out.iterdir()):
        parser.error("Choose a new or empty output directory")
    rows = check_seals()
    table = io.StringIO(newline="")
    writer = csv.DictWriter(table, COLUMNS, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    same(table.getvalue(), (HERE/"paired.csv").read_text(), "published native ledger")
    inputs = HERE / "inputs"
    sources = load(inputs/"sources.json")
    for filename, receipt in sources.items():
        same(digest(inputs/filename), receipt["file_sha256"], filename)
    get_row = {(row["condition"], row["claim_id"]):row for row in rows}
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        selected = tmp/"selected.csv"
        daily = tmp/"all-a.csv"
        a = get_row["A", "january-discharge"]
        b = get_row["B", "january-discharge"]
        same(digest(inputs/"james-daily-a.json"), a["input_sha256"], "A source response")
        same(digest(inputs/"james-daily-b.parquet"), b["input_sha256"], "B source response")
        same(digest(HERE/"parquet_rows.py"), b["parquet_decoder_sha256"], "B Parquet decoder")
        same(digest(HERE/"parquet_subset.R"), b["r_selection_sha256"], "B selection code")
        project_json(inputs/"james-daily-a.json", daily)
        same(digest(daily), a["all_returned_rows_csv_sha256"], "A full daily series")
        values = native(["discharge", daily, selected], time.monotonic())
        daily_metrics = ("value", "denominator", "time_series_id", "daily_sum", "transformed_sha256")
        check_result(values, a, daily_metrics)
        results["january_A"] = values
        full = tmp/"full-b.csv"
        with gzip.open(inputs/"james-daily-b-all.csv.gz", "rb") as stream:
            full.write_bytes(stream.read())
        same(digest(full), b["all_parquet_rows_csv_sha256"], "B complete Parquet projection")
        if args.parquet_python:
            decoded = tmp/"decoded.csv"
            subprocess.run([args.parquet_python, str(HERE/"parquet_rows.py"), str(inputs/"james-daily-b.parquet"),
                            str(decoded)], check=True, capture_output=True, timeout=600)
            same(digest(decoded), digest(full), "fresh Parquet decoder")
            results["parquet_decoded"] = True
        january = tmp/"january.csv"
        process = subprocess.run(["Rscript", "--vanilla", str(HERE/"parquet_subset.R"), "discharge", str(january),
                                  str(selected), str(full), str(HERE/"native_compute.R")], check=True, capture_output=True,
                                 text=True, timeout=600, env=dict(os.environ, TZ="UTC", LC_ALL="C"))
        values = dict(line.split("\t", 1) for line in process.stdout.splitlines())
        check_result(values, b, daily_metrics)
        same(digest(january), b["january_projection_sha256"], "R time and series selection")
        same(values["transformed_sha256"], results["january_A"]["transformed_sha256"], "independent date-value vectors")
        results["january_B"] = values
        for fraction, arm in [("filtered", "A"), ("filtered", "B"), ("unfiltered", "extra")]:
            row = load(HERE/"unfiltered.json") if arm == "extra" else get_row[arm, "filtered-phosphorus"]
            name = "maumee-" + fraction + ".csv"
            same(sources[name]["provider_sha256"], row["input_sha256"], "source phosphorus input")
            values = native(["phosphorus", inputs/name, fraction, selected], time.monotonic())
            check_result(values, row, ("value", "denominator", "characteristic", "distinct_result_ids", "transformed_sha256"))
            results[f"phosphorus_{arm}"] = values
        archived = load(HERE/"harvard.json")
        baseline = load(HERE.parents[2]/"teaching"/"harvard-replay-receipt.json")
        results["harvard"] = {"checked": "dated receipt and archive/member fingerprints",
                              "archive_sha256": archived["input_sha256"],
                              "observation_csv_sha256": archived["native"]["observation_csv_sha256"]}
        same(archived["input_sha256"], archived["native"]["archive_sha256"], "Harvard acquisition")
        for k in ("archive_sha256", "observation_csv_sha256"):
            same(archived["native"][k], baseline[k], "independent receipt " + k)
        for k in ("local_timestamp_window_rows", "nonexistent_eastern_time_rows",
                  "missing_when_preserving_all_local_labels", "rows_after_excluding_nonexistent_local_times",
                  "missing_after_excluding_nonexistent_local_times"):
            same(archived[k], baseline[k], "independent receipt " + k)
        same(archived["nonexistent_eastern_time_rows"], archived["local_timestamp_window_rows"] -
             archived["rows_after_excluding_nonexistent_local_times"], "Harvard denominators")
        if args.harvard_zip:
            same(digest(args.harvard_zip), archived["input_sha256"], "Figshare ZIP")
            values = native(["harvard", args.harvard_zip, selected], time.monotonic())
            check_result(values, archived, tuple(archived["native"]))
            results["harvard"] = {"checked": "raw archive replay", **values}
    (args.out/"paired.csv").write_text(table.getvalue())
    (args.out/"native_checks.json").write_text(json.dumps(results, indent=2) + "\n")
    print("Checked the eight native R runs for the four paired cases. Repeated the James River discharge mean "
          "and Maumee River filtered phosphorus count in A and B, and the separate unfiltered count.")
    if args.harvard_zip:
        print("Repeated the Harvard Forest missing-temperature count from the teaching ZIP with both denominators.")
    else:
        print("Checked the recorded Harvard Forest file checksums, missing-temperature counts and denominators.")


if __name__ == "__main__":
    main()
