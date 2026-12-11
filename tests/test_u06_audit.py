import csv
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.audit_u06 import component_history, symbol
from scripts.normalize_u02_sec import contexts, filings_as_of
from scripts.verify_u06_cases import nominal_cash_return


class HistoricalAuditTests(unittest.TestCase):
    def test_effective_day_keeps_events_distinct_from_prior_snapshot(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.csv"
            with path.open("w", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerows([("date", "tickers"), ("2023-01-03", "OLD,A,B-V"),
                                  ("2023-01-04", "NEW,A,B.V")])
            history, events = component_history(path)
        self.assertEqual(history["2023-01-03"], {"OLD", "A", "B.V"})
        self.assertEqual(events, [("2023-01-04", "NEW", "add"), ("2023-01-04", "OLD", "remove")])

    def test_normalize_delimiter_without_merging_share_classes(self):
        self.assertEqual(symbol(" foo-a "), "FOO.A")
        self.assertNotEqual(symbol("FOO-A"), symbol("FOO-B"))

    def test_comparison_duplicate_after_symbol_normalization_is_invalid(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.csv"
            path.write_text('date,tickers\n2023-01-03,"ABC-B,ABC.B"\n')
            with self.assertRaisesRegex(ValueError, "Invalid comparison membership"):
                component_history(path)

    def test_post_close_original_and_amendment_do_not_change_prior_fact(self):
        cutoff = datetime.fromisoformat("2023-03-31T20:00:00+00:00")
        recent = dict(accessionNumber=["old"], form=["10-Q"], reportDate=["2022-12-31"],
                      acceptanceDateTime=["2023-02-13T13:00:00Z"], filingDate=["2023-02-13"])
        observation = dict(accn="old", form="10-Q", start="2022-10-01", end="2022-12-31",
                           filed="2023-02-13", val=42)
        original = contexts([observation], filings_as_of({"filings": {"recent": recent}}, cutoff))[0]
        for accession, form in [("new", "10-Q"), ("fix", "10-Q/A")]:
            additions = dict(accessionNumber=accession, form=form, reportDate="2022-12-31",
                             acceptanceDateTime="2023-03-31T20:00:01Z", filingDate="2023-03-31")
            for field, value in additions.items():
                recent[field].append(value)
        revised = [observation, dict(observation, accn="fix", form="10-Q/A", filed="2023-03-31", val=99)]
        self.assertEqual(contexts(revised, filings_as_of({"filings": {"recent": recent}}, cutoff))[0], original)

    def test_cash_merger_nominal_arithmetic_leaves_missing_cash_unpriced(self):
        self.assertEqual(nominal_cash_return("50", "55"), Decimal("0.1"))
        with self.assertRaises(ValueError):
            nominal_cash_return("50", "NaN")
        with self.assertRaises(ValueError):
            nominal_cash_return("50", "0")


if __name__ == "__main__":
    unittest.main()
