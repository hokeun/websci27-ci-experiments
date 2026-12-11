"""Reproduce the BARR 2017 woodpecker detection-history cell from a NEON portal ZIP."""

import argparse
from collections import Counter
import csv
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
from zipfile import BadZipFile, ZipFile


PRODUCT = "DP1.10003.001"
RELEASE = "RELEASE-2026"
SITE = "BARR"
YEAR = "2017"
MONTH = "2017-07"
SPECIES = "Melanerpes carolinus"
CATALOG_URL = f"https://data.neonscience.org/api/v0/releases/{RELEASE}/products/{PRODUCT}"
HERE = Path(__file__).resolve().parent


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(items, description):
    matches = list(items)
    require(len(matches) == 1, f"Expected one {description}, found {len(matches)}")
    return matches[0]


def survey_key(row):
    year = re.search(r"\d{4}", row["eventID"])
    require(year is not None, f"No year in eventID {row['eventID']!r}")
    return row["plotID"], row["pointID"], year.group(), row["boutNumber"]


def catalog_months(inventory):
    data = json.loads(inventory.read_bytes())["data"]
    require(data["productCode"] == PRODUCT, "Release catalog is for a different product")
    site = unique((s for s in data["siteCodes"] if s["siteCode"] == SITE), SITE)
    release = unique((r for r in site["availableReleases"] if r["release"] == RELEASE), RELEASE)
    return sorted({m for m in release["availableMonths"] if m.startswith(YEAR + "-")})


def projection(table_name):
    with (HERE / f"{table_name}.csv").open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def detection(surveys, counts, months):
    require(all(r["siteID"] == SITE and r["startDate"].startswith(MONTH) for r in surveys + counts),
            "Table contains rows outside the requested site-month")
    usable = [survey_key(row) for row in surveys if row["samplingImpractical"] == "OK"]
    require(all(key[2] == YEAR for key in usable), "Survey year does not match the package")
    valid = set(usable)
    require(len(usable) == len(valid), "Duplicate valid point-survey key")
    joined = [row for row in counts if row["taxonRank"] == "species" and survey_key(row) in valid]
    hits = sum(row["scientificName"] == SPECIES for row in joined)
    complete = months == [MONTH]
    return {
        "perpoint_rows": len(surveys), "valid_point_surveys": len(valid),
        "countdata_rows": len(counts), "joined_species_level_rows": len(joined),
        "target_scientific_name": SPECIES, "target_detection_rows": hits,
        "listed_site_months_for_year": months, "all_listed_months_covered": complete,
        "detection_history_cell": int(hits > 0) if complete and valid else None,
    }


def analyze(archive, inventory):
    months = catalog_months(inventory)
    with ZipFile(archive) as z:
        paths = [i.filename for i in z.infolist() if not i.is_dir()]
        by_name = {PurePosixPath(name).name: name for name in paths}
        require(len(paths) == len(by_name), "Ambiguous filenames in this site-month ZIP")
        locator = unique((n for n in paths if ".manifest." in n and n.endswith(".json")), "manifest")
        manifest = json.loads(z.read(locator))
        release = unique(manifest["releases"], "release")
        package = unique(release["packages"], "site-month package")
        require((release["release"], package["productCode"], package["release"], package["siteCode"],
                 package["month"], package["packageType"]) == (RELEASE, PRODUCT, RELEASE, SITE, MONTH, "expanded"),
                "Unexpected product, release, site, month or package type")
        files = {}
        for item in package["files"]:
            name = item.get("downloadFileName") or item["fileName"]
            require(name in by_name and name not in files, f"Missing or duplicate member {name}")
            content = z.read(by_name[name])
            algorithm = item["checksumAlgorithm"].lower()
            require(len(content) == item["fileSizeBytes"] and
                    hashlib.new(algorithm, content).hexdigest() == item["checksum"].lower(),
                    f"Provider file length or checksum mismatch for {name}")
            files[name] = algorithm

        def table(table_name):
            name = unique((n for n in files if f".{table_name}." in n and n.endswith(".csv")), table_name)
            with z.open(by_name[name]) as raw, io.TextIOWrapper(raw, encoding="utf-8-sig", newline="") as text:
                rows = list(csv.DictReader(text))
            saved = projection(table_name)
            require(saved and [{k: r[k] for k in saved[0]} for r in rows] == saved,
                    f"Distributed {table_name} columns differ from the provider observations")
            return rows

        surveys = table("brd_perpoint")
        counts = table("brd_countdata")

    return {
        "release": RELEASE, "product": PRODUCT, "site": SITE, "year": YEAR,
        "month": package["month"], "package_type": package["packageType"],
        "manifest_timestamp_utc": manifest["timestamp"],
        "zip_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
        "provider_files_verified": dict(Counter(files.values())),
        "release_catalog_url": CATALOG_URL,
        "catalog_sha256": hashlib.sha256(inventory.read_bytes()).hexdigest(),
        **detection(surveys, counts, months),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip_file", type=Path, help="BARR, July 2017 portal ZIP")
    parser.add_argument("--inventory", type=Path,
                        default=Path(__file__).with_name("landbird_release_inventory.json"),
                        help="NEON product record for this release")
    args = parser.parse_args()
    try:
        report = analyze(args.zip_file, args.inventory)
    except (BadZipFile, KeyError, OSError, ValueError) as exc:
        parser.exit(1, f"Verification failed: {exc}\n")
    print(json.dumps(report, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
