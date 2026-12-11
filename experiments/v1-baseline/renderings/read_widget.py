"""Extract the Maumee prose and two identified DT rows from one saved HTML body."""
import argparse
import hashlib
import json
import re
from pathlib import Path

from lxml import html


def extract(body):
    tree = html.fromstring(body, parser=html.HTMLParser(encoding="utf-8"))
    prose, = [p for p in tree.xpath("//main//p") if "filtered phosphorus values available" in p.text_content()]
    match = re.search(r"([\d,]+) filtered phosphorus values available", prose.text_content())
    station, = {s for s in re.findall(r'USGS-\d+', tree.xpath('//main')[0].text_content().split(prose.text_content())[0]) if s == 'USGS-04183500'}
    widget = prose.xpath("preceding::script[@type='application/json'][1]")[0]
    data = json.loads(widget.text)["x"]
    cols = ["".join(h.itertext()).replace(" ", "").lower() for h in html.fromstring(data["container"]).xpath("//th")]
    labels = data["data"][cols.index("characteristicusersupplied")]
    counts = data["data"][cols.index("resultcount")]
    rows = []
    for fraction in ("filtered", "unfiltered"):
        label = f"Phosphorus as phosphorus, water, {fraction}"
        idx, = [i for i, s in enumerate(labels) if s == label]
        rows.append({"characteristicUserSupplied": label, "resultCount": counts[idx], "source_row_1_based": idx + 1})
    return {"sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body), "station": station,
            "prose_filtered": int(match[1].replace(",", "")), "prose_html_line": prose.sourceline,
            "widget": widget.get("data-for"), "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html", type=Path)
    args = parser.parse_args()
    print(json.dumps(extract(args.html.read_bytes()), indent=2))
