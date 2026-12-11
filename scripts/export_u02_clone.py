"""Export a local Dolt clone at the fixed provider commit without updating the clone."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dolt", type=Path, required=True)
    p.add_argument("--clone", type=Path, required=True)
    p.add_argument("--revision", required=True)
    p.add_argument("--data", type=Path, default=Path("data/u02"))
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--events-only", action="store_true")
    a = p.parse_args()
    if not re.fullmatch(r"[0-9a-v]{32}", a.revision):
        p.error("Expected pinned Dolt revision")
    sample_path = a.data / "sample.json"
    sample_body = sample_path.read_bytes()
    symbols = [r["ticker"] for r in json.loads(sample_body)]
    if len(set(symbols)) != 30 or any(not re.fullmatch(r"[A-Z0-9]+", symbol) for symbol in symbols):
        p.error("Expected 30 fixed sample symbols")
    a.output.mkdir(exist_ok=True, parents=True)
    in_list = ",".join(f"'{s}'" for s in symbols)
    pinned = f"AS OF '{a.revision}'"
    columns = "date,act_symbol,open,high,low,close,volume"
    prices = f"SELECT {columns} FROM ohlcv {pinned}"
    windows = ("((date BETWEEN '2022-10-20' AND '2022-11-04' AND act_symbol='TWTR') "
               "OR (date BETWEEN '2023-10-06' AND '2023-10-20' AND act_symbol='ATVI'))")
    delist_scope = windows if a.events_only else "act_symbol IN ('TWTR','ATVI')"
    queries = {
        "revision.csv": "SELECT HASHOF('master') AS clone_head",
        "history.csv": f"{prices} WHERE date BETWEEN '2021-12-09' AND '2026-12-09' "
                       f"AND act_symbol IN ({in_list}) ORDER BY date,act_symbol",
        "transition.csv": f"{prices} WHERE date BETWEEN '2022-06-06' AND '2022-06-13' "
                          "AND act_symbol IN ('META','FB') ORDER BY date,act_symbol",
        "delist-window.csv": f"{prices} WHERE {windows} ORDER BY date,act_symbol",
        "delist-last.csv": f"SELECT act_symbol, MAX(date) AS last_date, COUNT(*) AS observations "
                          f"FROM ohlcv {pinned} WHERE {delist_scope} GROUP BY act_symbol",
        "symbols.csv": f"SELECT * FROM symbol {pinned} WHERE act_symbol IN ('TWTR','ATVI','FB','META')",
    }
    if a.events_only:
        del queries["history.csv"]
    receipts = {"revision": a.revision, "sample_sha256": sha256(sample_body).hexdigest(), "exports": {}}
    for name, query in queries.items():
        result = subprocess.run([str(a.dolt.resolve()), "sql", "-r", "csv", "-q", query],
                                cwd=a.clone, capture_output=True, timeout=300)
        receipt = {"query": query, "exit": result.returncode}
        if result.returncode == 0:
            path = a.output / name
            path.write_bytes(result.stdout)
            receipt.update(sha256=sha256(result.stdout).hexdigest(), bytes=len(result.stdout))
        else:
            (a.output / (name + ".error")).write_bytes(result.stderr)
        receipts["exports"][name] = receipt
        (a.output / "exports.json").write_text(json.dumps(receipts, indent=2) + "\n")
        print(name, receipt["exit"], receipt.get("bytes"), flush=True)
    return 0 if all(row["exit"] == 0 for row in receipts["exports"].values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
