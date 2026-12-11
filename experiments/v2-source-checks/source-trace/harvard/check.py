#!/usr/bin/env python3
"""Verify the archived Harvard check or repeat the two-file join and NEON's R parser."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from zipfile import ZipFile
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
SOURCE = json.loads((HERE / "sources.json").read_text())["archive"]
START, END = datetime(2009, 1, 1), datetime(2012, 1, 1)
CIVIL = ZoneInfo("America/New_York")
MISSING = {"", "NA"}
LABEL, TEMP, FLAG = "station_clock_label", "air_temperature_deg_C", "source_air_temperature_flag"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def csv_records(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def write_rows(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=(LABEL, TEMP, FLAG), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_json(path, result):
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def station_label(value):
    if value.endswith("T24:00"):
        return datetime.fromisoformat(value[:10]) + timedelta(days=1)
    return datetime.fromisoformat(value)


def civil_gap(stamp):
    local = stamp.replace(tzinfo=CIVIL)
    return local.astimezone(timezone.utc).astimezone(CIVIL).replace(tzinfo=None) != stamp


def temperature_summary(temperatures, missing):
    total = sum(temperatures, Decimal(0))
    return {"unique_labels": len(temperatures) + len(missing),
            "missing_temperatures": missing, "nonmissing_temperatures": len(temperatures),
            "sum_nonmissing_deg_C": str(total), "mean_nonmissing_deg_C": f"{total/len(temperatures):.6f}"}


def compare_files(station_path, subset_path):
    # The exported CSV has a leading source-row ordinal. Timestamp is the join key.
    subset = {}
    with subset_path.open(newline="") as stream:
        reader = csv.reader(stream)
        ordinal, stamp_col, *subset_columns = next(reader)
        require((ordinal, stamp_col) == ("", "datetime"), "Unexpected subset keys")
        for number, stamp, *values in reader:
            key = datetime.fromisoformat(stamp)
            require(START <= key < END and key not in subset, f"Unexpected subset label {stamp}")
            subset[key] = (int(number), values)

    source_labels = set()
    omitted, missing_source, missing_subset = [], [], []
    temperatures_source, temperatures_subset = [], []
    changed_missing = Counter()
    rollovers = 0
    with station_path.open(newline="") as stream:
        reader = csv.reader(stream)
        stamp_col, *columns = next(reader)
        require(stamp_col == "datetime" and columns == subset_columns, "Different data columns")
        temp_index, flag_index = columns.index("airt"), columns.index("f.airt")
        for number, (stamp, *values) in enumerate(reader, 1):
            key = station_label(stamp)
            if not START <= key < END:
                continue
            require(key not in source_labels and key.minute % 15 == 0 and key.second == 0,
                    f"Duplicate or off-grid station label {stamp}")
            source_labels.add(key)
            rollovers += stamp.endswith("T24:00")
            iso = key.isoformat(timespec="minutes")
            air, flag = values[temp_index], values[flag_index]
            if air in MISSING:
                missing_source.append({LABEL: iso, FLAG: flag})
            else:
                temperatures_source.append(Decimal(air))
            if key not in subset:
                omitted.append({LABEL: iso, TEMP: air, FLAG: flag})
                continue

            source_ordinal, other = subset[key]
            require(number == source_ordinal and len(other) == len(values) == len(columns),
                    f"Subset row or schema differs at {iso}")
            for name, original, exported in zip(columns, values, other):
                if original == exported:
                    continue
                require(not name.startswith("f.") and original in MISSING and exported in MISSING,
                        f"Different {name} value or flag at {iso}")
                changed_missing[f"{name}: {original!r} to {exported!r}"] += 1
            if other[temp_index] in MISSING:
                missing_subset.append({LABEL: iso, FLAG: other[flag_index]})
            else:
                temperatures_subset.append(Decimal(other[temp_index]))

    require(len(source_labels) == (END - START) // timedelta(minutes=15), "Incomplete station grid")
    require(subset.keys() <= source_labels, "Subset has a label absent from the station source")
    gaps = {key.isoformat(timespec="minutes") for key in source_labels if civil_gap(key)}
    require(gaps == {row[LABEL] for row in omitted}, "Omitted timestamps differ from civil-time gaps")
    require(all(row[TEMP] not in MISSING and row[FLAG] == "" for row in omitted),
            "Missing or flagged omitted temperature")
    summary = {
        "archive_sha256": SOURCE["sha256"],
        "window_local_inclusive": START.isoformat(timespec="minutes"),
        "window_local_exclusive": END.isoformat(timespec="minutes"),
        "station": temperature_summary(temperatures_source, missing_source),
        "bundled_subset": temperature_summary(temperatures_subset, missing_subset),
        "station_labels_written_as_24_00": rollovers,
        "shared_timestamps": len(subset), "station_only_timestamps": len(omitted),
        "subset_only_timestamps": 0, "shared_fields_compared": columns,
        "different_nonmissing_values_or_flags": 0,
        "different_missing_value_encodings": dict(changed_missing)
    }
    return summary, sorted(omitted, key=lambda row: row[LABEL])


def extract(archive_path, folder):
    require(sha256(archive_path.read_bytes()).hexdigest() == SOURCE["sha256"], "ZIP hash differs")
    paths = {}
    with ZipFile(archive_path) as archive:
        for role, member in SOURCE["members"].items():
            content = archive.read(SOURCE["directory"] + member["name"])
            require(sha256(content).hexdigest() == member["sha256"], f"Different {role} CSV/dictionary")
            path = folder / member["name"]
            path.write_bytes(content)
            paths[role] = path
    dictionary = paths["dictionary"].read_text()
    require(all(term in dictionary for term in ("id=hf001", "at end of sampling period",
                "Average of 1-second measurements", "unit: celsius / missing value: NA",
                "f.airt: flag for air temperature")), "Unexpected source dictionary")
    return paths


def run_r(station_path, omitted_path, folder):
    subprocess.run(["Rscript", "--vanilla", str(HERE / "lesson-parser.R"), str(station_path),
                    str(omitted_path), str(folder)], check=True)
    environment = {row["field"]: row["value"] for row in csv_records(folder / "r-environment.csv")}
    counts = {row["field"]: row["value"] if row["field"].endswith("deg_C") else int(row["value"])
              for row in csv_records(folder / "r-counts.csv")}
    return {"environment": environment, "counts": counts, "spring_labels": csv_records(folder / "civil-spring.csv")}


def check_receipts(summary, omitted, parser):
    require(summary["archive_sha256"] == SOURCE["sha256"], "Unrecognized teaching archive")
    station, subset = summary["station"], summary["bundled_subset"]
    total_omitted = sum(Decimal(row[TEMP]) for row in omitted)
    labels = [row[LABEL] for row in omitted]
    require(len(set(labels)) == len(omitted) == summary["station_only_timestamps"] == 12
            and all(civil_gap(datetime.fromisoformat(label)) for label in labels), "Unexpected omitted rows")
    require(all(row[FLAG] == "" for row in omitted) and station["missing_temperatures"] == subset["missing_temperatures"]
            and len(station["missing_temperatures"]) == 2, "Different missing values or flags")
    require(Decimal(station["sum_nonmissing_deg_C"]) - Decimal(subset["sum_nonmissing_deg_C"]) == total_omitted,
            "Temperatures in omitted rows do not account for the difference in sums")
    for group in (station, subset):
        n = group["nonmissing_temperatures"]
        require(n + len(group["missing_temperatures"]) == group["unique_labels"]
                and f"{Decimal(group['sum_nonmissing_deg_C'])/n:.6f}" == group["mean_nonmissing_deg_C"],
                "Invalid temperature denominator or mean")
    require((station["unique_labels"], subset["unique_labels"]) == (105120, 105108)
            and summary["shared_timestamps"] == subset["unique_labels"]
            and summary["subset_only_timestamps"] == summary["different_nonmissing_values_or_flags"] == 0,
            "Unexpected joined population")
    counts, spring = parser["counts"], parser["spring_labels"]
    require(counts["fixed_window_rows"] == counts["fixed_distinct_timestamps"] == station["unique_labels"]
            and counts["fixed_window_midnight_rollovers"] == summary["station_labels_written_as_24_00"]
            and counts["fixed_missing_temperatures"] == len(station["missing_temperatures"])
            and counts["fixed_mean_deg_C"] == station["mean_nonmissing_deg_C"], "R fixed-clock result differs")
    require([row[LABEL] for row in spring] == labels
            and all(row["fixed_result"] == row[LABEL] + "-0500" for row in spring),
            "R fixed-clock spring labels differ")
    missing = sum(row["civil_result"] == "NA" for row in spring)
    shifted = sum(row["civil_result"] != "NA" and row["civil_result"][:-5] != row[LABEL] for row in spring)
    # A different R/time-zone implementation may normalize a gap rather than return NA.
    kept = counts["civil_window_rows_after_lesson_subset"]
    require(missing <= counts["civil_missing_timestamps_before_subset_in_fixed_window"]
            and shifted <= counts["civil_nonmissing_labels_shifted_in_fixed_window"]
            and 0 < counts["civil_distinct_instants_after_subset"] <= kept
            and counts["civil_missing_timestamps_after_lesson_subset"] == 0, "R civil-clock receipt disagrees")
    if missing == len(spring) and kept == subset["unique_labels"]:
        require(counts["civil_missing_temperatures"] == len(subset["missing_temperatures"])
                and counts["civil_mean_deg_C"] == subset["mean_nonmissing_deg_C"], "R subset result differs")


def download(target):
    if not target.exists():
        request = Request(SOURCE["url"], headers={"User-Agent": "Academic tutorial source verification"})
        with urlopen(request, timeout=90) as response:
            content = response.read(SOURCE["bytes"] + 1)
        require(sha256(content).hexdigest() == SOURCE["sha256"], "Downloaded archive hash differs")
        target.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=target.parent) as staging:
            verified = Path(staging) / "verified.zip"
            verified.write_bytes(content)
            try:
                os.link(verified, target)
            except FileExistsError:
                pass
    require(sha256(target.read_bytes()).hexdigest() == SOURCE["sha256"], "Existing download hash differs")
    print(f"Verified Figshare file {SOURCE['file_id']} at {target}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--download", type=Path, metavar="ZIP", help="Download the identified archive and verify its hash")
    mode.add_argument("--archive", type=Path, metavar="ZIP", help="Rebuild the join and run the lesson in base R")
    parser.add_argument("--output-dir", type=Path, help="Save the recalculated tables and this platform's R results")
    args = parser.parse_args()
    if args.output_dir and not args.archive:
        parser.error("--output-dir requires --archive")
    if args.download:
        download(args.download)
        return
    summary = json.loads((HERE / "archive-summary.json").read_text())
    omitted = csv_records(HERE / "omitted-temperatures.csv")
    r_result = json.loads((HERE / "r-parser.json").read_text())
    check_receipts(summary, omitted, r_result)
    if args.archive:
        with TemporaryDirectory() as temp:
            work = Path(temp)
            inputs = extract(args.archive, work)
            observed, rows = compare_files(inputs["station"], inputs["subset"])
            require(observed == summary and omitted == rows, "Archive differs from the recorded join")
            omitted_path = work / "omitted-temperatures.csv"
            write_rows(omitted_path, rows)
            r_result = run_r(inputs["station"], omitted_path, work)
            check_receipts(observed, rows, r_result)
            if args.output_dir:
                args.output_dir.mkdir(parents=True, exist_ok=True)
                write_json(args.output_dir / "archive-summary.json", observed)
                shutil.copyfile(omitted_path, args.output_dir / omitted_path.name)
                write_json(args.output_dir / "r-parser.json", r_result)
    origin = "Recomputed from ZIP" if args.archive else "Verified stored receipts"
    print(f"{origin}: station 105120, bundled 105108, 12 omitted, 2 missing in each. "
          f"Means {summary['station']['mean_nonmissing_deg_C']} and {summary['bundled_subset']['mean_nonmissing_deg_C']} °C.")
    info, counts = r_result["environment"], r_result["counts"]
    print(f"{info['r_version']}, {info['operating_system']}: "
          f"{counts['civil_missing_timestamps_before_subset_in_fixed_window']} civil labels parsed as NA; "
          f"{counts['civil_nonmissing_labels_shifted_in_fixed_window']} shifted.")


if __name__ == "__main__":
    main()
