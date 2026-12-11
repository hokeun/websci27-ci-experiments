"""Trace two USGS tutorial claims and exercise them against their saved inputs."""
import argparse
import csv
import hashlib
import io
import json
import re
import subprocess
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SOURCES = json.loads((HERE / "sources.json").read_text())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def checked_file(path, digest):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == digest, f"Checksum mismatch in {path.name}")
    return data


def source_trace():
    history = []
    for s in SOURCES["vignettes"]:
        body = checked_file(HERE / s["file"], s["sha256"])
        blob = b"blob " + str(len(body)).encode() + b"\0" + body
        require(hashlib.sha1(blob).hexdigest() == s["git_blob"], "Unexpected Git blob")
        lines = body.decode().splitlines()
        loc = s["lines"]
        sentence = lines[loc["sentence"] - 1]
        assignment = lines[loc["station_assignment"] - 1]
        station = s["station_id"]
        if s["kind"] == "station":
            start, end = loc["query"]
            require(assignment == f'site1 <- "{station}"' and
                    sum(bool(re.match(r"^site1\s*<-", line)) for line in lines[:start]) == 1,
                    "The date-range call has a different station binding")
            call = "".join("".join(lines[start - 1:end]).split())
            require(call == 'jan_daterange_mean<-read_waterdata_stats_daterange('
                            'monitoring_location_id=site1,parameter_code="00060",'
                            'computation="arithmetic_mean",start_date="2024-01-01",end_date="2024-01-31")'
                    and lines[loc["printed_object"] - 1].strip() == "jan_daterange_mean",
                    "Unexpected date-range calculation or displayed object")
            match = re.search(r"The first row shows the average January, 2024 discharge was about "
                              r"(\d+) cubic feet per second\.", sentence)
            require(match, "Missing literal discharge sentence")
            history.append({"revision": s["ref"], "station_id": station,
                            "sentence": match.group(), "literal_ft3_s": int(match[1])})
        else:
            require(assignment == f'site <- "{station}"' and
                    lines[loc["site_summary"] - 1].strip() ==
                    "data_at_site <- summarize_waterdata_samples(monitoringLocationIdentifier = site)",
                    "The table's population or date restriction differs")
            expr = re.search(r'`r data_at_site\$(\w+)\[data_at_site\$(\w+) == "([^"]+)"\]` '
                             r'(\w+) phosphorus', sentence)
            require(expr and expr.groups()[:2] == ("resultCount", "characteristicUserSupplied"),
                    "Unexpected inline count expression")
            inline = {"station_id": station, "count_column": expr[1], "label_column": expr[2],
                      "selected_characteristic": expr[3], "printed_fraction": expr[4]}
    require(len(history) == 3 and len({row["sentence"] for row in history}) == 1,
            "The three sources do not retain the same sentence")
    edit = SOURCES["station_edit"]
    early, changed = history[:2]
    require((edit["parent"], edit["revision"]) == (early["revision"], changed["revision"]) and
            edit["result_git_blob"] == SOURCES["vignettes"][1]["git_blob"] and
            f'-site1 <- "{early["station_id"]}"' in edit["station_hunk"].splitlines() and
            f'+site1 <- "{changed["station_id"]}"' in edit["station_hunk"].splitlines(),
            "The station assignments differ from the parent-to-child diff")
    return history, inline


def station_rows():
    all_daily = []
    monthly = {}
    for s in SOURCES["daily_responses"]:
        response = json.loads(checked_file(HERE / s["file"], s["sha256"]))
        station = s["station_id"]
        require(response["timeStamp"] == s["source_response_utc"] and
                [link["href"] for link in response["links"] if link["rel"] == "self"] == [s["source_url"]],
                f"Capture identity differs for {station}")
        features = response["features"]
        rows = [f["properties"] for f in features]
        require(len(rows) == response["numberReturned"] == len({f["id"] for f in features}) == 31 and
                {r["time"] for r in rows} == {f"2024-01-{d:02}" for d in range(1, 32)},
                f"Expected exactly one result for each January date at {station}")
        for field in ("time_series_id", "parameter_code", "statistic_id", "approval_status"):
            require({r[field] for r in rows} == {s[field]}, f"Unexpected {field} at {station}")
        require({r["monitoring_location_id"] for r in rows} == {station} and
                {r["unit_of_measure"] for r in rows} == {s["unit"]}, f"Station or units differ at {station}")
        total = sum(Decimal(r["value"]) for r in rows)
        monthly[station] = {"station_id": station, "start": min(r["time"] for r in rows),
                            "end": max(r["time"] for r in rows), "unit": s["unit"], "approved_days": len(rows),
                            "daily_sum": format(total, ".1f"), "mean": format(total / len(rows), ".6f")}
        all_daily.extend(rows)

    # Python only transports the complete property records to base R. R independently
    # validates both time series, selects the days and computes its own sums and means.
    transport = io.StringIO()
    writer = csv.DictWriter(transport, fieldnames=list(all_daily[0]))
    writer.writeheader()
    writer.writerows(all_daily)
    r_out = subprocess.run(["Rscript", "--vanilla", str(HERE / "station_means.R")], check=True,
                           input=transport.getvalue(), text=True, stdout=subprocess.PIPE)
    observed = {s: (int(n), total, mean) for s, n, total, mean in
                csv.reader(io.StringIO(r_out.stdout), delimiter="\t")}
    require(observed == {s: (r["approved_days"], r["daily_sum"], r["mean"]) for s, r in monthly.items()},
            "The R and decimal Python calculations disagree")
    return monthly


