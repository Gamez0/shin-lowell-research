"""Replay the frozen AAPL PIT PER evidence without writing U05 artifacts."""
import argparse
import csv
from datetime import datetime
from decimal import Decimal
from math import isclose
from pathlib import Path
from statistics import median

from scripts.audit_u06 import ROOT, digest, read_json, write_json
from scripts.pilot_facts import source_receipts
from scripts.run_u05 import calendar
from scripts.u05_recovery import ExpandedFacts


def replay(work):
    base = ROOT / "data/u02"
    prior = ROOT / "data/u05"
    locked_path = prior / "aapl_pit_daily.json"
    manifest = read_json(prior / "manifest.json")
    if digest(locked_path) != manifest["sha256"]["aapl_pit_daily.json"]:
        raise ValueError("Frozen AAPL PIT receipt digest mismatch")
    frozen = read_json(locked_path)
    days, closes = calendar()
    issuer = next(r for r in read_json(base / "sample.json") if r["ticker"] == "AAPL")
    facts = ExpandedFacts(base, issuer, source_receipts(base)[0])
    exhibits = facts.add_apple_q4(prior / "evidence")
    eps_history = facts.eps_history(closes[0], "AAPL:raw_no_split")["value"]
    price_path = base / "followup/sql/history.csv"
    with price_path.open(newline="") as handle:
        prices = {r["date"]: Decimal(r["close"]) for r in csv.DictReader(handle) if r["act_symbol"] == "AAPL"}
    values = []
    for day, close, prior_row in zip(days, closes, frozen, strict=True):
        snapshot = max((s for s in eps_history if s["available_at"] <= close), key=lambda s: s["available_at"])
        eps = Decimal(str(snapshot["eps"]))
        if day != prior_row["session"] or close != datetime.fromisoformat(prior_row["market_close"]):
            raise ValueError(f"AAPL session mismatch at {day}")
        if snapshot["available_at"] != datetime.fromisoformat(prior_row["eps_available"]):
            raise ValueError(f"AAPL EPS time mismatch at {day}")
        if str(snapshot["period_end"]) != prior_row["eps_end"] or not 0 <= (close.date() - snapshot["period_end"]).days <= 180:
            raise ValueError(f"AAPL EPS period mismatch at {day}")
        if snapshot["source_accessions"] != prior_row["accessions"] or eps != Decimal(str(prior_row["eps"])):
            raise ValueError(f"AAPL filing observation mismatch at {day}")
        pe = prices[day] / eps if eps > 0 else None
        if pe != (Decimal(prior_row["pe"]) if prior_row["pe"] is not None else None):
            raise ValueError(f"AAPL price/EPS change at {day}")
        values.append(pe)
    historical = median(x for x in values if x is not None)
    discount = 100 * (1 - values[-1] / historical)
    with (prior / "metric_values.csv").open(newline="") as handle:
        locked = next(r["value"] for r in csv.DictReader(handle) if r["ticker"] == "AAPL"
                      and r["metric"] == "pe_historical_discount_pct")
    if not isclose(float(discount), float(locked), rel_tol=1e-10):
        raise ValueError("AAPL frozen U05 metric mismatch")
    write_json(work / "aapl_pit_regression.json", dict(
        basis="AAPL:raw_no_split", frozen_panel_sha256=digest(locked_path), prices_sha256=digest(price_path),
        sessions=len(values), matched=True, prior_exhibits=exhibits, median=str(historical),
        u05_discount_pct=str(discount)))
    print(f"Replayed {len(values)} frozen AAPL PIT PER sessions")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=ROOT / "data/u06")
    replay(parser.parse_args().work)


if __name__ == "__main__":
    main()
