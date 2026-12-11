"""Collect pinned, public DoltHub price and corporate-action evidence locally."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import time


def collect(root, name, query, timeout=45):
    url = f"https://www.dolthub.com/api/v1alpha1/post-no-preference/stocks/master"
    path = root / (name + ".json")
    pending = path.with_suffix(".tmp")
    receipt = {"query": query, "url": url, "file": path.name,
               "retrieved_at": datetime.now(timezone.utc).isoformat()}
    receipt["attempts"] = []
    for attempt in range(2):
        response = subprocess.run(
            ["curl", "-fsSLG", "--max-time", str(timeout), "--data-urlencode", f"q={query}",
             "-o", str(pending), "-w", "%{http_code}", url], capture_output=True, text=True)
        receipt.update(http=response.stdout, exit=response.returncode)
        receipt["attempts"].append({"http": response.stdout, "exit": response.returncode})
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
        if attempt == 0:
            time.sleep(1)
    receipt["status"] = "download_error"
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/u02"))
    parser.add_argument("--revision", required=True)
    parser.add_argument("--close-only", action="store_true", help="Collect only snapshot-session rows")
    parser.add_argument("--resume", action="store_true", help="Reuse verified responses from this run")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-v]{32}", args.revision):
        parser.error("a pinned Dolt commit hash is required")
    sample = json.loads((args.data / "sample.json").read_text())
    symbols = [row["ticker"] for row in sample]
    if any(not re.fullmatch(r"[A-Z0-9]+", symbol) for symbol in symbols):
        parser.error("the pilot requires unambiguous provider symbols")
    label = "-close" if args.close_only else "-history"
    root = args.data / "dolt" / (args.revision + label)
    root.mkdir(parents=True, exist_ok=args.resume)
    pinned = f"AS OF '{args.revision}'"
    dates = "date BETWEEN '2021-12-01' AND '2026-12-09'"
    prices = "date = '2026-12-09' LIMIT 1" if args.close_only else f"{dates} ORDER BY date DESC LIMIT 1400"
    queries = [
        (symbol, f"SELECT * FROM ohlcv {pinned} WHERE act_symbol='{symbol}' AND {prices}")
        for symbol in symbols
    ]
    queries.insert(0, ("license", f"SELECT * FROM dolt_docs {pinned} WHERE doc_name='LICENSE.md'"))
    manifest = root / "manifest.json"
    receipts = json.loads(manifest.read_text()) if args.resume and manifest.exists() else {}

    def query_or_cached(item):
        name, query = item
        prior = receipts.get(name, {})
        path = root / (name + ".json")
        if (prior.get("status") == "ok" and prior.get("query") == query and path.exists()
                and sha256(path.read_bytes()).hexdigest() == prior.get("sha256")):
            return prior
        return collect(root, name, query)

    # Confirm the license exists at the same revision before requesting price rows.
    license_receipt = query_or_cached(queries.pop(0))
    receipts["license"] = license_receipt
    manifest.write_text(json.dumps(receipts, indent=2) + "\n")
    license_text = ""
    if license_receipt["status"] == "ok" and license_receipt["rows"] == 1:
        license_text = json.loads((root / "license.json").read_text())["rows"][0]["doc_text"]
    if not license_text.startswith("Attribution-ShareAlike 4.0 International"):
        raise SystemExit("Expected published CC BY-SA 4.0 license not found at pinned revision")
    if not args.close_only:
        filters = ",".join(f"'{symbol}'" for symbol in symbols)
        for table in ("split", "dividend"):
            schema_name = table + "_schema"
            schema = query_or_cached((schema_name, f"SELECT * FROM {table} {pinned} LIMIT 0"))
            receipts[schema_name] = schema
            if schema["status"] != "ok":
                receipts[table] = {"status": "schema_unavailable"}
                continue
            fields = {col["columnName"] for col in
                      json.loads((root / schema["file"]).read_text())["schema"]}
            day = next((field for field in ("ex_date", "date", "effective_date") if field in fields), None)
            if day is None or "act_symbol" not in fields:
                receipts[table] = {"status": "unsupported_schema"}
                continue
            queries.append((table, f"SELECT * FROM {table} {pinned} WHERE act_symbol IN ({filters}) "
                            f"AND {day} BETWEEN '2021-12-01' AND '2026-12-09' "
                            f"ORDER BY act_symbol,{day} LIMIT 1400"))
    with ThreadPoolExecutor(max_workers=3) as pool:
        for start in range(0, len(queries), 3):
            batch = queries[start:start + 3]
            results = list(pool.map(query_or_cached, batch))
            for (name, _), receipt in zip(batch, results):
                receipts[name] = receipt
            pending = manifest.with_suffix(".tmp")
            pending.write_text(json.dumps(receipts, indent=2) + "\n")
            pending.replace(manifest)
            if all(row["status"] != "ok" for row in results) or any(
                row.get("http") in {"403", "429"} for row in results
            ):
                for name, query in queries[start + len(batch):]:
                    if receipts.get(name, {}).get("status") != "ok":
                        receipts[name] = {"status": "skipped_after_provider_errors", "query": query}
                break
    manifest.write_text(json.dumps(receipts, indent=2) + "\n")
    print({key: (row["status"], row.get("rows")) for key, row in receipts.items()})
    return 0 if all(row["status"] == "ok" for row in receipts.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
