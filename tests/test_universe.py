import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook

from scripts.prepare_universe import extract_index, extract_spy
from scripts.validate_universe import normalize


SEC = {
    "fields": ["cik", "name", "ticker", "exchange"],
    "data": [[42, "Example", "XYZ.A", "NYSE"], [42, "Example", "XYZ.B", "NYSE"]],
}
INDEX = [
    {"ticker": f"XYZ.{label}", "company_name": f"Example (Class {label})",
     "sector": "Example sector", "cik": "42"}
    for label in ("A", "B")
]
SPY = [{"ticker": "xyz-a"}, {"ticker": "XYZ.B"}]


class UniverseTests(unittest.TestCase):
    def test_security_classes_stay_distinct(self):
        rows, report = normalize(INDEX, SEC, SPY)
        self.assertEqual([r["security_id"] for r in rows], ["NYSE:XYZ-A", "NYSE:XYZ-B"])
        self.assertEqual([r["share_class"] for r in rows], ["A", "B"])
        self.assertEqual(report["multi_security_issuers"], {"0000000042": ["XYZ-A", "XYZ-B"]})
        self.assertEqual(report["mapped_issuers"], 1)

    def test_conflicted_and_ambiguous_rows_are_retained(self):
        sec = dict(SEC, data=SEC["data"] + [[66, "Other", "XYZ-B", "NYSE"]])
        rows, report = normalize([dict(INDEX[0], cik="65"), INDEX[1], INDEX[1]], sec,
                                 SPY + [SPY[0], {"ticker": "OTHER"}])
        self.assertEqual([r["mapping_status"] for r in rows], ["cik_conflict", "ambiguous", "ambiguous"])
        self.assertTrue(all(not row["issuer_id"] for row in rows))
        self.assertEqual(report["index_duplicates"], ["XYZ-B"])
        self.assertEqual(report["spy_duplicates"], ["XYZ-A"])
        self.assertEqual(report["spy_only"], ["OTHER"])

    def test_spy_excludes_only_explicitly_reviewed_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "spy.xlsx"
            book = Workbook()
            sheet = book.active
            sheet.title = "holdings"
            for row in [("Fund Name:", "Example"), ("Ticker Symbol:", "SPY"),
                        ("Holdings:", "As of 09-Dec-2026"), (),
                        ("Name", "Ticker", "Identifier", "SEDOL"),
                        ("Equity", "XYZ", "EQUITY"), ("Other", "-", "OTHER")]:
                sheet.append(row)
            book.save(path)
            rows, report = extract_spy(path, {})
            self.assertEqual(rows, [{"ticker": "XYZ"}, {"ticker": ""}])
            rows, report = extract_spy(path, {"OTHER": "Example reviewed exclusion"})
            self.assertEqual(rows, [{"ticker": "XYZ"}])
            self.assertEqual(report["excluded"][0]["row"], 7)
            self.assertEqual(report["as_of"], "2026-12-09")
            with self.assertRaises(ValueError):
                extract_spy(path, {"MISSING": "Stale exclusion"})

    def test_extract_index_without_inline_footnotes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "index.html"
            path.write_text(
                '<table id="constituents"><tbody><tr><th>Symbol</th><th>Security</th>'
                '<th>GICS Sector</th><th>CIK</th><th>Date added</th></tr>'
                '<tr><td>XYZ.A</td><td>Example<sup>[1]</sup></td><td>Sector</td>'
                '<td>42</td><td>2026-01-01</td></tr></tbody></table>',
                encoding="utf-8",
            )
            rows, _ = extract_index(path)
            self.assertEqual(rows, [{"ticker": "XYZ.A", "company_name": "Example",
                                     "sector": "Sector", "cik": "42", "date_added": "2026-01-01"}])

    def test_cli_exit_status_and_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, rows in [("index", INDEX), ("spy", SPY)]:
                with (root / f"{name}.csv").open("w", newline="") as handle:
                    writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
                    writer.writeheader()
                    writer.writerows(rows)
            (root / "sec.json").write_text(json.dumps(SEC), encoding="utf-8")
            for expected, code, status in [("1", 0, "PASS"), ("2", 2, "PARTIAL")]:
                with self.subTest(expected=expected):
                    out = root / expected
                    result = subprocess.run(
                        [sys.executable, "scripts/validate_universe.py",
                         "--index", str(root / "index.csv"), "--spy", str(root / "spy.csv"),
                         "--sec", str(root / "sec.json"), "--out", str(out),
                         "--as-of", "2026-12-09", "--spy-as-of", "2026-12-09",
                         "--expected-securities", "2", "--expected-issuers", expected],
                        capture_output=True, text=True,
                    )
                    self.assertEqual(result.returncode, code, result.stderr)
                    manifest = json.loads((out / "manifest.json").read_text())
                    self.assertEqual(manifest["mechanical_status"], status)
                    self.assertEqual(manifest["research_status"], "PARTIAL")
                    self.assertTrue((out / "universe.csv").exists())


if __name__ == "__main__":
    unittest.main()
