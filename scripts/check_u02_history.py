"""Check actual sessions and compare cloned closes with the existing pinned cache."""
import argparse
from collections import defaultdict
import csv
from datetime import date
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

AS_OF = date(2026, 12, 9)
START = date(2021, 12, 9)


def continuity(expected, observed):
    return {"expected": len(expected), "missing": sorted(expected.difference(observed)),
            "complete": expected.issubset(observed)}


def main():
    import exchange_calendars

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--history", type=Path, required=True)
    p.add_argument("--data", type=Path, default=Path("data/u02"))
    p.add_argument("--closes", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--revision", required=True)
    a = p.parse_args()
    receipts = json.loads((a.history.parent / "exports.json").read_text())
    digest = sha256(a.history.read_bytes()).hexdigest()
    if receipts["revision"] != a.revision or receipts["exports"][a.history.name].get("sha256") != digest:
        raise ValueError("History export revision or hash mismatch")
    sample_body = (a.data / "sample.json").read_bytes()
    if receipts["sample_sha256"] != sha256(sample_body).hexdigest():
        raise ValueError("History sample hash mismatch")
    sample = json.loads(sample_body)
    symbols = {row["ticker"] for row in sample}
    if len(sample) != 30 or len(symbols) != 30:
        raise ValueError("Expected fixed 30-symbol pilot")
    calendar = exchange_calendars.get_calendar("XNYS", start="2021-12-01", end="2026-12-31")
    sessions = [v.date().isoformat() for v in calendar.sessions if START <= v.date() <= AS_OF]
    market = set(sessions)
    windows = {"52w": set(sessions[-252:]), "3y": {s for s in sessions if s >= "2023-12-09"},
               "5y": market}
    observations = defaultdict(dict)
    unexpected = defaultdict(list)
    duplicates = defaultdict(set)
    bad = defaultdict(set)
    with a.history.open(newline="") as f:
        for r in csv.DictReader(f):
            symbol, day = r["act_symbol"], r["date"]
            if symbol not in symbols or not START <= date.fromisoformat(day) <= AS_OF:
                raise ValueError(f"Unexpected history key {symbol}/{day}")
            if day not in market:
                unexpected[symbol].append(day)
                continue
            low, high, close, opening = (Decimal(r[field]) for field in ("low", "high", "close", "open"))
            if not all(x.is_finite() for x in (low, high, close, opening)) or not (
                0 < low <= min(close, opening) <= max(close, opening) <= high and int(r["volume"]) >= 0
            ):
                bad[symbol].add(day)
                continue
            if day in observations[symbol]:
                duplicates[symbol].add(day)
            observations[symbol][day] = close
    manifest = json.loads((a.closes / "manifest.json").read_text())
    out = {}
    for symbol in sorted(symbols):
        body = (a.closes / manifest[symbol]["file"]).read_bytes()
        if sha256(body).hexdigest() != manifest[symbol]["sha256"]:
            raise ValueError(f"Existing snapshot close hash mismatch: {symbol}")
        row, = json.loads(body)["rows"]
        if row["act_symbol"] != symbol or row["date"] != AS_OF.isoformat():
            raise ValueError(f"Wrong snapshot close receipt: {symbol}")
        series = observations[symbol]
        close_match = series.get(AS_OF.isoformat()) == Decimal(row["close"])
        checks = {}
        for name, expected in windows.items():
            observed = series.keys() - (bad[symbol] | duplicates[symbol])
            checks[name] = continuity(expected, observed)
            checks[name]["complete"] &= close_match and not unexpected[symbol]
        out[symbol] = {"rows": len(series), "close_matches": close_match, "windows": checks,
                       "bad": sorted(bad[symbol]), "duplicates": sorted(duplicates[symbol]),
                       "unexpected": unexpected[symbol]}
    counts = {name: sum(r["windows"][name]["complete"] for r in out.values()) for name in windows}
    result = dict(revision=a.revision, as_of=AS_OF.isoformat(), calendar="XNYS",
                  sample_sha256=sha256(sample_body).hexdigest(), history_sha256=digest,
                  window_totals={key: len(value) for key, value in windows.items()}, complete=counts, issuers=out)
    a.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({key: result[key] for key in ("window_totals", "complete")}))
    return 0 if counts["52w"] >= 27 and counts["3y"] >= 3 and counts["5y"] >= 3 else 2


if __name__ == "__main__":
    raise SystemExit(main())
