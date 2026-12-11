#!/usr/bin/env python3
"""Save a public input locally and write a credential-free retrieval receipt."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.parse import parse_qsl, urlsplit
from urllib.request import Request, urlopen

from audit import ROOT, emit


def retrieve(url, output, receipt):
    parsed = urlsplit(url)
    sensitive_fields = ("key", "token", "secret", "signature", "credential", "auth")
    if parsed.scheme != "https" or parsed.username or parsed.password or any(
        marker in field.lower() for field, _ in parse_qsl(parsed.query) for marker in sensitive_fields
    ):
        raise ValueError("Supply a public HTTPS URL without credentials")
    note = {"url": url, "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    try:
        request = Request(url, headers={"User-Agent": "Academic tutorial verification / public data retrieval"})
        with urlopen(request, timeout=45) as response:
            note["http_status"] = response.status
            note["headers"] = {
                name: response.headers[name]
                for name in ("Content-Type", "Last-Modified", "ETag") if name in response.headers
            }
            data = response.read(80_000_001)
        if len(data) > 80_000_000:
            raise ValueError("Public download exceeded the per-response budget")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(data)
        note.update(sha256=sha256(data).hexdigest(), bytes=len(data), local_file=str(output.relative_to(ROOT)))
    except HTTPError as error:
        note.update(http_status=error.code, error=str(error.reason))
    except (OSError, ValueError) as error:
        note["error"] = str(error)
    finally:
        note["finished_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        emit(receipt, json.dumps(note, indent=2) + "\n")
    return note


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("condition", choices=("A", "B"))
    parser.add_argument("label", help="Stable receipt name, including any retry number")
    parser.add_argument("filename", type=Path, help="File name relative to the ignored raw/<condition> directory")
    parser.add_argument("url")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", args.label) or args.filename.is_absolute() or ".." in args.filename.parts:
        parser.error("Choose a simple receipt name and a relative raw-file path")
    note = retrieve(args.url, ROOT / "raw" / args.condition / args.filename,
                    ROOT / "data/reconstructions" / args.condition / (args.label + ".json"))
    print(json.dumps(note))
    if "error" in note:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
