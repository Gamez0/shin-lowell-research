"""One-off PIT price overlay for the frozen 2023 pioneer cohort."""
import argparse
import csv
import json
import runpy
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from fractions import Fraction
from pathlib import Path
from statistics import mean

from scripts.normalize_u02_sec import ANNUAL, contexts
from scripts.pilot_prices import checked_bytes

BASE = Path("data/pioneer-20231229")
WORK = Path("data/pioneer-v02-20231229")
CONFIG = Path("config/pioneer.v0.2.experiment.json")
CLOSES = Path("data/u06/sources/dolt-session-closes.csv")
HISTORY = Path("data/u05/market-stream/history.csv")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read_csv(path):
    with path.open(newline="") as handle:
        yield from csv.DictReader(handle)


def save(name, value):
    (WORK / name).write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")


def annual_eps(book, cutoff):
    # Scope the full fiscal year using accepted annual form metadata, then
    # require the EPS duration and accession to agree with that exact period.
    annual = {a: x for a, x in book.accepted.items() if x[0] <= cutoff and x[2].removesuffix("/A") in ANNUAL}
    if not annual:
        return None, "annual_filing_missing"
    end = max(x[1] for x in annual.values())
    if not 0 <= (cutoff.date() - end).days <= 400:
        return None, "latest_annual_period_stale"
    scope = {a: x for a, x in annual.items() if x[1] == end}
    records = book.facts.get("EarningsPerShareDiluted", {}).get("units", {}).get("USD/shares", [])
    selected, _ = contexts(records, scope)
    matches = [r for (start, stop), r in selected.items()
               if stop == end and 330 <= (stop - start).days + 1 <= 400]
    if not matches and book.symbol == "ENPH":
        # The contemporaneous 10-K explicitly labels this standard tag as
        # diluted net income per share in the consolidated income statement.
        from lxml import html
        from scripts.reconcile_u06_filings import statement_facts

        accession = "0001463101-23-000025"
        receipt = next(r for r in json.loads((BASE / "pit-manual-crosscheck.json").read_bytes())
                       if r["ticker"] == book.symbol and r["accession"] == accession)
        filing = checked_bytes(BASE / f"pit-ENPH-{accession}.html", receipt["sha256"])
        tree = html.fromstring(filing)
        tag = "IncomeLossFromContinuingOperationsPerDilutedShare"
        assert any("net income per share, diluted" in " ".join(tr.text_content().split()).lower()
                   for tr in tree.xpath('//tr[.//*[@name=$tag]]', tag=f"us-gaap:{tag}"))
        for (_, start, stop), values in statement_facts(tree, [tag], "USD/shares").items():
            if stop == str(end) and len(values) == 1 and accession in scope:
                if 330 <= (end - datetime.fromisoformat(start).date()).days + 1 <= 400:
                    matches.append(dict(value=next(iter(values)), accession=accession, start=start, end=stop,
                                        accepted_at=scope[accession][0].isoformat(), original_sha256=receipt["sha256"]))
    if len(matches) != 1:
        return None, "annual_diluted_eps_missing_or_ambiguous"
    value = matches[0]
    if value["value"] <= 0:
        return value, "nonpositive_diluted_eps"
    return value, None


def normalize_symbol(ticker):
    return ticker.replace(".", "-")


def adjusted_eps(record, splits, history, sessions, cutoff):
    eps = record["value"]
    checked = []
    for day, factor in sorted(splits.items()):
        if not record["end"] < day <= cutoff.date().isoformat():
            continue
        filing_day = datetime.fromisoformat(record["accepted_at"]).astimezone(cutoff.tzinfo).date().isoformat()
        if day <= filing_day:
            return None, checked, "split_between_fiscal_end_and_filing_basis_unverified"
        if day not in sessions or sessions.index(day) == 0:
            return None, checked, "split_session_unverified"
        previous = sessions[sessions.index(day) - 1]
        if previous not in history or day not in history:
            return None, checked, "split_price_pair_missing"
        ratio = history[day] * factor / history[previous]
        if not Decimal(".78") <= ratio <= Decimal("1.22"):
            return None, checked, "split_price_basis_mismatch"
        eps /= factor
        checked.append(dict(effective_date=day, factor=str(factor), continuity=str(ratio)))
    return eps, checked, None


def percentiles(values):
    ordered = sorted(values, key=values.get)
    result = {}
    i = 0
    while i < len(ordered):
        end = i + 1
        while end < len(ordered) and values[ordered[i]] == values[ordered[end]]:
            end += 1
        rank = Fraction(100 * (i + end - 1), 2 * (len(ordered) - 1))
        for k in ordered[i:end]:
            result[k] = rank
        i = end
    return result


