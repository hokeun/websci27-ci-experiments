#!/usr/bin/env python3
"""Freeze the official catalog listings and capture their linked tutorial HTML."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import hashlib
import io
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urljoin, urlsplit, urlunsplit

from lxml import html

from audit import csvtext, emit, read
from snapshot import ROOT, capture


NEON = "https://www.neonscience.org/resources/learning-hub/tutorials"
USGS = "https://water.code-pages.usgs.gov/dataRetrieval/articles/index.html"
FRAME_COLUMNS = ("portal", "url", "resolved_url", "captured_at", "sha256", "receipt", "frame_rule")
CAPTURE_COLUMNS = ("resolved_url", "captured_at", "sha256", "bytes", "method")
LIST_COLUMNS = ("portal", "unit_id", "url", "title", "index", *CAPTURE_COLUMNS, "error")
PAGES = ROOT / "raw/pages"


def local_html(entry, pages=PAGES):
    path = pages / entry["unit_id"] / (entry["sha256"] + ".html")
    body = path.read_bytes()
    if len(body) != int(entry["bytes"]) or hashlib.sha256(body).hexdigest() != entry["sha256"]:
        raise ValueError(f"Original capture differs from its record: {path}")
    return html.parse(io.BytesIO(body))


def capture_missing(unit_id, url, *, write_receipt=True):
    receipts = sorted((ROOT / "data/snapshots" / unit_id).glob("*.json"))
    for receipt in receipts:
        entry = json.loads(receipt.read_text())
        local = ROOT / "raw/pages" / unit_id / (entry["sha256"] + ".html")
        if local.exists() and entry["url"] == url:
            return entry
    return capture(unit_id, url, write_receipt=write_receipt)


def receipt_path(entry):
    return f'data/snapshots/{entry["unit_id"]}/{entry["sha256"]}.json'


def links(entry):
    for a in local_html(entry).xpath("//main//a[@href]"):
        address = urlsplit(urljoin(entry["resolved_url"], a.get("href")))
        yield urlunsplit(address._replace(fragment="")), " ".join(a.text_content().split())


def neon_frames():
    pages = {0: NEON}
    captured = {}
    while pages.keys() - captured.keys():
        page = min(pages.keys() - captured.keys())
        entry = capture_missing("neon-catalog" if page == 0 else f"neon-catalog-{page + 1}", pages[page])
        captured[page] = entry
        for target, _ in links(entry):
            parsed = urlsplit(target)
            if (parsed.netloc, parsed.path) != (urlsplit(NEON).netloc, urlsplit(NEON).path):
                continue
            value = parse_qs(parsed.query).get("page", [""])[0]
            if value.isdigit():
                pages.setdefault(int(value), target)
    return list(captured.values())


def listings(portal, entry):
    base = urlsplit(NEON if portal == "NEON" else USGS)
    prefix = base.path if portal == "NEON" else base.path.rsplit("/", 1)[0]
    for target, title in links(entry):
        address = urlsplit(target)
        if address.netloc != base.netloc or not address.path.startswith(prefix + "/") or target == USGS:
            continue
        if portal == "NEON" and title == "Start Tutorial":
            continue
        if not title or address.query:
            continue
        slug = address.path.rsplit("/", 1)[-1].removesuffix(".html").lower()
        unit_id = portal.lower() + "-" + re.sub(r"[^a-z0-9_-]", "-", slug)
        if target == NEON + "/neon-saat-temp-r":
            unit_id = "neon-saat"
        yield {"portal": portal, "unit_id": unit_id, "url": target, "title": title, "index": entry["url"]}


def listed_capture(row):
    # Earlier catalog tables stored a path to the capture metadata.
    if row.get("receipt"):
        return json.loads((ROOT / row["receipt"]).read_text())
    return row


def freeze_page(row, known):
    entry = known.get((row["unit_id"], row["url"]))
    if entry is None:
        try:
            entry = capture_missing(row["unit_id"], row["url"], write_receipt=False)
        except (OSError, ValueError) as error:
            return {**row, "error": str(error)}
    return {**row, **{key: entry[key] for key in CAPTURE_COLUMNS}, "error": ""}


def freeze():
    catalogs = {
        "NEON": (neon_frames(), "All pages of the unfiltered official tutorial index."),
        "USGS": ([capture_missing("usgs-catalog", USGS)], "All linked articles/vignettes in the package's official index."),
    }
    found, frames = {}, []
    for portal, (entries, rule) in catalogs.items():
        for entry in entries:
            frames.append({
                **{key: entry[key] for key in ("url", "resolved_url", "captured_at", "sha256")},
                "portal": portal, "frame_rule": rule, "receipt": receipt_path(entry),
            })
            for row in listings(portal, entry):
                found.setdefault(row["url"], row)

    ids = [row["unit_id"] for row in found.values()]
    if len(set(ids)) != len(ids):
        raise ValueError("Catalog slugs collide. Assign distinct unit identifiers before capturing pages.")

    page_list = ROOT / "data/frames/listed_pages.csv"
    previous = [listed_capture(row) for row in read(page_list)] if page_list.exists() else []
    known = {(entry["unit_id"], entry["url"]): entry for entry in previous if entry.get("sha256")}
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(partial(freeze_page, known=known), found.values()))
    emit(ROOT / "data/frames/frames.csv", csvtext(frames, FRAME_COLUMNS))
    emit(page_list, csvtext(rows, LIST_COLUMNS))
    for portal in catalogs:
        subset = [row for row in rows if row["portal"] == portal]
        print(f"{portal}: {len(subset)} listed URLs, {sum(bool(row['error']) for row in subset)} capture failures")


def article_body(tree):
    """Read the provider's article content, without navigation or related cards."""
    content = tree.xpath("//div[@id='main' and @role='main'] | //div[@id='main']/main | //main[@id='main'] | //main")
    return content[0] if content else tree.getroot()


def extract_text(row, prose_only, pages=PAGES):
    row = listed_capture(row)
    if not row.get("sha256"):
        return row["error"]
    article = article_body(local_html(row, pages))
    for el in article.xpath(".//nav | .//footer | .//script | .//style | .//noscript | .//aside"):
        el.drop_tree()
    if prose_only:
        for el in article.xpath(".//pre"):
            el.drop_tree()
    blocks = article.xpath(".//h1 | .//h2 | .//h3 | .//h4 | .//h5 | .//p | .//li[not(p)] | .//figcaption | .//td | .//pre | .//textarea")
    lines = [f"{el.tag}\t{' '.join(el.text_content().split())}" for el in blocks if el.text_content().strip()]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--freeze", action="store_true", help="Fetch uncaptured catalog pages and listed tutorials")
    actions.add_argument("--extract", nargs="?", const=PAGES, type=Path, metavar="PAGES",
                         help="Extract screening text from the complete originals directory (default: raw/pages)")
    parser.add_argument("--include-output", action="store_true", help="Keep code/output in the extracted text after selection")
    args = parser.parse_args()
    if args.freeze:
        freeze()
        return
    folder = "full-text" if args.include_output else "screening-text"
    try:
        rows = read(ROOT / "data/frames/listed_pages.csv")
        texts = [(row["unit_id"], extract_text(row, not args.include_output, args.extract)) for row in rows]
    except FileNotFoundError as error:
        parser.error(f"Missing {error.filename}. Pass the complete original pages directory to --extract.")
    except ValueError as error:
        parser.error(str(error))
    for unit_id, text in texts:
        emit(ROOT / "raw" / folder / (unit_id + ".txt"), text)


if __name__ == "__main__":
    main()
