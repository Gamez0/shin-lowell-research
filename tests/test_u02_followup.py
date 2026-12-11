from datetime import date, datetime, timezone
from decimal import Decimal
import unittest

from scripts.check_u02_history import continuity
from scripts.normalize_u02_sec import contexts, filings_as_of, quarters
from scripts.screen_v01 import cagr_percent, drawdown_252_percent, interpolate, load_config, score_team


class SecNormalizationTests(unittest.TestCase):
    def test_only_on_or_before_close_accepted(self):
        recent = {
            "accessionNumber": ["a", "b", "c"], "form": ["10-Q"] * 3,
            "reportDate": ["2026-09-30"] * 3,
            "acceptanceDateTime": ["2026-12-09T21:00:00Z", "2026-12-09T21:00:01Z", ""],
            "filingDate": ["2026-12-09"] * 3,
        }
        self.assertEqual(set(filings_as_of({"filings": {"recent": recent}},
                                          datetime(2026, 12, 9, 21, tzinfo=timezone.utc))), {"a"})

    def test_context_disambiguates_by_accession_timestamp(self):
        row = dict(start="2026-01-01", end="2026-03-31", filed="2026-05-01", form="10-Q")
        accepted = {
            acc: (datetime(2026, 5, 1, hour, tzinfo=timezone.utc), date(2026, 3, 31), "10-Q", "2026-05-01")
            for acc, hour in (("a", 12), ("b", 13))
        }
        chosen, counts = contexts([dict(row, accn="a", val=1), dict(row, accn="b", val=2),
                                   dict(row, accn="b", val=2), dict(row, accn="after", val=3)], accepted)
        self.assertEqual(next(iter(chosen.values()))["value"], Decimal(2))
        self.assertEqual(counts["accession_unavailable_at_cutoff"], 1)
        self.assertEqual(counts["duplicate_observations"], 1)

    def test_ytd_difference_and_report_conflict(self):
        annual, q1, q2 = (date(2025, 12, 31), date(2026, 3, 31), date(2026, 6, 30))
        opening = date(2026, 1, 1)
        selected = {(opening, q1): {"value": Decimal(12), "accepted_at": "2026-05-01T00:00:00+00:00"},
                    (opening, q2): {"value": Decimal(22), "accepted_at": "2026-08-01T00:00:00+00:00"}}
        self.assertEqual(quarters([annual, q1, q2], {annual}, selected)[1]["value"], 10)
        selected[date(2026, 4, 1), q2] = {"value": Decimal(11)}
        self.assertEqual(quarters([annual, q1, q2], {annual}, selected)[1]["status"], "direct_ytd_conflict")

    def test_later_restatement_cannot_be_subtracted_from_earlier_ytd(self):
        annual, q1, q2 = (date(2025, 12, 31), date(2026, 3, 31), date(2026, 6, 30))
        opening = date(2026, 1, 1)
        selected = {(opening, q1): {"value": Decimal(12), "accepted_at": "2026-09-01T00:00:00+00:00"},
                    (opening, q2): {"value": Decimal(22), "accepted_at": "2026-08-01T00:00:00+00:00"}}
        self.assertEqual(quarters([annual, q1, q2], {annual}, selected)[1]["status"], "incompatible_restatement")

class PriceContinuityTests(unittest.TestCase):
    def test_extra_bars_do_not_replace_missing_sessions(self):
        result = continuity({"2026-12-08", "2026-12-09"}, {"2026-12-07", "2026-12-09"})
        self.assertEqual(result["missing"], ["2026-12-08"])
        self.assertFalse(result["complete"])



class ScreeningTests(unittest.TestCase):
    def test_scores_follow_unchanged_anchors_in_both_directions(self):
        config, _ = load_config()
        rules = config["teams"]["pioneer"]
        self.assertEqual(interpolate(12.5, rules["revenue_cagr_3y"], config), 62.5)
        self.assertEqual(interpolate(1.75, rules["peg"], config), 62.5)
        self.assertEqual(interpolate(2.01, rules["peg"], config), 0)

    def test_missing_and_applicability_have_distinct_weights(self):
        config, digest = load_config()
        result = score_team(config, digest, "pioneer", {
            "revenue_cagr_3y": {"status": "ok", "value": 9, "input_refs": ["synthetic:1"]},
            "peg": {"status": "not_applicable", "reason": "synthetic exception"},
        })
        self.assertEqual((result["status"], result["eligible_weight"], result["available_weight"]), ("partial", 90, 25))
        self.assertEqual(result["metrics"]["revenue_cagr_3y"]["points"], 0)
        self.assertIsNone(result["metrics"]["peg"]["points"])
        self.assertEqual(result["config_sha256"], digest)

    def test_metrics_refuse_incomplete_windows(self):
        self.assertIsNone(cagr_percent([10, None, 12]))
        self.assertIsNone(drawdown_252_percent([10] * 251))
        self.assertAlmostEqual(drawdown_252_percent([10] * 251 + [9]), 10)


if __name__ == "__main__":
    unittest.main()
