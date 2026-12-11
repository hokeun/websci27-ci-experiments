import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import catalog
import snapshot


class CatalogCaptures(unittest.TestCase):
    def test_freeze_reuses_the_recorded_listing(self):
        rows = catalog.read(catalog.ROOT / "data/frames/listed_pages.csv")
        known = {(r["unit_id"], r["url"]): r for r in rows}
        with patch.object(catalog, "capture_missing") as fetch:
            for row in rows:
                listing = {k: row[k] for k in ("portal", "unit_id", "url", "title", "index")}
                self.assertEqual(catalog.freeze_page(listing, known), row)
            fetch.assert_not_called()

    def test_new_listing_records_and_checks_the_captured_bytes(self):
        listing = dict(
            portal="NEON",
            unit_id="example",
            url="https://example.org/page",
            title="Example",
            index="https://example.org/",
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.html"
            source.write_bytes(b"<main><p>Three samples.</p></main>")
            with patch.object(snapshot, "ROOT", root):
                entry = snapshot.capture(
                    listing["unit_id"], listing["url"], source, write_receipt=False
                )
            with patch.object(catalog, "capture_missing", return_value=entry) as fetch:
                row = catalog.freeze_page(listing, {})
                fetch.assert_called_once_with("example", listing["url"], write_receipt=False)
            self.assertFalse((root / "data/snapshots").exists())
            pages = root / "raw/pages"
            self.assertEqual(catalog.extract_text(row, True, pages), "p\tThree samples.\n")
            (pages / "example" / (row["sha256"] + ".html")).write_bytes(
                source.read_bytes().replace(b"Three", b"Seven")
            )
            with self.assertRaisesRegex(ValueError, "differs from its record"):
                catalog.extract_text(row, True, pages)
