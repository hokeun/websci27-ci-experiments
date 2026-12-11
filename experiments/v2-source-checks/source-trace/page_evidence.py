"""Verify the nine page decisions and their offline reader guide against the frozen records."""
import argparse
import csv
import hashlib
import io
import json
import re
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from lxml import html
from usgs.extract_tables import extract

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
EVIDENCE = ROOT / "review/page-evidence"

TITLES = {
    "field-spectra": "Explore Field Spectra Data - Scaling Ground and Airborne Observations",
    "bird-occupancy": "Estimating Bird Occupancy and Detection Using NEON Observational Data",
    "classification-training": "Random Forest Species Classification using AOP and TOS data in GEE",
    "soil-duplicates": "New Resources for Working with NEON Data",
    "macroinvertebrate-richness": "Explore and work with NEON biodiversity data from aquatic ecosystems",
    "harvard-missing": "Time Series 03: Cleaning & Subsetting Time Series Data in R - NoData Values & Subset by Date",
    "filtered-phosphorus": "Introducing read_waterdata_samples",
    "january-discharge": "Introducing read_waterdata_statistics_*",
    "choptank-rows": "Introduction to the dataRetrieval package",
}

# Inclusive line numbers in the original response bodies. For the two missing
# results these span the training assessment and the complete Unit Data section.
SECTIONS = {
    "field-spectra": (789, 802, "Bridget Hass", "printed table",
                      "Seven taxonID rows after the 350 nm filter; n counts samples within each taxon."),
    "bird-occupancy": (1144, 1174, "Anushka Gupta", "printed table",
                       "Estimate in the psi row (occupancy); the next row, p, estimates detection."),
    "classification-training": (845, 895, "John Musinsky and Bridget Hass", "code without numerical output",
                                "The training command prints to the Earth Engine console. The page gives 0.99 in prose."),
    "soil-duplicates": (663, 674, "Claire K. Lunch", "printed message",
                        "The first removeDups call reports no duplicate soil-moisture keys."),
    "macroinvertebrate-richness": (1190, 1215, "Eric R. Sokol", "printed scalar",
                                   "The mean of order-zero Hill richness is 30.17635 taxa per sample."),
    "harvard-missing": (860, 878, "Megan A. Jones, Marisa Guarinello, Courtney Soderberg and Leah A. Wasser",
                        "printed scalar", "The sum of is.na(airt) is two. The interval count occurs in prose."),
    "filtered-phosphorus": (180, 203, "Laura A. DeCicco", "embedded widget",
                            "resultCount is one for filtered (row 107) and 1,318 for unfiltered (row 3)."),
    "january-discharge": (473, 531, "U.S. Geological Survey", "printed table",
                          "Row 1 is the January 2024 month at USGS-02037500; value is 15787.097 ft^3/s."),
    "choptank-rows": (588, 608, "Laura A. DeCicco and Robert M. Hirsch", "code without numerical output",
                      "The assignment is followed by prose giving 96. The page displays neither rows nor a count."),
}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def digest(body):
    return hashlib.sha256(body).hexdigest()


def lines(body, first, last):
    return b"".join(body.splitlines(keepends=True)[first - 1:last])


def widget_table():
    records = json.loads((ROOT / "experiments/v1-baseline/renderings/phosphorus.json").read_text())
    with TemporaryDirectory() as temp:
        for name, file, record in zip(("frozen", "alternate"), ("filtered-phosphorus", "maumee-alternate"),
                                      records, strict=True):
            out = Path(temp) / f"maumee-{name}-table.csv"
            extract(EVIDENCE / f"sources/{file}.html.txt", record, out)
            check(out.read_bytes() == (HERE / "usgs/inputs" / out.name).read_bytes(),
                  f"The complete {name} widget differs from its saved projection")
        return read_csv(Path(temp) / "maumee-frozen-table.csv")


