#!/usr/bin/env python3
"""Save an official Web page and its provenance. The public URL is always recorded."""

import argparse
import datetime as dt
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit, parse_qsl
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]


def capture(unit_id, url, local_copy=None, captured_at=None, *, write_receipt=True):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", unit_id):
        raise ValueError("Use a simple unit ID")
    u = urlsplit(url)
    if (
        u.scheme != "https"
        or u.username
        or u.password
        or any(
            any(k in key.lower() for k in ("key", "token", "secret", "signature", "credential"))
            for key, _ in parse_qsl(u.query)
        )
    ):
        raise ValueError("Supply the public source URL, with no credentials")
    captured = captured_at or dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    if local_copy:
        data = local_copy.read_bytes()
        resolved = url
        method = "local copy"
    else:
        req = Request(
            url, headers={"User-Agent": "Academic tutorial verification / public page retrieval"}
        )
        with urlopen(req, timeout=35) as f:
            data = f.read(8_000_001)
            resolved = f.geturl()
            method = "HTTP GET"
        if len(data) > 8_000_000:
            raise ValueError("Page exceeds the HTML capture limit")
    h = hashlib.sha256(data).hexdigest()
    dest = ROOT / "raw" / "pages" / unit_id / (h + ".html")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    entry = {
        "url": url,
        "resolved_url": resolved,
        "unit_id": unit_id,
        "sha256": h,
        "captured_at": captured,
        "method": method,
        "bytes": len(data),
    }
    if write_receipt:
        out = ROOT / "data" / "snapshots" / unit_id / (h + ".json")
        out.parent.mkdir(parents=True, exist_ok=True)
        if not out.exists():
            out.write_text(json.dumps(entry, indent=2) + "\n", encoding="utf8")
    return entry


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("unit_id")
    p.add_argument("url")
    p.add_argument("--input", type=Path, help="local, already-saved public HTML")
    p.add_argument(
        "--captured-at", help="ISO-8601 time of an earlier manual capture, including time zone"
    )
    a = p.parse_args()
    captured = None
    if a.captured_at:
        d = dt.datetime.fromisoformat(a.captured_at.replace("Z", "+00:00"))
        if d.tzinfo is None:
            p.error("Include the capture time zone")
        captured = d.isoformat(timespec="seconds")
    try:
        print(json.dumps(capture(a.unit_id, a.url, a.input, captured)))
    except ValueError as e:
        p.error(str(e))


if __name__ == "__main__":
    main()