def unique_row(table, column, label):
    matches = [row for row in table if row[column] == label]
    require(len(matches) == 1, f"Expected one row identified by {column} = {label!r}")
    return matches[0]


def widget_rows(inline):
    captured = json.loads((ROOT / SOURCES["rendering_receipt"]).read_text())
    tables = {}
    summaries = []
    for source, receipt in zip(SOURCES["renderings"], captured):
        data = checked_file(HERE / source["file"], source["sha256"]).decode()
        rows = list(csv.DictReader(io.StringIO(data)))
        require(source["source_html_sha256"] == receipt["sha256"] and receipt["station"] == inline["station_id"]
                and len(rows) == len({r[inline["label_column"]] for r in rows}) == 110,
                "The widget or its row identities differ")
        for i, row in enumerate(rows, 1):
            row["widget_row"] = i
            row["station_id"] = receipt["station"]
            row["resultCount"] = int(row["resultCount"])
            row["activityCount"] = int(row["activityCount"])
        for saved in receipt["rows"]:
            row = unique_row(rows, inline["label_column"], saved["characteristicUserSupplied"])
            require((row["widget_row"], row["resultCount"]) == (saved["source_row_1_based"], saved["resultCount"]),
                    "Extraction differs from the recorded rendering")
        selected = unique_row(rows, inline["label_column"], inline["selected_characteristic"])
        named_label = inline["selected_characteristic"].rsplit(", ", 1)[0] + ", " + inline["printed_fraction"]
        named = unique_row(rows, inline["label_column"], named_label)
        require(selected[inline["count_column"]] == receipt["prose_filtered"], "Inline count differs from rendering")
        summaries.append({"role": receipt["role"], "printed_filtered_count": receipt["prose_filtered"],
                          "actually_filtered_results": named["resultCount"],
                          "selected_unfiltered_results": selected["resultCount"]})
        tables[receipt["role"]] = rows
    source, = [s for s in SOURCES["vignettes"] if s["kind"] == "fraction"]
    r_out = subprocess.run(["Rscript", "--vanilla", str(HERE / "samples_inline.R"), str(HERE / source["file"]),
                            str(source["lines"]["sentence"]), *(str(HERE / s["file"]) for s in SOURCES["renderings"])],
                           check=True, stdout=subprocess.PIPE, text=True)
    require([int(value) for value in r_out.stdout.splitlines()] == [row["printed_filtered_count"] for row in summaries],
            "The actual inline R expression produced a different number from the saved rendering")
    return tables["frozen audit"], summaries


def service_counts():
    counts = {}
    for s in SOURCES["separate_samples_service"]:
        data = checked_file(ROOT / s["file"], s["file_sha256"]).decode("utf-8-sig")
        rows = list(csv.DictReader(io.StringIO(data)))
        require(all(r["Location_Identifier"] == s["station_id"] and
                    r["Result_CharacteristicUserSupplied"] == s["characteristic"] for r in rows),
                "Service response includes another station or characteristic")
        ids = {r["Result_MeasureIdentifier"] for r in rows}
        require("" not in ids and len(ids) == len(rows), "Missing or repeated service result identifier")
        counts[s["characteristic"]] = len(ids)
    return counts


def generated_flow_fields(row, literal=None):
    fields = {k: row[k] for k in ("station_id", "start", "end", "unit")}
    fields["value"] = round(Decimal(row["mean"])) if literal is None else literal
    return fields


def flow_test(name, row, fields):
    sentence = ("Mean discharge at {station_id} from {start} through {end} "
                "was about {value:,} {unit}.").format(**fields)
    checks = {"station_matches": fields["station_id"] == row["station_id"],
              "interval_matches": (fields["start"], fields["end"]) == (row["start"], row["end"]),
              "number_matches_at_whole_unit": abs(Decimal(fields["value"]) - Decimal(row["mean"])) < Decimal("0.5"),
              "units_match": fields["unit"] == row["unit"]}
    return {"example": name, "sentence": sentence, "checks": checks, "passes": all(checks.values())}


