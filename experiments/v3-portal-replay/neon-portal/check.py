"""Verify both authenticated portal follow-ups against the release and tutorial displays."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZipFile

from verify_barr_2017 import HERE, RELEASE, SITE, YEAR, analyze, catalog_months, detection, projection, require

ROOT = HERE.parents[2]
RMNP = ROOT / "experiments/v2-source-checks/rmnp-portal"
INVENTORY = HERE / "landbird_release_inventory.json"


def document(path):
    return json.loads(path.read_text(encoding="utf-8"))


def bird_display():
    source = document(HERE / "tutorial-source.json")
    require(document(ROOT / source["capture_receipt"])["sha256"] == source["full_page_sha256"],
            "Tutorial capture identity differs")
    body = (HERE / "barr-display.txt").read_bytes()
    require(hashlib.sha256(body).hexdigest() == source["printed_excerpt_sha256"], "Printed table excerpt differs")
    header, = re.findall(r"^##\s+siteID (.+)$", body.decode(), re.M)
    years = re.findall(r"`(\d{4})`", header)
    row, = re.findall(r"^##\s+\d+\s+BARR\s+(.+)$", body.decode(), re.M)
    cells = dict(zip(years, row.split(), strict=True))
    inventory = document(INVENTORY)["data"]
    sites = set(source["tutorial_sites"])
    require(len(sites) == len(source["tutorial_sites"]), "Duplicate tutorial site")
    coverage = {site["siteCode"]: [m for release in site["availableReleases"] if release["release"] == RELEASE
                                  for m in release["availableMonths"] if m[:4] in years]
                for site in inventory["siteCodes"] if site["siteCode"] in sites}
    require(coverage.keys() == sites and len(years) == len(set(years)), "Tutorial scope differs from catalog")
    return int(cells[YEAR]), {"sites": len(sites), "years": years,
                              "listed_site_months": sum(len(set(months)) for months in coverage.values())}


def check_bird(archive):
    months = catalog_months(INVENTORY)
    computed = detection(projection("brd_perpoint"), projection("brd_countdata"), months)
    saved = document(HERE / "barr-receipt.json")
    require(saved["catalog_sha256"] == hashlib.sha256(INVENTORY.read_bytes()).hexdigest()
            and all(saved[k] == v for k, v in computed.items()), "Bird records differ from the dated receipt")
    require((saved["site"], saved["year"], saved["package_type"], saved["release"],
             saved["product"], saved["provider_files_verified"]) ==
            (SITE, YEAR, "expanded", RELEASE, "DP1.10003.001", {"md5": 9}), "Unexpected BARR package")
    if archive:
        fresh = analyze(archive, INVENTORY)
        for key in saved.keys() - {"zip_sha256", "manifest_timestamp_utc"}:
            require(fresh[key] == saved[key], f"BARR full replay differs in {key}")
        print(f"BARR provider ZIP SHA-256 {fresh['zip_sha256']}")
    r = subprocess.check_output(["Rscript", "--vanilla", str(HERE / "barr_cell.R"), str(HERE)], text=True)
    rrow, = csv.DictReader(io.StringIO(r))
    require([int(rrow[k]) for k in ("valid", "joined", "hits", "cell")] ==
            [computed[k] for k in ("valid_point_surveys", "joined_species_level_rows",
                                   "target_detection_rows", "detection_history_cell")], "R and Python differ")
    displayed, scope = bird_display()
    require(computed["detection_history_cell"] == displayed and computed["all_listed_months_covered"],
            "BARR annual result differs from Gupta's display")
    return {**computed, "site": SITE, "month": saved["month"], "year": YEAR, "product": saved["product"],
            "dated_zip_sha256": saved["zip_sha256"], "displayed_cell": displayed}, scope


def check_spectra(archive):
    command = [sys.executable, str(RMNP / "check.py")]
    if archive:
        command.extend(["--zip", str(archive)])
    subprocess.run(command, check=True)
    saved = document(HERE / "rmnp-receipt.json")
    earlier = document(RMNP / "saved/python/receipt.json")
    for key in ("product", "site", "package_month", "package_type", "release", "filter", "selected_rows",
                "distinct_taxon_ids", "output_sha256", "verified_provider_checksums_by_algorithm"):
        require(saved[key] == earlier[key], f"RMNP product or measurement differs in {key}")
    with (HERE / "rmnp-product-sha256.csv").open() as handle:
        hashes = {r["file"]: r["sha256"] for r in csv.DictReader(handle)}
    with (RMNP / "saved/python/manifest_checksums.csv").open() as handle:
        require(hashes.keys() == {r["file"] for r in csv.DictReader(handle)}, "RMNP product inventory differs")
    if archive:
        with ZipFile(archive) as z:
            members = {Path(n).name: n for n in z.namelist() if not n.endswith("/")}
            for name, digest in hashes.items():
                require(hashlib.sha256(z.read(members[name])).hexdigest() == digest, f"RMNP bytes differ for {name}")
    with (RMNP / "displayed_counts.csv").open() as handle:
        displayed = list(csv.DictReader(handle))
    require(len(displayed) == saved["distinct_taxon_ids"] and
            sum(int(r["n"]) for r in displayed) == saved["selected_rows"], "RMNP displayed counts differ")
    return {"site": saved["site"], "month": saved["package_month"], "product": saved["product"],
            "dated_zip_sha256": saved["zip_sha256"], "samples": saved["selected_rows"], "taxa_reproduced": saved["distinct_taxon_ids"],
            "taxa_displayed": len(displayed), "matching_product_files": len(hashes)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, help="Directory containing the two original NEON ZIPs")
    parser.add_argument("--output", type=Path, help="Write the verified figure inputs as JSON")
    args = parser.parse_args()
    paths = [args.data_dir / name if args.data_dir else None for name in
             ("NEON_spectra-field.zip", "NEON_count-landbird.zip")]
    spectra = check_spectra(paths[0])
    bird, scope = check_bird(paths[1])
    retrieved = {(case["product"], case["site"], case["month"]) for case in (spectra, bird)}
    require(retrieved == {("DP1.30012.001", "RMNP", "2020-07"), ("DP1.10003.001", "BARR", "2017-07")},
            "The two dated receipts do not cover the requested packages")
    results = {"field-spectra": spectra, "bird-occupancy": bird, "tutorial_scope": scope,
               "retrieved_site_month_packages": len(retrieved)}
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"Authenticated portal follow-up: {results['retrieved_site_month_packages']}/2 site-month packages. "
          f"RMNP: {spectra['taxa_reproduced']}/{spectra['taxa_displayed']} taxon counts from {spectra['samples']} samples. "
          f"BARR: {bird['valid_point_surveys']} valid surveys, {bird['joined_species_level_rows']} joined species records, "
          f"{bird['target_detection_rows']} detections; computed and displayed cell {bird['displayed_cell']}.")


if __name__ == "__main__":
    main()
