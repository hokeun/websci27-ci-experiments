import json
import sys
import tempfile
import unittest
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "scripts"))
from replay_table import run


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.path = root / "tests/fixtures/sample.csv"
        self.rec = json.loads((self.path.parent / "record.json").read_text())

    def test_answer_free_fraction(self):
        r = run(self.rec, self.path)
        self.assertEqual((r["computed_value"], r["denominator_rows"]), ("50.0", 2))

    def test_no_reference_answers(self):
        self.rec["analysis"]["expected_value"] = "22"
        with self.assertRaises(ValueError):
            run(self.rec, self.path)

    def test_changed_input(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "changed.csv"
            p.write_bytes(self.path.read_bytes() + b"A,3,20,0\n")
            with self.assertRaisesRegex(ValueError, "fingerprint"):
                run(self.rec, p)

    def test_other_summaries(self):
        m = self.rec["analysis"]
        m.update(operation="mean", denominator="selected_nonmissing_rows", output_unit="degC")
        self.assertEqual(
            (
                run(self.rec, self.path)["computed_value"],
                run(self.rec, self.path)["denominator_rows"],
            ),
            ("12", 1),
        )
        m.update(operation="count", denominator="all_selected_rows", output_unit="count")
        self.assertEqual(run(self.rec, self.path)["computed_value"], "2")
        m.update(operation="value_fraction", column="flag", test_value="1", output_unit="fraction")
        self.assertEqual(run(self.rec, self.path)["computed_value"], "0.5")