def rank(config):
    from exchange_calendars import get_calendar

    cutoff = datetime.fromisoformat(config["valuation_cutoff"])
    valuation = cutoff.date().isoformat()
    baseline = json.loads(checked_bytes(BASE / "selection.json", config["baseline_selection_sha256"]))
    eligible = sorted((row for row in baseline["rows"] if row["rank_eligible"]), key=lambda r: r["selection_order"])
    assert len(eligible) == len({r["cik"] for r in eligible}) == 100
    assert all(row["coverage"] >= .8 for row in eligible)
    assert digest(CLOSES) == config["close_sha256"]
    assert next(read_csv(WORK / "dolt-revision.csv"))["revision"] == config["dolt_revision"]
    tickers = {normalize_symbol(r["ticker"]) for r in eligible}
    locked_prices = {}
    for row in read_csv(CLOSES):
        t = normalize_symbol(row["act_symbol"])
        if row["date"] == valuation and t in tickers and row["close"] and int(row["volume"] or 0) > 0:
            assert t not in locked_prices
            locked_prices[t] = Decimal(row["close"])
    splits = defaultdict(dict)
    for row in read_csv(WORK / "dolt-splits.csv"):
        t = normalize_symbol(row["act_symbol"])
        if t in tickers:
            date = row["ex_date"]
            factor = Decimal(row["to_factor"]) / Decimal(row["for_factor"])
            assert factor > 0 and date not in splits[t]
            splits[t][date] = factor
    history_receipt = json.loads((HISTORY.parent / "receipt.json").read_bytes())["history.csv"]
    assert history_receipt["revision"] == config["dolt_revision"]
    assert digest(HISTORY) == history_receipt["sha256"]
    history = defaultdict(dict)
    for row in read_csv(HISTORY):
        t = normalize_symbol(row["act_symbol"])
        if t in tickers and row["date"] <= valuation and row["close"] and int(row["volume"] or 0) > 0:
            history[t][row["date"]] = Decimal(row["close"])
    days = [str(d.date()) for d in get_calendar("XNYS", start="2022-11-23", end=valuation).sessions]
    facts = runpy.run_path(str(BASE / "score.py"))["HistoricalFacts"]
    rows = []
    for row in eligible:
        ticker = normalize_symbol(row["ticker"])
        book = facts(row, row["cik"])
        for path, checksum in book.source_paths.items():
            assert baseline["sec_file_sha256"][path] == checksum
        period, error = annual_eps(book, cutoff)
        price = locked_prices.get(ticker)
        previous_price = history[ticker].get(valuation)
        if not error and (price is None or price <= 0):
            error = "historical_close_missing"
        if not error and previous_price is not None and previous_price != price:
            error = "historical_close_conflict"
        if not error and len(row["classes"]) != 1:
            error = "eps_share_class_unverified"
        eps, split_refs = None, []
        if not error:
            eps, split_refs, error = adjusted_eps(period, splits[ticker], history[ticker], days, cutoff)
        result = dict(ticker=row["ticker"], name=row["name"], growth_score=str(row["score"]),
                      close=str(price) if price is not None else None,
                      original_eps=str(period["value"]) if period else None,
                      eps=str(eps) if eps is not None else None,
                      annual_accession=period["accession"] if period else None,
                      annual_start=period["start"] if period else None, annual_end=period["end"] if period else None,
                      eps_accepted_at=period["accepted_at"] if period else None,
                      eps_original_sha256=period.get("original_sha256") if period else None, splits=split_refs,
                      earnings_yield=str(eps / price) if not error else None,
                      pe=str(price / eps) if not error else None, reason=error)
        rows.append(result)
    valid = [r for r in rows if not r["reason"]]
    groups = {"v01_original": [r["ticker"] for r in rows[:config["portfolio_size"]]]}
    status = "PARTIAL" if len(valid) < config["min_price_eligible"] else "ranked"
    if status == "ranked":
        gp = percentiles({r["ticker"]: Decimal(r["growth_score"]) for r in valid})
        ep = percentiles({r["ticker"]: Decimal(r["earnings_yield"]) for r in valid})
        for r in valid:
            t = r["ticker"]
            score = gp[t] * Fraction(config["weights"]["growth_percentile"]) + ep[t] * Fraction(config["weights"]["earnings_yield_percentile"])
            r.update(growth_percentile=str(gp[t]), earnings_yield_percentile=str(ep[t]), v02_score=str(score))
        groups["v01_matched"] = [r["ticker"] for r in valid[:config["portfolio_size"]]]
        combined = sorted(valid, key=lambda r: (-Fraction(r["v02_score"]), -Decimal(r["growth_score"]), r["ticker"]))
        groups["v02"] = [r["ticker"] for r in combined[:config["portfolio_size"]]]
    save("ranking.json", dict(status=status, price_eligible=len(valid), rows=rows, portfolios=groups,
                             split_sha256=digest(WORK / "dolt-splits.csv"), config_sha256=digest(CONFIG)))
    print(status, len(valid), dict(Counter(r["reason"] for r in rows)), groups)


def settle(config, ranking_sha):
    ranking = json.loads(checked_bytes(WORK / "ranking.json", ranking_sha))
    assert ranking["config_sha256"] == digest(CONFIG)
    prior = json.loads(checked_bytes(BASE / "returns.json", config["baseline_returns_sha256"]))
    assert prior["sort_selection_sha256"] == config["baseline_selection_sha256"]
    spy = prior["benchmark"]["net_return"]
    groups = {}
    by_ticker = {r["ticker"]: r for r in ranking["rows"]}
    for name, members in ranking["portfolios"].items():
        rows = []
        for ticker in members:
            result = prior["records"][normalize_symbol(ticker)]
            value = result.get("net_return")
            rows.append(dict(**by_ticker[ticker], net_return=value,
                             beats_spy=value > spy if value is not None else None,
                             return_reason=result.get("reason")))
        terminal = None if any(r["net_return"] is None for r in rows) else mean(r["net_return"] for r in rows)
        groups[name] = dict(rows=rows, net_return=terminal, excess=terminal - spy if terminal is not None else None,
                            winners=sum(r["beats_spy"] is True for r in rows),
                            unresolved=sum(r["net_return"] is None for r in rows))
    save("comparison.json", dict(price_eligible=ranking["price_eligible"], ranking_sha256=ranking_sha, spy=spy, portfolios=groups))
    for name, output in groups.items():
        print(name, *(output[k] for k in ("net_return", "excess", "winners", "unresolved")))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--settle", metavar="FROZEN_RANKING_SHA256")
    args = parser.parse_args()
    config = json.loads(CONFIG.read_bytes())
    if args.settle:
        settle(config, args.settle)
    else:
        rank(config)


if __name__ == "__main__":
    main()
