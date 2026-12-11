"""Measure as-of SEC input coverage for the fixed U02 pilot without scoring."""
import argparse
from collections import Counter
from datetime import date
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path

FLOW = {
    "revenue": ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues",
                "SalesRevenueNet", "RevenueFromContractWithCustomerIncludingAssessedTax"),
    "operating_income": ("OperatingIncomeLoss",),
    "gross_profit": ("GrossProfit",),
    "cfo": ("NetCashProvidedByUsedInOperatingActivities",),
    "capex": ("PaymentsToAcquirePropertyPlantAndEquipment",),
    "da": ("DepreciationDepletionAndAmortization", "DepreciationDepletionAndAmortizationPropertyPlantAndEquipment"),
    "interest": ("InterestExpenseNonOperating", "InterestAndDebtExpense", "InterestExpense"),
    "diluted_shares": ("WeightedAverageNumberOfDilutedSharesOutstanding",),
}
BALANCE = {
    "cash": ("CashAndCashEquivalentsAtCarryingValue",),
    "equity": ("StockholdersEquity",),
    "debt_current": ("LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"),
    "debt_noncurrent": ("LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligationsNoncurrent"),
}


def periods(facts, tags, unit, cutoff, annual):
    for tag in tags:
        observations = facts.get(tag, {}).get("units", {}).get(unit, [])
        selected = {}
        for row in observations:
            # Exclude snapshot-day filings conservatively because EDGAR dates omit acceptance time.
            if row.get("filed", "9999") >= cutoff or row["end"] > cutoff:
                continue
            if row["form"] not in {"10-K", "10-K/A", "10-Q", "10-Q/A", "20-F", "20-F/A", "40-F", "40-F/A"}:
                continue
            if annual:
                if "start" not in row:
                    continue
                length = (date.fromisoformat(row["end"]) - date.fromisoformat(row["start"])).days
                if not 330 <= length <= 400:
                    continue
            elif "start" in row:
                continue
            end = row["end"]
            if end in selected and selected[end]["filed"] == row["filed"] and selected[end]["val"] != row["val"]:
                selected[end] = dict(row, ambiguous=True)
            elif end not in selected or row["filed"] > selected[end]["filed"]:
                selected[end] = row
        available = {day: row for day, row in selected.items() if not row.get("ambiguous")}
        if available:
            return tag, available
    return None, {}


def aligned(series, ends, positive=()):
    return bool(ends) and all(
        day in series[key] and (key not in positive or series[key][day]["val"] > 0)
        for key in series for day in ends
    )


def screen_inputs(facts, cutoff):
    definitions = FLOW | BALANCE
    tags, series = {}, {}
    for name, options in definitions.items():
        unit = "shares" if name == "diluted_shares" else "USD"
        tags[name], series[name] = periods(facts, options, unit, cutoff, annual=name in FLOW)
    ends = sorted(series["revenue"], reverse=True)

    def last(count):
        selected = ends[:count]
        if len(selected) == count and all(
            330 <= (date.fromisoformat(a) - date.fromisoformat(b)).days <= 400
            for a, b in zip(selected, selected[1:])
        ):
            return selected
        return []

    def has(keys, count, positive=()):
        return aligned({k: series[k] for k in keys}, last(count), positive)

    def margin_ready():
        return has(("gross_profit", "revenue"), 4, ("revenue",))

    def annual_fcf_inputs(count):
        return has(("cfo", "capex"), count)

    input_flags = {
        "annual_revenue_3y_cagr": has(("revenue",), 4, ("revenue",)),
        "annual_operating_income_3y_cagr": has(("operating_income",), 4, ("operating_income",)),
        "annual_gross_margin_change_3y": margin_ready(),
        "annual_fcf_10y_inputs": annual_fcf_inputs(10),
        "annual_fcf_per_diluted_share_5y_inputs": has(("cfo", "capex", "diluted_shares"), 6, ("diluted_shares",)),
        "annual_diluted_share_5y_inputs": has(("diluted_shares",), 6, ("diluted_shares",)),
        "annual_interest_coverage_inputs": has(("operating_income", "interest"), 1, ("interest",)),
        "annual_ebitda_inputs": has(("operating_income", "da"), 1),
        "annual_invested_capital_components": has(("equity", "cash", "debt_current", "debt_noncurrent"), 2),
        "annual_invested_capital_components_6y": has(("equity", "cash", "debt_current", "debt_noncurrent"), 6),
    }
    source_refs = {
        key: {"tag": tags[key], "observations": [series[key][end] for end in ends[:10] if end in series[key]]}
        for key in definitions
    }
    return input_flags, source_refs