def displayed_value(cid, fragment, widget):
    code = "\n".join(node.text_content() for node in fragment.xpath(".//pre"))
    if cid == "field-spectra":
        rows = re.findall(r"^##\s+\d+\s+(\w+)\s+(\d+)\s*$", code, re.M)
        expected = read_csv(HERE.parent / "rmnp-portal/displayed_counts.csv")
        check(rows == [(r["taxonID"], r["n"]) for r in expected], "Spectra display differs")
        return str(len(rows))
    if cid == "soil-duplicates":
        check(re.search(r"moisturedups <- removeDups\(sls_soilMoisture,\s*variables_10086\)\s*"
                        r"## No duplicated key values found!", code), "Missing soil-moisture result")
        return "0"
    if cid == "filtered-phosphorus":
        filtered = [r for r in widget if r["characteristicUserSupplied"] == "Phosphorus as phosphorus, water, filtered"]
        row, = filtered
        return row["resultCount"]
    if cid in {"classification-training", "choptank-rows"}:
        command, prose = (("print('Train Accuracy', train_accuracy);", "close to 0.99")
                          if cid == "classification-training" else ("dischargeUnit <-", "contains 96 rows"))
        paragraphs = " ".join(" ".join(p.text_content().split()) for p in fragment.xpath(".//p"))
        check(command in code and prose in paragraphs, f"Missing command or prose for {cid}")
        media = fragment.xpath(".//img|.//svg|.//canvas|.//video|.//iframe|.//script|.//object|.//table|"
                              ".//*[@hidden or @role='tab' or @role='tabpanel' or @data-toggle='tab']")
        check(not media and not re.search(r"^\s*(?:##|#>|\[1\])", code, re.M),
              f"Inspect an additional output or alternate panel in {cid}")
        return ""
    patterns = {
        "bird-occupancy": r"^##\s+1\s+psi\s+([\d.]+)\s",
        "macroinvertebrate-richness": r"mean\(\)\s*## \[1\] ([\d.]+)",
        "harvard-missing": r"sum\(is.na\(harMet15.09.11\$airt\)\)\s*## \[1\] (\d+)",
        "january-discharge": r"^#> 1\s+([\d.]+)\s+31\s+approved\b",
    }
    value, = re.findall(patterns[cid], code, re.M)
    return value


def source_view(fragment, widget):
    blocks = []
    for node in fragment:
        tag = node.tag
        if tag == "script" and node.get("data-for"):
            blocks.append("<table><caption>Phosphorus rows from the embedded widget, in display order</caption>"
                          "<tr><th>Row</th><th>characteristicUserSupplied</th><th>resultCount</th>"
                          "<th>activityCount</th></tr>")
            for n, row in enumerate(widget, 1):
                label = row["characteristicUserSupplied"]
                if label in {"Phosphorus as phosphorus, water, filtered", "Phosphorus as phosphorus, water, unfiltered"}:
                    blocks.append(f"<tr><td>{n}</td><td>{escape(label)}</td><td>{row['resultCount']}</td>"
                                  f"<td>{row['activityCount']}</td></tr>")
            blocks.append("</table>")
        elif tag in {"ul", "ol"}:
            start = f' start="{int(node.get("start"))}"' if node.get("start") else ""
            blocks.append(f"<{tag}{start}>" + "".join(f"<li>{escape(li.text_content())}</li>" for li in node)
                          + f"</{tag}>")
        elif tag in {"pre", "p", "h2", "h3", "h4"} or node.get("class") == "sourceCode":
            block = "pre" if tag == "div" else ("h3" if tag.startswith("h") else tag)
            blocks.append(f"<{block}>{escape(node.text_content().strip())}</{block}>")
    return "\n".join(blocks)


def check_links(document):
    tree = html.fromstring(document)
    ids = tree.xpath("//*[@id]/@id")
    check(len(ids) == len(set(ids)) and set(ids) == set(SECTIONS), "Reader guide anchors differ")
    for url in tree.xpath("//a/@href"):
        target = urlsplit(url)
        if target.scheme == "https":
            continue
        if target.path:
            check((EVIDENCE / target.path).is_file(), f"Missing reader file {target.path}")
        if target.fragment:
            check(target.fragment in ids, f"Missing reader anchor {target.fragment}")


