"""Try bounded pinned DoltHub month queries without changing the fixed sample."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import json
from pathlib import Path
import re

import exchange_calendars

from scripts.collect_u02_prices import collect


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=Path("data/u02"))
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--revision", required=True)
    a = p.parse_args()
    if not re.fullmatch(r"[0-9a-v]{32}", a.revision):
        p.error("A 32-character Dolt revision is required")
    tickers = [q["ticker"] for q in json.loads((a.data / "sample.json").read_text())]
    if len(tickers) != 30 or any(not re.fullmatch(r"[A-Z0-9]+", s) for s in tickers):
        p.error("Expected 30 fixed sample ticker symbols")
    cal = exchange_calendars.get_calendar("XNYS", start="2021-12-01", end="2026-12-31")
    days = [d.date().isoformat() for d in cal.sessions if date(2026, 11, 1) <= d.date() <= date(2026, 11, 30)]
    day_list = ",".join(f"'{day}'" for day in days)
    base = f"SELECT date,act_symbol,open,high,low,close,volume FROM ohlcv AS OF '{a.revision}'"
    plan = []
    for start in range(0, 30, 15):
        symbols = tickers[start:start + 15]
        symbol_list = ",".join(f"'{s}'" for s in symbols)
        query = f"{base} WHERE date IN ({day_list}) AND act_symbol IN ({symbol_list}) LIMIT 450"
        plan.append((f"month-pilot-{start // 15 + 1}", symbols, query))
    representatives = ["AAPL", "IBM", "WMT"]
    joins = " UNION ALL ".join(f"{base} WHERE date='{day}' AND act_symbol='{symbol}'"
                               for day in days[:3] for symbol in representatives)
    plan.append(("monthly-union-small", representatives, joins))

    def run(item):
        name, symbols, query = item
        return name, dict(collect(a.output, name, query, timeout=25), symbols=symbols)

    receipts = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        for offset in range(0, len(plan), 2):
            batch = dict(pool.map(run, plan[offset:offset + 2]))
            receipts.update(batch)
            if any(row["http"] in {"403", "429"} for row in batch.values()):
                break
    (a.output / "month-universe-receipts.json").write_text(json.dumps(receipts, indent=2) + "\n")
    print({key: (row["status"], row["attempts"], row.get("rows")) for key, row in receipts.items()})
    return 0 if len(receipts) == len(plan) and all(row["status"] == "ok" for row in receipts.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
