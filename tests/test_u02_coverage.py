from datetime import date
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from scripts.check_u02_coverage import periods, price_coverage
from scripts.collect_u02_sec import select_sample


class PilotCoverageTests(unittest.TestCase):
    def test_only_pre_cutoff_facts_are_selected(self):
        base = dict(start="2024-01-01", end="2024-12-31", form="10-K")
        facts = {"Test": {"units": {"USD": [
            dict(base, filed="2025-02-01", val=10),
            dict(base, filed="2026-12-09", val=12),
            dict(base, filed="2027-01-01", val=14),
        ]}}}
        tag, values = periods(facts, ("Test",), "USD", "2026-12-09", annual=True)
        self.assertEqual(tag, "Test")
        self.assertEqual(values["2024-12-31"]["val"], 10)

    def test_same_day_conflicting_values_are_excluded(self):
        base = dict(start="2024-01-01", end="2024-12-31", form="10-K", filed="2025-02-01")
        facts = {"Test": {"units": {"USD": [dict(base, val=10), dict(base, val=12)]}}}
        self.assertEqual(periods(facts, ("Test",), "USD", "2026-12-09", annual=True), (None, {}))

    def test_price_coverage_keeps_missing_issuers_in_denominator(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            body = json.dumps({"rows": [{"date": "2026-12-09", "act_symbol": "AAA",
                                        "open": "2", "high": "3", "low": "1",
                                        "close": "2.5", "volume": "100"}]}).encode()
            (root / "AAA.json").write_bytes(body)
            (root / "manifest.json").write_text(json.dumps({
                "AAA": {"status": "ok", "file": "AAA.json", "sha256": hashlib.sha256(body).hexdigest()},
                "BBB": {"status": "download_error"},
            }))
            stats, rows = price_coverage(root, [{"ticker": "AAA"}, {"ticker": "BBB"}], date(2026, 12, 9))
            self.assertEqual(stats["snapshot_close"], 1)
            self.assertEqual(stats["at_least_252_sessions"], 0)
            self.assertEqual(rows["BBB"]["status"], "download_error")

    def test_sample_rejects_repeated_issuer(self):
        spec = ["| GICS 섹터"]
        universe = {}
        for i in range(11):
            for prefix in ("AA", "BB"):
                ticker = prefix + chr(65 + i)
                universe[ticker] = {"ticker": ticker, "issuer_id": f"{len(universe):010d}", "sector": f"Sector {i}"}
            spec.append(f"| Sector {i} | AA{chr(65 + i)}, BB{chr(65 + i)} |")
        spec.append("| 추가 검증 유형")
        for i in range(8):
            ticker = "CC" + chr(65 + i)
            universe[ticker] = {"ticker": ticker, "issuer_id": f"{len(universe):010d}", "sector": "Special"}
            spec.append(f"| Special {i} | {ticker} |")
        self.assertEqual(len(select_sample("\n".join(spec), universe)), 30)
        universe["CCA"]["issuer_id"] = universe["AAA"]["issuer_id"]
        with self.assertRaisesRegex(ValueError, "distinct issuer"):
            select_sample("\n".join(spec), universe)


if __name__ == "__main__":
    unittest.main()
