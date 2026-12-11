"""Join separate candidate research notes to as-of filings and verified U05 observations."""
import argparse
import csv
from decimal import Decimal
from pathlib import Path

from scripts.audit_u06 import ROOT, digest, read_json, write_json
from scripts.reconcile_u06_filings import EBIT, REVENUE, check_filing, comparison

FIELDS = {"growth", "moat", "supply_chain", "capital_allocation", "shareholder_returns", "valuation",
          "falsifier", "evidence_terms"}


def research(work):
    source = work / "sources"
    notes = read_json(work / "candidate_notes.json")
    u05 = ROOT / "data/u05"
    rankings = u05 / "rankings.csv"
    prices_file = u05 / "market-stream/history.csv"
    market_receipts = read_json(u05 / "market-stream/receipt.json")
    if digest(prices_file) != market_receipts["history.csv"]["sha256"]:
        raise ValueError("U05 price digest mismatch")
    manifest = read_json(u05 / "manifest.json")
    with rankings.open(newline="") as handle:
        selected = [r for r in csv.DictReader(handle) if r["team"] == "pioneer"][:10]
    ordered = [r["ticker"] for r in selected]
    if len(set(ordered)) != 10 or set(notes) != set(ordered):
        raise ValueError("Candidate research does not cover the selected symbols exactly")
    with prices_file.open(newline="") as handle:
        prices = {r["act_symbol"]: r["close"] for r in csv.DictReader(handle)
                  if r["date"] == "2026-12-09" and r["act_symbol"] in notes}
    with (u05 / "metric_values.csv").open(newline="") as handle:
        fcf = {r["ticker"]: r for r in csv.DictReader(handle) if r["team"] == "opportunity"
               and r["metric"] == "fcf_yield_pct" and r["ticker"] in notes}
    receipts = {r["ticker"]: r for r in read_json(source / "sec-candidate-receipts.json")}
    output = []
    for rank in selected:
        ticker = rank["ticker"]
        note = notes[ticker]
        record = receipts[ticker]
        if set(note) != FIELDS or rank["cik"] != record["cik"]:
            raise ValueError(f"Candidate research contract failed for {ticker}")
        tree = check_filing(source / record["file"], record)
        text = " ".join(tree.getroot().text_content().lower().split())
        evidence = {term: term in text for term in note["evidence_terms"]}
        revenue = comparison(tree, REVENUE, "USD", record["reportDate"])
        ebit = comparison(tree, EBIT, "USD", record["reportDate"])
        margin = None
        if revenue and ebit and (revenue["start"], revenue["end"]) == (ebit["start"], ebit["end"]):
            margin = float(100 * Decimal(ebit["current"]) / Decimal(revenue["current"]))
        output.append(dict(ticker=ticker, rank=int(rank["rank"]), pioneer_score=float(rank["score"]),
                           coverage=float(rank["coverage"]), filing=record, observations=dict(
                               revenue=revenue, operating_income=ebit, operating_margin_pct=margin,
                               locked_close_usd=prices[ticker], fcf_yield_pct=fcf[ticker]["value"] or None,
                               fcf_yield_status=fcf[ticker]["status"], fcf_yield_reason=fcf[ticker]["reason"]),
                           hypotheses=note, evidence_terms_located=evidence))
    write_json(work / "candidate_research.json", dict(
        purpose="Separate current candidate investigation; never an input to historical evaluations",
        u05_run_id=manifest.get("run_id"), u05_manifest_sha256=digest(u05 / "manifest.json"),
        rank_sha256=digest(rankings), price_sha256=digest(prices_file),
        market_revision=market_receipts["history.csv"]["revision"],
        notes_sha256=digest(work / "candidate_notes.json"), issuers=output))
    print(f"Stored {len(output)} candidate studies")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=ROOT / "data/u06")
    research(parser.parse_args().work)


if __name__ == "__main__":
    main()
