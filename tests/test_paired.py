import sys
import unittest
from pathlib import Path

here = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(here / "scripts"))
from paired_summary import summarize


class Pairs(unittest.TestCase):
    def setUp(self):
        self.r = [
            dict(unit_id="a", portal="NEON", replay_planned=1),
            dict(unit_id="b", portal="USGS", replay_planned=1),
        ]
        self.c = [dict(unit_id="a", claim_id="q", cohort="main")]
        self.b = dict(
            claim_id="q",
            portal="NEON",
            condition="A",
            planned="1",
            attempt_status="blocked",
            computed_value="",
            reason="Historical input unavailable",
            blocking_phase="storage",
        )

    def test_scheduled_denominator(self):
        x = summarize(self.r, self.c, [self.b])
        self.assertEqual(x["USGS"]["unfinished"], 1)
        self.assertEqual(x["NEON"]["unfinished"], 1)
        good = dict(
            self.b,
            condition="B",
            attempt_status="reconstructed",
            computed_value="0.25",
            unit="fraction",
            denominator="12 records",
            input_sha256="1" * 64,
            code_or_receipt="example",
            release_or_snapshot="version-1",
        )
        self.assertEqual(summarize(self.r, self.c, [self.b, good])["NEON"]["B_only"], 1)
        self.assertEqual(
            summarize(self.r, self.c, [self.b, dict(self.b, condition="B")])["NEON"]["neither"], 1
        )

    def test_reject_unselected_or_duplicate(self):
        with self.assertRaises(ValueError):
            summarize(self.r, self.c, [dict(self.b, claim_id="known-example")])
        with self.assertRaises(ValueError):
            summarize(self.r, self.c, [self.b, self.b])
