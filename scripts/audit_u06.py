"""Reproduce the historical data gate without publishing investment returns."""
import argparse
from bisect import bisect_right
from collections import Counter
import csv
from datetime import date
from hashlib import sha256
import json
from pathlib import Path

from lxml import html

ROOT = Path(__file__).resolve().parents[1]
REVISION = "vu3q8i6do9e58lu552qtb8tg2gb6l28g"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_bytes())


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n")


def write_csv(path, rows):
    if not rows:
        raise ValueError(f"No evidence rows for {path.name}")
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def symbol(value):
    # The sources differ in delimiter notation for some share classes.
    return value.strip().replace("-", ".").upper()


def wiki_snapshot(source, day, close):
    receipt = read_json(source / f"wiki-{day}.json")
    revision, = receipt["query"]["pages"]["2676045"]["revisions"]
    if close < revision["timestamp"]:
        raise ValueError(f"Future snapshot for {day}")
    path = source / f"wiki-{day}.html"
    document = html.parse(str(path))
    header, *rows = document.xpath('//table[@id="constituents"]//tr')
    columns = [" ".join(c.text_content().split()) for c in header.xpath("th")]
    output = {}
    source_hash = digest(path)
    for row in rows:
        fields = [" ".join(c.text_content().split()) for c in row.xpath("td")]
        if not fields:
            continue
        data = dict(zip(columns, fields, strict=True))
        ticker = symbol(data["Symbol"])
        cik = data["CIK"]
        if ticker in output or not cik.isascii() or not cik.isdecimal() or len(cik) > 10:
            raise ValueError(f"Invalid or duplicate historical identifier on {day}: {ticker}")
        output[ticker] = dict(
            cutoff=close, ticker=ticker, issuer_cik=cik.zfill(10), security_name=data["Security"],
            sector=data["GICS Sector"], subindustry=data["GICS Sub-Industry"],
            source_revision=revision["revid"], source_timestamp=revision["timestamp"],
            sha256=source_hash, status="provisional_membership",
        )
    if not output:
        raise ValueError(f"No constituents on {day}")
    return output


def component_history(path):
    history = {}
    events = []
    previous = None
    with path.open(newline="") as handle:
        for row in csv.DictReader(handle):
            day = date.fromisoformat(row["date"]).isoformat()
            raw = [symbol(ticker) for ticker in row["tickers"].split(",")]
            tickers = set(raw)
            if day in history or "" in tickers or len(raw) != len(tickers):
                raise ValueError(f"Invalid comparison membership at {day}")
            history[day] = tickers
            if previous is not None:
                events.extend((day, ticker, "add") for ticker in sorted(tickers - previous))
                events.extend((day, ticker, "remove") for ticker in sorted(previous - tickers))
            previous = tickers
    if list(history) != sorted(history):
        raise ValueError("Component comparison snapshots are out of order")
    return history, events


def close_calendar(protocol):
    import exchange_calendars

    days = protocol["windows"]["pilot_evaluations"]
    calendar = exchange_calendars.get_calendar("XNYS", start=days[0], end="2024-01-08")
    sessions = {str(day.date()): pos for pos, day in enumerate(calendar.sessions)}
    return {
        day: (calendar.schedule.iloc[sessions[day]]["close"].strftime("%Y-%m-%dT%H:%M:%SZ"),
              str(calendar.sessions[sessions[day] + 1].date()))
        for day in days
    }


