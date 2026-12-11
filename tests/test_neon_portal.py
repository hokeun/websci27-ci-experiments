import sys
import unittest
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "experiments/v3-portal-replay/neon-portal")
)
from verify_barr_2017 import MONTH, SPECIES, detection


class BirdHistory(unittest.TestCase):
    survey = {
        "siteID": "BARR",
        "plotID": "BARR_001",
        "pointID": "1",
        "eventID": "BRD.BARR.2017.1",
        "boutNumber": "1",
        "startDate": "2017-07-01",
        "samplingImpractical": "OK",
    }
    target = {**survey, "taxonRank": "species", "scientificName": SPECIES}

    def test_unsurveyed_or_incomplete_is_missing(self):
        self.assertIsNone(
            detection(
                [{**self.survey, "samplingImpractical": "impractical"}], [self.target], [MONTH]
            )["detection_history_cell"]
        )
        self.assertIsNone(
            detection([self.survey], [], ["2017-06", MONTH])["detection_history_cell"]
        )

    def test_detection_requires_species_rank_and_matching_survey(self):
        misses = [
            {**self.target, "taxonRank": "genus"},
            {**self.target, "boutNumber": "2"},
            {**self.target, "scientificName": "Other species"},
        ]
        self.assertEqual(detection([self.survey], misses, [MONTH])["detection_history_cell"], 0)
        self.assertEqual(
            detection([self.survey], misses + [self.target], [MONTH])["detection_history_cell"], 1
        )
