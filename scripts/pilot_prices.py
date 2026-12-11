"""Pin market evidence, separate price bases, and quarantine unverified actions."""
from collections import defaultdict
import csv
from datetime import date
from hashlib import sha256
import json
from math import isfinite, prod

REVISION = "vu3q8i6do9e58lu552qtb8tg2gb6l28g"
SNAPSHOT = "2026-12-09"
CUTOFF = SNAPSHOT + "T21:00:00+00:00"
# These dates, ratios and text are independently checked against cached issuer reports.
SPLITS = {
    "AMZN": ("2022-06-06", 20, "amzn-split-official.html", ("june 6, 2022", "june 3, 2022", "20-for-1")),
    "GOOGL": ("2022-07-18", 20, "googl-split.html", ("july 15, 2022", "20-for-one")),
    "WMT": ("2024-02-26", 3, "wmt.raw", ("feb. 26, 2024", "3-for-1")),
}
# GE spin-offs distribute other securities. The cash dividend series cannot express total return.
NONCASH = {"GE": ("2023-01-04", "2024-04-02"), "IBM": ("2021-11-03",)}


def checked_bytes(path, digest):
    body = path.read_bytes()
    if sha256(body).hexdigest() != digest:
        raise ValueError(f"Source hash mismatch: {path}")
    return body


def split_plan(provider_rows, approved):
    """One effective event per verified action, or an explicit quarantine."""
    rows = {day: ratio for day, ratio in provider_rows}
    if len(rows) != len(provider_rows):
        raise ValueError("Duplicate provider split key")
    if not rows and approved is None:
        return {}, []
    if approved is None or rows.get(approved[0]) != approved[1] or set(rows.values()) != {approved[1]}:
        return {}, sorted(rows)
    return {approved[0]: approved[1]}, sorted(set(rows) - {approved[0]})


def shares_on_terminal_basis(observations, splits, verified_from):
    """Apply each verified split to original pre-split counts only."""
    values = []
    for day, amount in observations:
        if day < verified_from or not isfinite(amount) or amount <= 0:
            raise ValueError("Share-count basis or coverage unverified")
        values.append(amount * prod(r for event,r in splits.items() if event > day))
    return values


def adjusted_series(prices, sessions, splits, dividends, action_breaks=()):
    result, previous, total = {}, None, 100.0
    for day in sessions:
        if day not in prices:
            previous = None
            continue
        factor = prod(r for d, r in splits.items() if d > day)
        close = prices[day] / factor
        cash = dividends.get(day, 0) / factor
        if day in action_breaks:
            previous = None
        total = total * (close + cash) / previous if previous else 100.0
        result[day] = dict(raw_close=prices[day], split_close=close, total_return_segment=total,
                           daily_total_return=(close + cash) / previous - 1 if previous else None,
                           total_return_eligible_for_scoring=False)
        previous = close
    return result


