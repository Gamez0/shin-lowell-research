"""Verify event evidence and preserve unresolved cash and identity conditions."""
import argparse
import csv
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from lxml import etree, html

from scripts.audit_u06 import REVISION, ROOT, digest, read_json, write_csv, write_json
from scripts.register_u06_sample import fund_positions


def corroborate(path, terms, document=None):
    content = document.read_text() if document else html.parse(str(path)).getroot().text_content()
    text = " ".join(content.lower().split())
    absent = [term for term in terms if term.lower() not in text]
    if absent:
        raise ValueError(f"{path.name} missing reviewed terms {absent}")
    return {"file": path.name, "sha256": digest(path)}


def nominal_cash_return(last_close, consideration):
    close = Decimal(last_close)
    cash = Decimal(consideration)
    if not close.is_finite() or not cash.is_finite() or close <= 0 or cash <= 0:
        raise ValueError("Missing or invalid last-trade price or cash consideration")
    return cash / close - 1


def latest_prices(path):
    last = {}
    with path.open(newline="") as handle:
        for row in csv.DictReader(handle):
            ticker = row["act_symbol"]
            if ticker not in last or row["date"] > last[ticker]["date"]:
                last[ticker] = row
    return last


def applications(work):
    source = work / "sources"
    cached = ROOT / "data/u02/followup"
    notices = {
        "TSLA": "fe23e3cdcd331468",
        "TWTR": "3fc2c1b99b7b58a0",
        "ATVI": "90d5ee3e52b69260",
        "SIVB": "d402190b4ccc146a",
    }
    def notice(ticker, terms):
        p = source / f"official-{notices[ticker]}.pdf"
        return corroborate(p, terms, p.with_suffix(".pdf.txt"))

    cases = [{
        "ticker": "TSLA", "event": "index_addition", "effective_date": "2020-12-21",
        "first_announced": "2020-11-16", "notice_date": "2020-12-11", "status": "terms_verified",
        "refs": [notice("TSLA", ["December 11, 2020", "December 21", "previously announced on November 16"])],
    }, {
        "ticker": "META", "event": "FB_to_META", "effective_date": "2022-06-09",
        "status": "transition_verified_separate_new_FB_identity",
        "refs": [corroborate(cached / "events/meta-investor.html", ["prior to market open on June 9, 2022"]),
                 {"sha256": digest(cached / "sql-events/symbols.csv"), "revision": REVISION,
                  "reused_ticker": "FB", "security_name": "ProShares S&P 500 Dynamic Buffer ETF"}],
    }, {
        "ticker": "GOOGL", "event": "class_and_split", "effective_date": "2022-07-18",
        "status": "duplicate_provider_split_quarantined", "provider_candidate_dates": ["2022-06-30", "2022-07-18"],
        "refs": [corroborate(ROOT / "data/u04/evidence/googl-split.html", ["20-for-one", "Class A", "Class B", "Class C"]),
                 {"sha256": digest(source / "dolt-split-check.csv"), "revision": REVISION}],
    }, {
        "ticker": "GE", "event": "spin_off", "effective_date": "2024-04-02",
        "status": "terms_verified", "distribution": "1 GEV for 4 GE, record date 2024-03-19",
        "refs": [corroborate(source / "ge-0001193125-24-084038.html",
                            ["April 2, 2024", "one share of GE Vernova common stock for every four"])],
    }, {
        "ticker": "WMT", "event": "split_trade_basis", "effective_date": "2024-02-26",
        "status": "issuer_split_terms_verified",
        "refs": [corroborate(source / "wmt-split.html", ["3-for-1", "Feb. 26, 2024"])],
    }, {
        "ticker": "AAPL", "event": "split_and_dividend_basis", "effective_date": "2020-08-31",
        "status": "cached_split_and_dividend_history",
        "refs": [corroborate(source / "aapl-dividends.html", ["dividend amounts not split adjusted", "$0.24"]),
                 {"sha256": digest(source / "dolt-split-check.csv"), "revision": REVISION}],
    }, {
        "ticker": "SIVB", "event": "trading_halt_and_chapter_11", "effective_date": "2023-03-10",
        "parent_chapter_11_date": "2023-03-17", "index_removal_date": "2023-03-15",
        "status": "terminal_recovery_unverified",
        "refs": [corroborate(source / "sivb-0001193125-23-073665.html", ["halted on March 10, 2023", "Chapter 11"]),
                 notice("SIVB", ["March 10, 2023", "March 15", "NASD:SIVB"])],
    }]
    price_file = cached / "sql/delist-window.csv"
    delist = latest_prices(price_file)
    terminals = []
    for ticker, cash, date, announced, removal, path, terms in [
        ("TWTR", "54.20", "2022-10-27", "2022-10-27", "2022-11-01", source / "twtr-close-13d.html",
         ["October 27, 2022", "$54.20 in cash"]),
        ("ATVI", "95.00", "2023-10-13", "2023-10-13", "2023-10-18", cached / "events/atvi-close-8k.html",
         ["October 13, 2023", "$95.00 in cash"]),
    ]:
        filing = corroborate(path, terms)
        previous = delist[ticker]
        cases.append(dict(ticker=ticker, event="cash_merger", effective_date=date, index_removal_date=removal,
                          status="consideration_verified_cash_availability_unverified",
                          refs=[filing, notice(ticker, [datetime.fromisoformat(announced).strftime("%B %d, %Y"),
                                                      f"{datetime.fromisoformat(removal):%B} {datetime.fromisoformat(removal).day}", ticker])]))
        terminals.append(dict(ticker=ticker, last_trade=previous["date"], last_close=previous["close"],
                              effective_date=date, cash_consideration_usd=cash, cash_available_on="",
                              nominal_cash_vs_last_close=str(nominal_cash_return(previous["close"], cash)),
                              verified_total_terminal_return="", reason="paying_agent_or_account_availability_unverified",
                              price_revision=REVISION, price_sha256=digest(price_file), filing_sha256=filing["sha256"]))
    siv = latest_prices(source / "dolt-session-closes.csv")["SIVB"]
    terminals.append(dict(ticker="SIVB", last_trade=siv["date"], last_close=siv["close"], effective_date="2023-03-17",
                          cash_consideration_usd="", cash_available_on="", nominal_cash_vs_last_close="",
                          verified_total_terminal_return="", reason="bankruptcy_equity_recoveries_and_otc_chain_unverified",
                          price_revision=REVISION, price_sha256=digest(source / "dolt-session-closes.csv"),
                          filing_sha256=cases[6]["refs"][0]["sha256"]))
    missing_close_path = source / "dolt-missing-close-cases.csv"
    missing_close_refs = {"sha256": digest(missing_close_path), "revision": REVISION}
    affected = latest_prices(missing_close_path)
    with missing_close_path.open(newline="") as handle:
        close_keys = {(r["date"], r["act_symbol"]) for r in csv.DictReader(handle)}
    if any((day, ticker) in close_keys for day, ticker in (
        ("2022-06-30", "ELV"), ("2022-07-01", "ELV"),
        ("2022-09-30", "CTXS"), ("2022-10-03", "DRE"),
    )):
        raise ValueError("Unexpected change to the fixed historical close observations")
    cases.extend([{
        "ticker": "ELV", "event": "anthem_name_and_symbol_change", "status": "new_symbol_price_gap",
        "last_observed_ANTM_before_gap": {"date": affected["ANTM"]["date"], "close": affected["ANTM"]["close"]},
        "refs": [corroborate(source / "ELV-0001193125-22-183957.html", ["Elevance Health", "ELV NYSE"]),
                 missing_close_refs],
    }, {
        "ticker": "CTXS", "event": "cash_merger_and_preopen_halt", "effective_date": "2022-09-30",
        "status": "last_exchange_trade_verified_settlement_unverified",
        "index_removal_date": "2022-10-03", "consideration_usd": "104.00",
        "last_trade": affected["CTXS"]["date"], "last_close": affected["CTXS"]["close"],
        "refs": [corroborate(source / "CTXS-0001193125-22-256805.html",
                             ["September 30, 2022", "$104.00 in cash", "halted prior to the opening of trading"]),
                 missing_close_refs],
    }, {
        "ticker": "DRE", "event": "stock_for_stock_merger", "effective_date": "2022-10-03",
        "status": "share_exchange_terms_verified_settlement_unverified",
        "exchange_ratio": "0.475 PLD per DRE", "last_trade": affected["DRE"]["date"],
        "last_close": affected["DRE"]["close"],
        "refs": [corroborate(source / "DRE-0001104659-22-105242.html",
                             ["October 3, 2022", "0.475", "Prologis Common Stock"]), missing_close_refs],
    }])
    terminals.extend([dict(
        ticker="CTXS", last_trade=affected["CTXS"]["date"], last_close=affected["CTXS"]["close"],
        effective_date="2022-09-30", cash_consideration_usd="104.00", cash_available_on="",
        nominal_cash_vs_last_close=str(nominal_cash_return(affected["CTXS"]["close"], "104.00")),
        verified_total_terminal_return="", reason="paying_agent_or_account_availability_unverified",
        price_revision=REVISION, price_sha256=missing_close_refs["sha256"], filing_sha256=cases[-2]["refs"][0]["sha256"],
    ), dict(
        ticker="DRE", last_trade=affected["DRE"]["date"], last_close=affected["DRE"]["close"],
        effective_date="2022-10-03", cash_consideration_usd="", cash_available_on="", nominal_cash_vs_last_close="",
        verified_total_terminal_return="", reason="delivery_of_successor_shares_and_fractional_cash_unverified",
        price_revision=REVISION, price_sha256=missing_close_refs["sha256"], filing_sha256=cases[-1]["refs"][0]["sha256"],
    )])
    write_csv(work / "terminal_returns.csv", terminals)
    write_json(work / "corporate_actions.json", cases)


def fund_checks(work):
    source = work / "sources"
    summary = []
    for r in read_json(source / "spy-holdings-receipts.json"):
        p = source / r["file"]
        root = etree.parse(str(p), etree.XMLParser(resolve_entities=False, no_network=True))
        observed = root.findtext(".//{*}repPdDate")
        if observed != r["report_date"]:
            raise ValueError(f"N-PORT report date mismatch at {r['accession']}: {observed}")
        positions = list(fund_positions(p))
        summary.append(dict(**r, sha256=digest(p), fund_long_equities=len(positions),
                            distinct_cusips=len({row["cusip"] for row in positions}),
                            status="fund_holdings_only_not_index_membership"))
    write_json(work / "spy_holdings_audit.json", summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=ROOT / "data/u06")
    work = parser.parse_args().work
    applications(work)
    fund_checks(work)
    print("Verified event cases, recorded five blocked terminal returns, and checked historical ETF reports")


if __name__ == "__main__":
    main()
