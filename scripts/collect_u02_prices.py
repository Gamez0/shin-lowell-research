"""Collect pinned, public DoltHub price and corporate-action evidence locally."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess


def collect(root, name, query):
    url = f"https://www.dolthub.com/api/v1alpha1/post-no-preference/stocks/master"
    path = root / (name + ".json")
    pending = path.with_suffix(".tmp")
    receipt = {"query": query, "url": url, "file": path.name,
               "retrieved_at": datetime.now(timezone.utc).isoformat()}
    for _ in range(2):
        response = subprocess.run(
            ["curl", "-fsSLG", "--max-time", "45", "--data-urlencode", f"q={query}",
             "-o", str(pending), "-w", "%{http_code}", url], capture_output=True, text=True)
        receipt.update(http=response.stdout, exit=response.returncode)
        if response.returncode == 0:
            try:
                data = json.loads(pending.read_bytes())
                if data["query_execution_status"] != "Success" or data["commit_ref"] != "master":
                    raise ValueError("Query failed or revision mismatch")
            except (KeyError, ValueError):
                receipt["status"] = "invalid_response"
                return receipt
            pending.replace(path)
            receipt.update(status="ok", rows=len(data["rows"]), sha256=sha256(path.read_bytes()).hexdigest())
            return receipt
        if response.stdout in {"403", "429"}:
            break
    receipt["status"] = "download_error"
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/u02"))
    parser.add_argument("--revision", required=True)
    parser.add_argument("--close-only", action="store_true", help="Collect only snapshot-session rows")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-v]{32}", args.revision):
        parser.error("a pinned Dolt commit hash is required")
    sample = json.loads((args.data / "sample.json").read_text())
    symbols = [row["ticker"] for row in sample]
    if any(not re.fullmatch(r"[A-Z0-9]+", symbol) for symbol in symbols):
        parser.error("the pilot requires unambiguous provider symbols")
    label = "-close" if args.close_only else "-history"
    root = args.data / "dolt" / (args.revision + label)
    root.mkdir(parents=True, exist_ok=False)
    pinned = f"AS OF '{args.revision}'"
    dates = "date BETWEEN '2021-12-01' AND '2026-12-09'"
    prices = "date = '2026-12-09' LIMIT 1" if args.close_only else f"{dates} ORDER BY date DESC LIMIT 1400"
    queries = [
        (symbol, f"SELECT * FROM ohlcv {pinned} WHERE act_symbol='{symbol}' AND {prices}")
        for symbol in symbols
    ]
    filters = ",".join(f"'{symbol}'" for symbol in symbols)
    if not args.close_only:
        queries.extend((table, f"SELECT * FROM {table} {pinned} WHERE act_symbol IN ({filters}) AND {dates} ORDER BY act_symbol,date LIMIT 1400")
                   for table in ("split", "dividend"))
    queries.insert(0, ("license", f"SELECT * FROM dolt_docs {pinned} WHERE doc_name='LICENSE.md'"))
    receipts = {}
    # Confirm the license exists at the same revision before requesting price rows.
    name, query = queries.pop(0)
    license_receipt = collect(root, name, query)
    receipts[name] = license_receipt
    manifest = root / "manifest.json"
    manifest.write_text(json.dumps(receipts, indent=2) + "\n")
    license_text = ""
    if license_receipt["status"] == "ok" and license_receipt["rows"] == 1:
        license_text = json.loads((root / "license.json").read_text())["rows"][0]["doc_text"]
    if not license_text.startswith("Attribution-ShareAlike 4.0 International"):
        raise SystemExit("Expected published CC BY-SA 4.0 license not found at pinned revision")
    with ThreadPoolExecutor(max_workers=3) as pool:
        for start in range(0, len(queries), 3):
            batch = queries[start:start + 3]
            results = list(pool.map(lambda x: collect(root, *x), batch))
            for (name, _), receipt in zip(batch, results):
                receipts[name] = receipt
            pending = manifest.with_suffix(".tmp")
            pending.write_text(json.dumps(receipts, indent=2) + "\n")
            pending.replace(manifest)
            if all(row["status"] != "ok" for row in results) or any(
                row.get("http") in {"403", "429"} for row in results
            ):
                for name, query in queries[start + len(batch):]:
                    receipts[name] = {"status": "skipped_after_provider_errors", "query": query}
                break
    manifest.write_text(json.dumps(receipts, indent=2) + "\n")
    print({key: (row["status"], row.get("rows")) for key, row in receipts.items()})
    return 0 if all(row["status"] == "ok" for row in receipts.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
