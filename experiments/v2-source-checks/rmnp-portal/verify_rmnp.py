#!/usr/bin/env python3
"""Recompute the July 2020 NEON field-spectra taxon table from a portal ZIP."""

import argparse
import csv
import hashlib
import io
import json
import sys
import zipfile
from collections import Counter
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

PRODUCT = "DP1.30012.001"
RELEASE = "RELEASE-2026"
CONDITION = "top of foliage (sunward) on black reference"


def check(test, message):
    if not test:
        raise ValueError(message)


def one(values, label):
    values = list(values)
    check(len(values) == 1, f"Expected one {label}, found {len(values)}")
    return values[0]


@contextmanager
def csv_rows(z, name):
    with z.open(name) as raw, io.TextIOWrapper(raw, encoding="utf-8-sig", newline="") as source:
        yield csv.DictReader(source)


def index_table(z, name):
    index = {}
    with csv_rows(z, name) as rows:
        for row in rows:
            k = row["spectralSampleID"]
            check(k and k not in index, f"Missing or duplicate spectralSampleID in {name}")
            index[k] = row
    check(index, f"Empty table {name}")
    return index


def write_csv(path, header, rows):
    with path.open("w", encoding="utf-8", newline="") as out:
        w = csv.writer(out, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def sha256_file(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def replay(archive, out):
    with zipfile.ZipFile(archive) as z:
        bad = z.testzip()
        check(bad is None, f"Bad ZIP CRC for {bad}")
        names = [i.filename for i in z.infolist() if not i.is_dir()]
        by_name = {PurePosixPath(n).name: n for n in names}
        check(len(by_name) == len(names), "Duplicate member names in ZIP")
        manifest_name = one((n for n in names if ".manifest." in n and n.endswith(".json")), "manifest")
        manifest = json.loads(z.read(manifest_name))
        packages = [(r, p) for r in manifest["releases"] for p in r["packages"]]
        r, p = one(packages, "package in this case download")
        check(r["release"] == RELEASE and all(p[k] == v for k, v in {
            "release": RELEASE, "productCode": PRODUCT, "siteCode": "RMNP", "domainCode": "D10",
            "month": "2020-07", "packageType": "expanded",
        }.items()), "This archive does not identify the expanded RMNP site-month of RELEASE-2026")
        declared = set()
        checksums = []
        for e in p["files"]:
            f = e.get("downloadFileName") or e["fileName"]
            check(f not in declared and f in by_name, f"Duplicate or missing member {f}")
            declared.add(f)
            b = z.read(by_name[f])
            alg = e["checksumAlgorithm"].lower()
            digest = hashlib.new(alg, b).hexdigest()
            check(len(b) == e["fileSizeBytes"] and digest == e["checksum"].lower(), f"Manifest mismatch for {f}")
            checksums.append((f, len(b), alg, digest))
        docs = set()
        for e in manifest["documents"]:
            f = e.get("downloadFileName") or e["fileName"]
            check(f in by_name and z.getinfo(by_name[f]).file_size == e["fileSizeBytes"], f"Missing or incorrect document {f}")
            docs.add(f)
        check(set(by_name) == (declared | docs | {PurePosixPath(manifest_name).name}), "Unlisted files in ZIP")

        def table(which):
            f = one((n for n in declared if f".{which}." in n and n.endswith(".csv")), which)
            return index_table(z, by_name[f])

        meta, spec = table("fsp_sampleMetadata"), table("fsp_spectralData")
        check(set(meta) == set(spec), "Spectral-index and metadata sample IDs differ")
        members = {f for f in declared if f.startswith("FSP_") and f.endswith(".csv")}
        ids_to_files = {i: row["downloadFileName"] for i, row in spec.items()}
        check(set(ids_to_files.values()) == members and len(ids_to_files) == len(members),
              "Index does not map one-to-one to spectral measurement members")
        selected, total_rows, band_sets = [], 0, []
        for sample, file in sorted(ids_to_files.items()):
            m, s = meta[sample], spec[sample]
            check(m["siteID"] == "RMNP" and m["collectDate"].startswith("2020-07") and m["taxonID"], f"Scope or taxon for {sample}")
            check(all(m[k] == s[k] for k in ("collectDate","locationID","spectralSampleCode")), f"Metadata/index keys disagree for {sample}")
            checks, bands = [], set()
            with csv_rows(z, by_name[file]) as rows:
                for row in rows:
                    total_rows += 1
                    check(row["spectralSampleID"] == sample, f"Unexpected sample ID in {file}")
                    if row["reflectanceCondition"] != CONDITION:
                        continue
                    wavelength = float(row["wavelength"])
                    bands.add(wavelength)
                    if wavelength == 350:
                        # This is a count of samples. Missing reflectance is not an exclusion in the lesson.
                        checks.append((sample, m["taxonID"], 350, row["reflectanceCondition"], row["reflectance"]))
            selected.append(one(checks, f"selected row for {sample}"))
            band_sets.append(bands)
        check(all(b == band_sets[0] for b in band_sets), "Selected-condition wavelength grids vary by sample")
        bands = sorted(band_sets[0])
        counts = Counter(x[1] for x in selected)
        out.mkdir(parents=True, exist_ok=True)
        write_csv(out / "selected_350nm.csv", ("spectralSampleID","taxonID","wavelength_nm","reflectanceCondition","reflectance"), selected)
        write_csv(out / "taxon_counts.csv", ("taxonID","n"), sorted(counts.items(), key=lambda pair: (-pair[1], pair[0])))
        write_csv(out / "manifest_checksums.csv", ("file","bytes","provider_algorithm","verified_digest"), sorted(checksums))
        receipt = {
            "product": PRODUCT, "release": RELEASE, "release_doi": "10.48443/W373-V325",
            "site": p["siteCode"], "domain": p["domainCode"], "package_month": p["month"], "package_type": p["packageType"],
            "package_generated_utc": p["generationDate"], "download_manifest_timestamp_utc": manifest["timestamp"],
            "outer_request_start_utc": manifest["startDate"], "outer_request_end_utc": manifest["endDate"],
            "zip_bytes": archive.stat().st_size, "zip_sha256": sha256_file(archive),
            "verified_provider_checksums_by_algorithm": dict(Counter(row[2] for row in checksums)),
            "supplemental_documents_size_checked": len(docs), "measurement_csv_files": len(members), "measurement_rows_before_filter": total_rows,
            "filter": {"reflectanceCondition": CONDITION, "wavelength_nm": 350},
            "selected_rows": len(selected), "distinct_spectral_sample_ids": len({x[0] for x in selected}), "distinct_taxon_ids": len(counts),
            "selected_condition_grid_per_sample": {"distinct_wavelengths": len(bands), "minimum_nm": bands[0], "maximum_nm": bands[-1],
                "step_sizes_nm": sorted({b-a for a,b in zip(bands, bands[1:])})},
            "output_sha256": {n: sha256_file(out / n) for n in ("manifest_checksums.csv","selected_350nm.csv","taxon_counts.csv")}
        }
        (out / "receipt.json").write_text(json.dumps(receipt, indent=2, sort_keys=True)+"\n", encoding="utf-8")
        return receipt, counts


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--zip", type=Path, required=True, help="Expanded RMNP site-month portal ZIP")
    arg.add_argument("--out", type=Path, required=True, help="Directory for measurements, counts and receipt")
    args = arg.parse_args()
    try:
        receipt, counts = replay(args.zip, args.out)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as e:
        sys.exit(f"Verification failed: {e}")
    print(f'{receipt["distinct_taxon_ids"]} taxa from {receipt["selected_rows"]} spectral samples. '
          f'{sum(receipt["verified_provider_checksums_by_algorithm"].values())} provider checksums matched.')
    print("  ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))))


if __name__ == "__main__":
    main()
