"""Prepare the attributed USGS inputs for offline review from digest-verified local captures."""
import argparse
import csv
import gzip
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from run_case import HERE, digest, load, verified_file

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--decoder", required=True, help="Python interpreter with PyArrow 24.0.0")
parser.add_argument("out", type=Path, help="new or empty directory")
args = parser.parse_args()
args.out.mkdir(parents=True, exist_ok=True)
if any(args.out.iterdir()):
    parser.error("Choose an empty directory")
manifest = {}

def record(name, receipt, **extra):
    manifest[name] = dict(provider="U.S. Geological Survey", query=receipt["url"],
                          retrieved_at_utc=receipt["finished_at"], http_status=receipt["http_status"],
                          provider_sha256=receipt["sha256"], file_sha256=digest(args.out / name), **extra)

for name, src in [("james-daily-a.json", "A/usgs-daily-series.json"),
                  ("james-daily-b.parquet", "B/usgs-daily-parquet.json")]:
    ref = load(Path("data/reconstructions") / src)
    shutil.copyfile(verified_file(ref), args.out / name)
    record(name, ref, transformation="original captured bytes")

ref = load("data/reconstructions/B/usgs-daily-parquet.json")
with tempfile.TemporaryDirectory() as tmp:
    full = Path(tmp)/"full.csv"
    subprocess.run([args.decoder, str(HERE/"parquet_rows.py"), str(verified_file(ref)), str(full)], check=True)
    name = "james-daily-b-all.csv.gz"
    # Set the gzip timestamp and embedded original filename explicitly.
    with (args.out/name).open("wb") as stream, gzip.GzipFile(fileobj=stream, filename="", mode="wb", mtime=0) as target:
        target.write(full.read_bytes())
    record(name, ref, transformation="all Parquet rows, eight fields, in source row order; gzip transport",
           uncompressed_sha256=digest(full))

for fraction, src in [("filtered", "A/usgs-samples-filtered.json"),
                      ("unfiltered", "B/usgs-phosphorus-unfiltered.json")]:
    ref = load(Path("data/reconstructions") / src)
    name = "maumee-" + fraction + ".csv"
    fields = ("Location_Identifier", "Result_CharacteristicUserSupplied", "Result_MeasureIdentifier", "LastChangeDate")
    with verified_file(ref).open(encoding="utf-8-sig", newline="") as source, (args.out/name).open("w", newline="") as target:
        writer = csv.DictWriter(target, fields, lineterminator="\n")
        writer.writeheader()
        for row in csv.DictReader(source):
            if row["Org_Identifier"] != "USGS" or row["ProviderName"] != "USGS":
                raise ValueError("Unexpected provider in public projection")
            writer.writerow({k:row[k] for k in fields})
    record(name, ref, transformation="all returned rows, four fields retained in original order", fields=fields)
with (args.out/"sources.json").open("x") as f:
    json.dump(manifest, f, indent=2)
    f.write("\n")