def load_market(root, evidence, sample, snapshot_closes, sessions):
    from lxml import html

    follow = root / "followup"
    export_path = follow / "sql/exports.json"
    export = json.loads(export_path.read_bytes())
    if export["revision"] != REVISION:
        raise ValueError("Price revision mismatch")
    receipt = export["exports"]["history.csv"]
    if receipt["sha256"] != "a6d4cbcd08e779257b8b494e129499a18a07e6f246b70e7b976c67d4516df01e":
        raise ValueError("Fixed U02 history receipt changed")
    history = checked_bytes(follow / "sql/history.csv", receipt["sha256"])
    prices = defaultdict(dict)
    for row in csv.DictReader(history.decode().splitlines()):
        symbol, day, close = row["act_symbol"], row["date"], float(row["close"])
        if day in prices[symbol] or not isfinite(close) or close <= 0 or day > SNAPSHOT:
            raise ValueError("Invalid or duplicate raw close")
        if day not in sessions:
            raise ValueError("Unexpected price session")
        prices[symbol][day] = close
    if set(prices) != {r["ticker"] for r in sample}:
        raise ValueError("Unexpected price issuer set")

    existing_events = json.loads(checked_bytes(root / "prices/corporate-actions-manifest.json",
                                               "a31ea2fed2e931015cf49e937c0fe6833d0b08d1fd3c163bc25740eff80463ae"))
    actions = {}
    for kind, receipt_action in existing_events.items():
        if REVISION not in receipt_action["query"]:
            raise ValueError("Action revision mismatch")
        actions[kind] = json.loads(checked_bytes(root / "prices" / receipt_action["file"],
                                                receipt_action["sha256"]))["rows"]
        keys = [(r["act_symbol"], r["ex_date"]) for r in actions[kind]]
        if len(keys) != len(set(keys)) or any(day > SNAPSHOT or symbol not in prices for symbol, day in keys):
            raise ValueError("Invalid corporate action key")

    fb_manifest = json.loads((follow / "sql-events/exports.json").read_bytes())
    if fb_manifest["revision"] != REVISION:
        raise ValueError("META alias revision mismatch")
    fb_digest = fb_manifest["exports"]["fb-before-transition.csv"]["sha256"]
    fb = checked_bytes(follow / "sql-events/fb-before-transition.csv", fb_digest)
    meta_notice = (follow / "events/meta-investor.html").read_bytes()
    alias_confirmed = "prior to market open on june 9, 2022" in " ".join(
        html.fromstring(meta_notice).text_content().lower().split())
    added = []
    if alias_confirmed:
        for row in csv.DictReader(fb.decode().splitlines()):
            day, value = row["date"], float(row["close"])
            if row["act_symbol"] != "FB" or day >= "2022-06-09" or day not in sessions or not isfinite(value) or value <= 0:
                raise ValueError("Invalid pre-transition FB observation")
            if day not in prices["META"]:
                prices["META"][day] = value
                added.append(day)

    audit, adjusted = {}, {}
    for issuer in sample:
        s = issuer["ticker"]
        if prices[s].get(SNAPSHOT) != snapshot_closes[s]:
            raise ValueError(f"Snapshot close mismatch {s}")
        raw_splits = [(r["ex_date"], float(r["to_factor"]) / float(r["for_factor"]))
                      for r in actions["split"] if r["act_symbol"] == s]
        approved, issuer_evidence = None, None
        if s in SPLITS:
            day, factor, filename, phrases = SPLITS[s]
            path = (follow / "events" if s == "WMT" else evidence) / filename
            if path.is_file():
                body = path.read_bytes()
                words = " ".join(html.fromstring(body).text_content().lower().split())
                if all(p in words for p in phrases):
                    prior = sessions[sessions.index(day) - 1]
                    before, after = prices[s].get(prior), prices[s].get(day)
                    if before and after and .8 <= after * factor / before <= 1.2:
                        approved = (day, factor)
                    issuer_evidence = {"file": filename, "sha256": sha256(body).hexdigest()}
        splits, suppressed = split_plan(raw_splits, approved)
        unresolved = bool(raw_splits and not splits)
        dividends = {r["ex_date"]: float(r["amount"]) for r in actions["dividend"] if r["act_symbol"] == s}
        if any(not isfinite(v) or v < 0 for v in dividends.values()):
            raise ValueError("Invalid distribution amount")
        allowed_actions = sorted(d for d in dividends if d in sessions and d in prices[s] and d not in splits)
        blocked_dates = sorted(set(dividends) - set(allowed_actions))
        breaks = set(NONCASH.get(s, ())) | set(blocked_dates)
        breaks.update(x for x, _ in raw_splits if unresolved)
        series = adjusted_series(prices[s], sessions, splits, {k: dividends[k] for k in allowed_actions}, breaks)
        if unresolved:
            # Keep raw close, while removing dependent adjusted values before the uncertain action.
            last = max(x for x, _ in raw_splits)
            for date_key in series:
                if date_key <= last:
                    series[date_key]["split_close"] = None
                    series[date_key]["total_return_segment"] = None
                    series[date_key]["daily_total_return"] = None
        adjusted[s] = series
        audit[s] = dict(expected_sessions=len(sessions), missing_sessions=sorted(set(sessions) - set(prices[s])),
                        approved_splits=splits, suppressed_split_rows=suppressed if not unresolved else [],
                        quarantined_split_dates=suppressed if unresolved else [],
                        accepted_dividend_count=len(allowed_actions), quarantined_dividend_dates=blocked_dates,
                        noncash_distribution_breaks=sorted(NONCASH.get(s, ())), issuer_evidence=issuer_evidence,
                        alias_sessions=added if s == "META" else [],
                        alias_sha256=fb_digest if s == "META" else None,
                        alias_notice_sha256=sha256(meta_notice).hexdigest() if s == "META" else None)
    provenance = {
        "kind": "price", "accession": None, "tag": "ohlcv.close", "unit": "USD/share",
        "period_start": sessions[0], "period_end": SNAPSHOT, "available_at": CUTOFF,
        "revision": REVISION, "sha256": receipt["sha256"],
    }
    return adjusted, audit, provenance
