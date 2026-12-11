"""Export the two complete Maumee summary tables from their saved HTML bodies."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

from lxml import html

HERE = Path(__file__).resolve().parent
RECORD = HERE.parents[2] / "v1-baseline/renderings/phosphorus.json"
HEADERS = ["characteristicGroup", "characteristic", "characteristicUserSupplied",
           "resultCount", "activityCount", "firstActivity", "mostRecentActivity"]


def extract(source, record, target):
    body = source.read_bytes()
    if hashlib.sha256(body).hexdigest() != record["sha256"]:
        raise ValueError("The HTML body differs from the recorded rendering")
    tree = html.fromstring(body, parser=html.HTMLParser(encoding="utf-8"))
    paragraph, = [p for p in tree.xpath("//main//p")
                  if "filtered phosphorus values available" in p.text_content()]
    if f'{record["prose_filtered"]} filtered phosphorus' not in paragraph.text_content():
        raise ValueError("The adjacent prose differs from the rendering receipt")
    node = paragraph.xpath("preceding::script[@type='application/json'][1]")[0]
    if node.get("data-for") != record["widget"]:
        raise ValueError("The preceding widget has an unexpected identifier")
    widget = json.loads(node.text)["x"]
    labels = [th.text_content().replace(" ", "")
              for th in html.fromstring(widget["container"]).xpath("//th")]
    if labels != HEADERS or {len(column) for column in widget["data"]} != {110}:
        raise ValueError("The saved table has unexpected columns or row counts")
    with target.open("w", newline="", encoding="utf-8") as dest:
        writer = csv.writer(dest, lineterminator="\n")
        writer.writerow(labels)
        writer.writerows(zip(*widget["data"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frozen_html", type=Path)
    parser.add_argument("alternate_html", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    records = json.loads(RECORD.read_text())
    for name, path, record in zip(("frozen", "alternate"), (args.frozen_html, args.alternate_html), records):
        extract(path, record, args.output_dir / f"maumee-{name}-table.csv")