def verify(originals=None, write=False):
    claims = [r for r in read_csv(ROOT / "data/claims/claims.csv") if r["cohort"] == "main"]
    results = {r["claim_id"]: r for r in read_csv(ROOT / "results/claims.csv") if r["cohort"] == "main"}
    reviewed = {r["claim_id"]: r["original_classification"] for r in read_csv(ROOT / "data/claims/author_review.csv")
                if r["author_review_status"] == "source_reviewed"}
    check(len(claims) == len(results) == 9 and {r["claim_id"] for r in claims} == set(SECTIONS)
          == set(results) == set(reviewed), "The nine main claim IDs differ")
    index, sections, contents = [], [], []
    for claim in claims:
        cid, sha, unit = (claim[k] for k in ("claim_id", "page_sha256", "unit_id"))
        first, last, author, kind, note = SECTIONS[cid]
        receipt = json.loads((ROOT / "data/snapshots" / unit / f"{sha}.json").read_text())
        check(receipt["sha256"] == sha and receipt["unit_id"] == unit
              and claim["source_url"] in (receipt["url"], receipt["resolved_url"]), f"Receipt differs for {cid}")
        whole = claim["portal"] == "USGS"
        rel = f"sources/{cid}.html.txt"
        path = EVIDENCE / rel
        if originals:
            original = (originals / unit / f"{sha}.html").read_bytes()
            check(digest(original) == sha and len(original) == receipt["bytes"], f"Original differs for {cid}")
            page = html.fromstring(original.decode("utf-8"))
            title, = page.xpath("//h1")
            check(" ".join(title.text_content().split()) == TITLES[cid], f"Page title differs for {cid}")
            selected = original if whole else lines(original, first, last)
            if write:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(selected)
            check(path.read_bytes() == selected, f"Evidence differs from original for {cid}")
        body = path.read_bytes()
        if whole:
            check(digest(body) == sha and len(body) == receipt["bytes"], f"Distributed original differs for {cid}")
        excerpt = lines(body, first, last) if whole else body
        fragment = html.fragment_fromstring(excerpt.decode("utf-8"), create_parent="div")
        widget = widget_table() if cid == "filtered-phosphorus" else []
        observed = displayed_value(cid, fragment, widget)
        classification = results[cid]["page_result"]
        check(observed == claim["display_value"] == results[cid]["display_normalized"]
              and classification == reviewed[cid], f"Display or reviewed classification differs for {cid}")
        index.append(dict(claim_id=cid, provider=claim["portal"], tutorial_title=TITLES[cid],
                          source_url=claim["source_url"], source_locator=claim["locator"],
                          captured_at_utc=receipt["captured_at"], page_sha256=sha, quantity=claim["measure"],
                          prose_value=claim["prose_value"], unit=claim["unit"], observation_type=kind,
                          observation=note, displayed_value=observed, page_result=classification,
                          reviewer_location=f"index.html#{cid}", source_form="full HTML" if whole else "HTML excerpt",
                          source_file=rel, source_file_sha256=digest(body), first_line=first, last_line=last,
                          excerpt_sha256=digest(excerpt), credit=author))
        title = escape(claim["measure"])
        contents.append(f'<li><a href="#{cid}">{title}</a></li>')
        sections.append(f'<section id="{cid}"><h2>{title}</h2><p>{escape(kind)}. {escape(note)}</p>'
                        f'<p>{escape(author)} · {claim["portal"]} · {receipt["captured_at"]}. '
                        f'<a href="{rel}">Captured source</a>, original lines {first}–{last}. '
                        f'<a href="{escape(claim["source_url"], quote=True)}">{escape(TITLES[cid])}</a>.</p>\n'
                        f'{source_view(fragment, widget)}\n</section>')
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=index[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(index)
    document = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Evidence for the nine tutorial claims</title>
<style>body{max-width:52rem;margin:2rem auto;padding:0 1rem;font:1rem/1.55 Georgia,serif;color:#1b272d}
h1,h2,h3,th{line-height:1.25}section{border-top:1px solid #aaa;margin:2rem 0}pre{white-space:pre-wrap;
overflow-wrap:anywhere;background:#f4f5f5;padding:1rem;font-size:.9em}table{border-collapse:collapse}
th,td{padding:.35rem;border:1px solid #aaa;text-align:left}a{color:#145471}</style>
<h1>Evidence for the nine tutorial claims</h1>
<p>Each entry shows the dated page text and code in reading order. The Maumee entry displays the two
phosphorus rows from its interactive table. Source files open as plain text. The
<a href="index.csv">evidence index</a> records the original and excerpt digests, units and classifications.
See the <a href="../../DATA-NOTICES.md">source credits and terms</a>.</p>
<ol>""" + "\n".join(contents) + "</ol>\n" + "\n".join(sections) + "\n</html>\n"
    for name, data in (("index.csv", stream.getvalue()), ("index.html", document)):
        target = EVIDENCE / name
        if write:
            target.write_bytes(data.encode())
        check(target.read_bytes() == data.encode(), f"Regenerated {name} differs from the distributed index")
    check_links(document)
    print("9/9 reviewed decisions have contemporaneous evidence: 3 full HTML files and 6 exact excerpts.")
    print("Verified both complete 110-row Maumee widgets and all nine offline locators.")
    if originals:
        print("All nine original HTML bodies match their receipt digests and byte counts.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--originals", type=Path, help="Also compare to the original raw/pages directory")
    parser.add_argument("--write", action="store_true", help="Rebuild the index and source files from verified originals")
    args = parser.parse_args()
    if args.write and not args.originals:
        parser.error("--write requires --originals")
    verify(args.originals, args.write)