def price_coverage(root, sample, cutoff):
    receipts = json.loads((root / "manifest.json").read_text())
    result = {}
    for issuer in sample:
        symbol = issuer["ticker"]
        receipt = receipts.get(symbol, {})
        if receipt.get("status") != "ok":
            result[symbol] = {"status": receipt.get("status", "unavailable"), "sessions": 0}
            continue
        body = (root / receipt["file"]).read_bytes()
        if hashlib.sha256(body).hexdigest() != receipt["sha256"]:
            raise ValueError(f"Price receipt hash mismatch: {symbol}")
        rows = json.loads(body)["rows"]
        dates = set()
        for row in rows:
            trading_day = date.fromisoformat(row["date"])
            try:
                opening, high, low, close = (Decimal(row[key]) for key in ("open", "high", "low", "close"))
                valid = low > 0 and low <= min(opening, close) <= max(opening, close) <= high
                valid = valid and int(row["volume"]) >= 0
            except (InvalidOperation, ValueError, TypeError):
                valid = False
            if row["act_symbol"] != symbol or trading_day > cutoff or trading_day in dates or not valid:
                raise ValueError(f"Invalid price row: {symbol} {trading_day}")
            dates.add(trading_day)
        result[symbol] = {
            "status": "ok" if dates else "no_rows",
            "sessions": len(dates),
            "snapshot_close": cutoff in dates,
            "first_session": min(dates).isoformat() if dates else None,
            "last_session": max(dates).isoformat() if dates else None,
        }
    counts = {
        "price_series": sum(bool(row["sessions"]) for row in result.values()),
        "snapshot_close": sum(row.get("snapshot_close", False) for row in result.values()),
        "at_least_252_sessions": sum(row["sessions"] >= 252 for row in result.values()),
        "at_least_756_sessions": sum(row["sessions"] >= 756 for row in result.values()),
        "at_least_1250_sessions": sum(row["sessions"] >= 1250 for row in result.values()),
    }
    return counts, result


def action_coverage(root, manifest, symbols, cutoff):
    receipts = json.loads(manifest.read_text())
    counts = {}
    for name in ("split", "dividend"):
        receipt = receipts.get(name, {})
        if receipt.get("status") != "ok":
            counts[name + "_rows"] = None
            continue
        body = (root / receipt["file"]).read_bytes()
        if hashlib.sha256(body).hexdigest() != receipt["sha256"]:
            raise ValueError(f"Corporate action receipt hash mismatch: {name}")
        rows = json.loads(body)["rows"]
        seen = set()
        for row in rows:
            key = (row["act_symbol"], date.fromisoformat(row["ex_date"]))
            fields = ("to_factor", "for_factor") if name == "split" else ("amount",)
            if (key[0] not in symbols or key[1] > cutoff or key in seen
                    or not all(Decimal(row[field]) > 0 for field in fields)):
                raise ValueError(f"Invalid {name} row: {key}")
            seen.add(key)
        counts[name + "_rows"] = len(rows)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/u02"))
    parser.add_argument("--as-of", type=date.fromisoformat, required=True)
    parser.add_argument("--prices", type=Path)
    parser.add_argument("--actions", type=Path, help="Optional separate corporate action manifest")
    args = parser.parse_args()
    root = args.data
    sample = json.loads((root / "sample.json").read_text())
    manifest = json.loads((root / "sec-manifest.json").read_text())
    lookup = {(r["cik"], r["resource"]): r for r in manifest}
    issuers = []
    n_docs = Counter()
    for issuer in sample:
        cik = issuer["issuer_id"]
        facts = {}
        for kind in ("submissions", "companyfacts"):
            receipt = lookup.get((cik, kind), {})
            if receipt.get("status") not in {"ok", "cached"}:
                continue
            body = (root / "sec" / cik / (kind + ".json")).read_bytes()
            if hashlib.sha256(body).hexdigest() != receipt["sha256"]:
                raise ValueError(f"SEC receipt hash mismatch: {cik} {kind}")
            doc = json.loads(body)
            if int(doc["cik"]) != int(cik):
                raise ValueError(f"SEC CIK mismatch: {cik} {kind}")
            n_docs[kind] += 1
            if kind == "companyfacts":
                facts = doc["facts"].get("us-gaap", {})
        flags, refs = screen_inputs(facts, args.as_of.isoformat())
        issuers.append(dict(cik=cik, ticker=issuer["ticker"], inputs=flags, sec_evidence=refs))
    counts = {key: sum(row["inputs"][key] for row in issuers) for key in issuers[0]["inputs"]}
    summary = dict(as_of=args.as_of.isoformat(), sample_issuers=len(sample),
                   sec_resource_counts=dict(n_docs), annual_input_counts=counts)
    prices = {}
    if args.prices:
        summary["price_input_counts"], prices = price_coverage(args.prices, sample, args.as_of)
    action_manifest = args.actions or (args.prices / "manifest.json" if args.prices else None)
    if action_manifest:
        summary["action_input_counts"] = action_coverage(
            action_manifest.parent, action_manifest, {row["ticker"] for row in sample}, args.as_of
        )
    (root / "coverage.json").write_text(
        json.dumps(dict(summary, issuers=issuers, prices=prices), indent=2) + "\n"
    )
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
