import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import audit as a
from decimal import Decimal as D


class Checks(unittest.TestCase):
    def test_published_examples(self):
        r = [
            a.judge(x, None)
            for x in a.read(ROOT / "data/claims/claims.csv")
            if x["cohort"] == "discovery"
        ]
        self.assertEqual(
            [(x["page_result"], D(x["page_gap"])) for x in r[:2]],
            [("agrees", D(".40297")), ("differs", D("7.25"))],
        )
        self.assertTrue(all(x["replay_status"] == "not_attempted" for x in r))

    def test_rounding_units(self):
        self.assertEqual(a.norm(".007", "fraction", "%"), D(".7"))
        self.assertEqual(a.norm("23", "%", "fraction"), D(".23"))
        self.assertEqual(a.compare(D("12"), D("12.5"), 0), "rounding_boundary")
        self.assertEqual(a.compare(D("12"), D("12.49"), 0), "agrees")
        self.assertEqual(a.compare(D("4"), None, "exact", True), "uncheckable")
        self.assertEqual(a.compare(D("4"), D("3.9"), "exact", True), "differs")
        with self.assertRaises(ValueError):
            a.norm("1", "m", "ft")
        with self.assertRaises(ValueError):
            a.dec("NaN")

    def test_ranking_determinism(self):
        rs = [
            dict(
                portal=p,
                unit_id=p + str(i),
                canonical_url="https://example.org/" + p + str(i),
                eligibility="include",
                reason="",
            )
            for p in a.PORTALS
            for i in range(5)
        ]
        blocked = {rs[0]["canonical_url"]}
        z = a.rank(rs, blocked, 3)
        self.assertEqual(a.rank(rs[::-1], blocked, 3), z)
        self.assertNotIn(rs[0]["unit_id"], {r["unit_id"] for r in z})
        self.assertEqual(sum(r["main"] for r in z), 6)
        self.assertEqual(sum(r["replay_planned"] for r in z), 4)
        with self.assertRaises(ValueError):
            a.rank(rs + [dict(rs[0])], set(), 3)

    def test_missing_and_replay(self):
        r = a.read(ROOT / "data/claims/claims.csv")[1]
        s = {**r, "display_value": ""}
        self.assertEqual(a.judge(s, None)["page_result"], "uncheckable")
        replay = dict(
            status="reexecuted",
            value=".147501",
            unit="fraction",
            input_sha256="b" * 64,
            script="test.py",
            environment="Python 3",
            note="synthetic test",
        )
        self.assertEqual(a.judge(r, replay)["replay_vs_display"], "agrees")
        self.assertEqual(a.judge(r, replay)["replay_vs_prose"], "differs")
        with self.assertRaises(ValueError):
            a.judge(r, {**replay, "input_sha256": "oops"})
        with self.assertRaises(ValueError):
            a.judge(r, dict(status="blocked", note="", value=""))

    def test_holdout_and_tex(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            # Real studies can fill the ledgers without changing this test.
            for rel in (
                "frames/frames.csv",
                "frames/candidates.csv",
                "discovery_units.csv",
                "claims/claims.csv",
                "claims/replays.csv",
            ):
                src = ROOT / "data" / rel
                dst = d / "data" / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                if rel in ("frames/candidates.csv", "claims/replays.csv"):
                    dst.write_text(src.read_text().splitlines()[0] + "\n")
                elif rel == "claims/claims.csv":
                    old = a.read(src)
                    dst.write_text(
                        a.csvtext(
                            [
                                r
                                for r in old
                                if r["claim_id"] in ("explore-flag", "explore-missing")
                            ],
                            old[0].keys(),
                        )
                    )
                else:
                    shutil.copyfile(src, dst)
            self.assertEqual(a.write_reports(d)["selected_main"], 0)
            f = d / "data/frames/candidates.csv"
            with f.open("a") as o:
                o.write("USGS,test,https://example.org/test,include,synthetic test\n")
            self.assertEqual(a.write_reports(d)["main_pending"], 1)
            f = d / "data/claims/claims.csv"
            rows = a.read(f)
            r = dict(rows[0])
            r.update(
                claim_id="main-1",
                cohort="main",
                portal="USGS",
                source_url="https://example.org/test",
                unit_id="test",
                page_sha256="a" * 64,
                snapshot_date=next(row["snapshot_date"] for row in rows if row["snapshot_date"]),
            )
            f.write_text(a.csvtext(rows + [r], r.keys()))
            self.assertEqual(a.write_reports(d)["main_page_outcomes"]["agrees"], 1)
            self.assertIn(r"Outcome & NEON & USGS", (d / "exports/main_table.tex").read_text())
            self.assertIn(r"\midrule", (d / "exports/main_table.tex").read_text())
            f.write_text(a.csvtext(rows + [{**r, "unit_id": "neon-saat"}], r.keys()))
            with self.assertRaises(ValueError):
                a.write_reports(d)

    def test_exact_blank_note(self):
        r = a.read(ROOT / "data/claims/claims.csv")[0]
        r["evidence_note"] = ""
        with self.assertRaises(ValueError):
            a.judge(r, None)


if __name__ == "__main__":
    unittest.main()