def field_tests(james_row):
    # Specify the sentence independently of the service row used for comparison.
    control = {"station_id": "USGS-02037500", "start": "2024-01-01", "end": "2024-01-31",
               "unit": "ft^3/s", "value": 15787}
    cases = [
        ("Independent James control", control, []),
        ("Station label only", {**control, "station_id": "USGS-05428500"}, ["station_matches"]),
        ("Unit label only", {**control, "unit": "m^3/s"}, ["units_match"]),
        ("Interval end only", {**control, "end": "2024-01-30"}, ["interval_matches"]),
    ]
    results = []
    for name, fields, expected_failures in cases:
        test = flow_test(name, james_row, fields)
        failed = [key for key, passed in test["checks"].items() if not passed]
        require(failed == expected_failures, f"{name}: expected {expected_failures}, observed {failed}")
        results.append(test)
    return results


def phosphorus_test(name, table, inline, selected, printed_fraction=None, *, target_characteristic=None):
    label = selected[inline["label_column"]]
    stem, fraction = label.rsplit(", ", 1)
    declared = stem + ", " + (printed_fraction if printed_fraction is not None else fraction)
    number = selected[inline["count_column"]]
    declared_row = unique_row(table, inline["label_column"], declared)
    noun = "result" if number == 1 else "results"
    sentence = f'The summary for {selected["station_id"]} lists {number:,} {noun} for "{declared}".'
    checks = {"number_matches_selected_row": number == selected["resultCount"],
              "population_matches_selected_row": declared == label,
              "number_matches_named_population": number == declared_row["resultCount"],
              "units_match": inline["count_column"] == "resultCount"}
    if target_characteristic is not None:
        checks["selected_population_matches_target"] = label == target_characteristic
    return {"example": name, "selected_widget_row": selected["widget_row"], "sentence": sentence,
            "checks": checks, "passes": all(checks.values())}


def rebuild():
    history, inline = source_trace()
    monthly = station_rows()
    table, summaries = widget_rows(inline)
    early, changed = history[:2]
    old_row, new_row = monthly[early["station_id"]], monthly[changed["station_id"]]
    unfiltered = unique_row(table, inline["label_column"], inline["selected_characteristic"])
    stem = inline["selected_characteristic"].rsplit(", ", 1)[0]
    filtered = unique_row(table, inline["label_column"], stem + ", " + inline["printed_fraction"])
    # The question specifies its population independently of the tutorial's selector.
    target_characteristic = "Phosphorus as phosphorus, water, filtered"
    generated_unfiltered = phosphorus_test("Unfiltered count with generated characteristic", table, inline, unfiltered,
                                          target_characteristic=target_characteristic)
    tests = [flow_test("Earlier station with literal (control)", old_row,
                       generated_flow_fields(old_row, early["literal_ft3_s"])),
             flow_test("Changed station with surviving literal", new_row,
                       generated_flow_fields(new_row, changed["literal_ft3_s"])),
             flow_test("Changed station with generated number and scope", new_row, generated_flow_fields(new_row)),
             phosphorus_test("Unfiltered count with fixed word", table, inline, unfiltered, inline["printed_fraction"]),
             generated_unfiltered,
             phosphorus_test("Filtered control", table, inline, filtered, target_characteristic=target_characteristic)]
    require([t["passes"] for t in tests] == [True, False, True, False, False, True],
            "Diagnosed examples or matched controls produced unexpected outcomes")
    failures = [key for key, passed in generated_unfiltered["checks"].items() if not passed]
    require(failures == ["selected_population_matches_target"],
            "The internally consistent unfiltered sentence must fail only the independent population check")
    return {"analysis_date": SOURCES["analysis_date"], "discharge_source_history": history,
            "station_months": list(monthly.values()), "maumee_inline": inline, "page_renderings": summaries,
            "separate_service_result_identifiers": service_counts(), "maumee_control_target": target_characteristic,
            "diagnosed_case_illustration": tests,
            "independent_sentence_fields": field_tests(new_row)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write the regenerated JSON after verification")
    args = parser.parse_args()
    result = rebuild()
    require(result == json.loads((HERE / "expected.json").read_text()), "The USGS source-trace receipt differs")
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n")
    for row in result["station_months"]:
        print(f"{row['station_id']}: {row['approved_days']} days, sum {row['daily_sum']}, mean {row['mean']} {row['unit']}")
    for test in result["diagnosed_case_illustration"] + result["independent_sentence_fields"]:
        failed = [name for name, passed in test["checks"].items() if not passed]
        print(f"{test['example']}: {', '.join(failed) + ' failed' if failed else 'match'}")