def reconcile_membership(source, protocol, output):
    history_file = source / "components.csv"
    comparison, candidate_events = component_history(history_file)
    dates = sorted(comparison)
    comparison_hash = digest(history_file)
    raw_price = source / "dolt-session-closes.csv"
    prices = Counter()
    if raw_price.exists():
        with raw_price.open(newline="") as handle:
            for row in csv.DictReader(handle):
                if float(row["close"]) > 0 and int(row["volume"]) > 0:
                    prices[row["date"], symbol(row["act_symbol"])] += 1
    rows, checks = [], []
    windows = close_calendar(protocol)
    official = read_json(source / "official-changes.json")
    download = {r["url"]: r for r in official["downloads"]}
    official_rows = [dict(
        effective_date=r["date"], ticker=r["cells"][1] if len(r["cells"]) > 1 else "",
        removed_ticker=r["cells"][3] if len(r["cells"]) > 3 else "",
        action="candidate_notice", source="wiki_pinned_notice_index",
        announcement_date="", report_date="", filing_date="",
        references=" ".join(r["urls"]),
        status="pdf_requires_terms_review" if any(download[url].get("pdf_verified") for url in r["urls"])
        else "official_document_unverified",
    ) for r in official["events"]]
    first_day, last_day = protocol["windows"]["pilot"]
    for day, result in windows.items():
        close, next_session = result
        snapshot = wiki_snapshot(source, day, close)
        same_day = dates[bisect_right(dates, day) - 1]
        comparison_set = comparison[same_day]
        rows.extend(snapshot.values())
        checks.append(dict(
            day=day, close_utc=close, next_session=next_session,
            candidate_securities=len(snapshot), candidate_issuers=len({r["issuer_cik"] for r in snapshot.values()}),
            wiki_revision=next(iter(snapshot.values()))["source_revision"], comparison_as_of=same_day,
            comparison_count=len(comparison_set), wiki_only=sorted(set(snapshot) - comparison_set),
            comparison_only=sorted(comparison_set - set(snapshot)),
            missing_evaluation_close=sorted(t for t in snapshot if not prices[day, t]),
            missing_next_close=sorted(t for t in snapshot if not prices[next_session, t]),
            duplicate_price=sorted(t for t in snapshot if prices[day, t] > 1 or prices[next_session, t] > 1),
        ))
    write_csv(output / "historical_universe.csv", rows)
    write_csv(output / "security_master.csv", [
        dict(observed_cutoff=r["cutoff"], ticker=r["ticker"], cik=r["issuer_cik"],
             class_label=r["security_name"], stable_security_id="", valid_from="", valid_to="",
             exchange="", source_revision=r["source_revision"], sha256=r["sha256"],
             status="point_observation_identity_gate_open") for r in rows
    ])
    for day, ticker, action in candidate_events:
        if first_day <= day <= last_day:
            official_rows.append(dict(
                effective_date=day, ticker=ticker, removed_ticker="", action=action, source="comparison_csv",
                announcement_date="", report_date="", filing_date="", references=comparison_hash,
                status="provisional_effective_date",
            ))
    write_csv(output / "membership_events.csv", official_rows)
    return {
        "status": "PARTIAL", "approved_quarters": 0, "candidate_quarters": len(checks), "quarters": checks,
        "candidate_rows": len(rows), "membership_event_records": len(official_rows),
        "comparison_source_sha256": comparison_hash, "dolt_revision": REVISION,
        "dolt_close_sha256": digest(raw_price) if raw_price.exists() else None,
        "blocks": [
            "official_effective_date_coverage_and_source_independence_not_certified",
            "historical_security_validity_ranges_not_complete",
            "historical_pit_price_actions_and_terminal_inputs_not_complete",
            "complete_verified_benchmarks_unavailable",
        ],
        "team_use": {"pioneer": "NOT_EVALUABLE", "opportunity": "NOT_EVALUABLE", "compound": "NOT_EVALUABLE",
                     "shield": "group_mapping_pending", "liquidity": "group_mapping_pending"},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "data/u06/sources")
    parser.add_argument("--out", type=Path, default=ROOT / "data/u06")
    parser.add_argument("--require-score-ready", action="store_true")
    args = parser.parse_args()
    frozen = ROOT / "config/u06.protocol.v1.json"
    if digest(frozen) != digest(args.source.parent / "protocol.json"):
        parser.exit(1, "Protocol hash mismatch\n")
    protocol = read_json(frozen)
    rule = protocol["screening"]
    if digest(ROOT / rule["path"]) != rule["sha256"]:
        parser.exit(1, "Screening configuration hash mismatch\n")
    args.out.mkdir(parents=True, exist_ok=True)
    result = reconcile_membership(args.source, protocol, args.out)
    write_json(args.out / "data_gate_report.json", result)
    print(f"U06 {result['status']}: {result['candidate_quarters']} candidate quarters, "
          f"{result['approved_quarters']} approved for scoring")
    if args.require_score_ready:
        parser.exit(2, "Historical inputs have unresolved gates. Scoring and performance remain blocked.\n")


if __name__ == "__main__":
    main()
