"""Check saved RMNP evidence or replay both implementations on a supplied portal ZIP."""
import argparse
import csv
import json
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

from verify_rmnp import CONDITION, PRODUCT, RELEASE, check, sha256_file

HERE = Path(__file__).resolve().parent
EXPORT_SHA256 = "fc60582d9d7b827388c64ff98e9aae1b8b341fe7b260016fe2979862e06960f2"


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def mapping(rows, key, value, cast=str):
    result = {row[key]: cast(row[value]) for row in rows}
    check(result and "" not in result and len(result) == len(rows), f"Empty or duplicate {key}")
    return result


def check_results(directory):
    py = directory / "python"
    r = directory / "r"
    receipt = json.loads((py / "receipt.json").read_text())
    hashes = {name: sha256_file(py / name) for name in
              ("manifest_checksums.csv", "selected_350nm.csv", "taxon_counts.csv")}
    check(hashes == receipt["output_sha256"], "Python output digest differs from receipt")
    scope = (receipt["product"], receipt["release"], receipt["domain"], receipt["site"],
             receipt["package_month"], receipt["package_type"], receipt["release_doi"])
    check(scope == (PRODUCT, RELEASE, "D10", "RMNP", "2020-07", "expanded", "10.48443/W373-V325"),
          "Unexpected package identity")
    files = read_rows(py / "manifest_checksums.csv")
    algorithms = Counter(row["provider_algorithm"] for row in files)
    check(len({row["file"] for row in files}) == len(files) and
          algorithms == receipt["verified_provider_checksums_by_algorithm"] == {"md5": 33},
          "Provider checksum inventory differs from receipt")

    rows = read_rows(py / "selected_350nm.csv")
    check(receipt["filter"] == {"wavelength_nm": 350, "reflectanceCondition": CONDITION} and
          all(float(row["wavelength_nm"]) == 350 and row["reflectanceCondition"] == CONDITION for row in rows),
          "Measurement selection differs from the lesson")
    samples = mapping(rows, "spectralSampleID", "taxonID")
    r_samples = mapping(read_rows(r / "sample_taxa.csv"), "spectralSampleID", "taxonID")
    check(samples == r_samples, "Python and R sample-to-taxon assignments differ")
    counts = Counter(samples.values())
    for path in (py / "taxon_counts.csv", r / "taxon_counts.csv", HERE / "displayed_counts.csv"):
        check(counts == mapping(read_rows(path), "taxonID", "n", int), f"Sample tally differs from {path}")
    check(len(samples) == receipt["selected_rows"] == receipt["distinct_spectral_sample_ids"] ==
          receipt["measurement_csv_files"] and len(counts) == receipt["distinct_taxon_ids"],
          "Sample or taxon totals differ from receipt")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, help="Recompute from this expanded site-month ZIP")
    parser.add_argument("--output", type=Path, default=Path("build/rmnp-portal"),
                        help="Parent for a new run directory on each full replay")
    args = parser.parse_args()
    if args.zip:
        archive = args.zip.resolve(strict=True)
        args.output.mkdir(parents=True, exist_ok=True)
        run = Path(tempfile.mkdtemp(prefix="run-", dir=args.output))
        print(f"Writing independent calculation outputs to {run}", flush=True)
        subprocess.run([sys.executable, str(HERE / "verify_rmnp.py"), "--zip", str(archive),
                        "--out", str(run / "python")], check=True)
        subprocess.run(["Rscript", "--vanilla", str(HERE / "replay_rmnp.R"), str(archive),
                        str(run / "r")], check=True)

    saved = check_results(HERE / "saved")
    check(saved["zip_sha256"] == EXPORT_SHA256, "Saved receipt identifies a different portal export")
    if args.zip:
        fresh = check_results(run)
        check(fresh["output_sha256"] == saved["output_sha256"],
              "Product file inventory or selected measurements differ from the recorded package")
        print(f"Recomputed portal ZIP SHA-256 {fresh['zip_sha256']}")
    else:
        print("Verified saved portal results and receipt.")
    print(f"Python and R agree on {saved['selected_rows']} sample mappings and "
          f"all {saved['distinct_taxon_ids']} displayed taxon counts.")


if __name__ == "__main__":
    main()
