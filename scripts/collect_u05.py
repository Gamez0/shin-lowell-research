"""Register the fixed U05 expansion and collect source receipts in bounded stages."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from threading import Event, Lock
import time

from scripts.collect_u02_sec import response_hash
from scripts.pilot_prices import checked_bytes
from scripts.run_u04 import SAMPLE_SHA, SEC_SHA, UNIVERSE_SHA, save_json

NEW = ("MSFT", "NVDA", "NFLX", "T", "FOX", "NWS", "TSLA", "COST", "KO", "SLB", "WFC",
       "BRK-B", "CBOE", "ABT", "PFE", "UPS", "DE", "ECL", "O", "CEG")
RESOURCES = {"submissions": "submissions", "companyfacts": "api/xbrl/companyfacts"}


def register(universe, pilot):
    by_symbol = {row["ticker"]: row for row in universe}
    extra = [by_symbol[symbol] for symbol in NEW]
    ordered = [*pilot, *extra]
    seen = {row["issuer_id"] for row in ordered}
    if len(ordered) != 50 or len(seen) != 50:
        raise ValueError("Registered extension must be exactly 50 unique issuers")
    for row in sorted(universe, key=lambda r: (r["issuer_id"], r["ticker"])):
        if row["issuer_id"] not in seen:
            ordered.append(row)
            seen.add(row["issuer_id"])
    if len(ordered) != 500 or len(by_symbol) != 503:
        raise ValueError("Frozen universe count mismatch")
    return ordered


class SECClient:
    def __init__(self, identity):
        self.identity = identity
        self.lock = Lock()
        self.stopped = Event()
        self.last = 0

    def fetch(self, url, path):
        attempts = []
        pending = path.with_suffix(".tmp")
        for num in range(2):
            with self.lock:
                if self.stopped.is_set():
                    return {"status": "skipped_after_access_limit", "attempts": attempts}
                time.sleep(max(0, .24 - (time.monotonic() - self.last)))
                if self.stopped.is_set():
                    return {"status": "skipped_after_access_limit", "attempts": attempts}
                # Stamp the start immediately after spawning, with all retries using this same limiter.
                process = subprocess.Popen(["curl", "-fsSL", "--max-time", "24", "--write-out", "%{http_code}",
                                            "--user-agent", self.identity, "-o", str(pending), url],
                                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                self.last = time.monotonic()
            with process:
                code, _err = process.communicate()
            if code in ("403", "429"):
                self.stopped.set()
            attempts.append(dict(http=code, exit=process.returncode))
            if code in ("403", "429"):
                return {"status": "access_limit", "attempts": attempts}
            if code == "200" and process.returncode == 0:
                digest = response_hash(pending)
                pending.replace(path)
                return {"status": "ok", "sha256": digest, "attempts": attempts}
            if num == 0:
                time.sleep(1)
        return {"status": "download_error", "attempts": attempts}


def atomic_json(path, contents):
    pending = path.with_suffix(".tmp")
    save_json(pending, contents)
    pending.replace(path)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--limit", type=int, choices=(30, 50, 100, 500), required=True)
    p.add_argument("--work", type=Path, default=Path("data/u05"))
    p.add_argument("--register-only", action="store_true")
    args = p.parse_args()
    root, base = args.work, Path("data/u02")
    root.mkdir(parents=True, exist_ok=True)
    snap = Path("data/u01/2026-12-09/universe.csv")
    plan = register(list(csv.DictReader(checked_bytes(snap, UNIVERSE_SHA).decode().splitlines())),
                    json.loads(checked_bytes(base / "sample.json", SAMPLE_SHA)))
    path = root / "issuer_plan.json"
    if path.is_file() and json.loads(path.read_bytes()) != plan:
        raise ValueError("Previously registered plan differs")
    atomic_json(path, plan)
    if args.register_only:
        print("registered", len(plan), "first phase", [r["ticker"] for r in plan[30:50]])
        return 0
    identity = os.environ.get("SEC_USER_AGENT")
    if not identity:
        p.error("SEC_USER_AGENT must identify operator and contact")
    manifest = root / "collection_manifest.json"
    cached = json.loads(manifest.read_bytes()) if manifest.exists() else []
    receipts = {(r["cik"],r["resource"]):r for r in cached}
    for row in json.loads(checked_bytes(base / "sec-manifest.json", SEC_SHA)):
        receipts[row["cik"], row["resource"]] = {**row, "source_cache": "u02"}
    client = SECClient(identity)

    def collect(task):
        row, kind = task
        cik = row["issuer_id"]
        prior = receipts.get((cik,kind), {})
        src = base if prior.get("source_cache") == "u02" else root
        path = src / "sec" / cik / f"{kind}.json"
        if prior.get("status") in ("ok", "cached"):
            checked_bytes(path, prior["sha256"])
            return prior
        path.parent.mkdir(exist_ok=True, parents=True)
        url = f"https://data.sec.gov/{RESOURCES[kind]}/CIK{cik}.json"
        result = client.fetch(url, path)
        return dict(result, ticker=row["ticker"], cik=cik, resource=kind, url=url,
                    retrieved_at=datetime.now(timezone.utc).isoformat())

    checkpoints = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        starts = [(0,30),(30,50),(50,100),*((i,i+50) for i in range(100,500,50))]
        for begin,end in starts:
            if end > args.limit:
                break
            tasks = [(row,kind) for row in plan[begin:end] for kind in RESOURCES]
            for receipt in pool.map(collect, tasks):
                receipts[receipt["cik"], receipt["resource"]] = receipt
                atomic_json(manifest, [receipts[k] for k in sorted(receipts)])
            target = [row["issuer_id"] for row in plan[:end]]
            done = [cik for cik in target if all(receipts.get((cik,k), {}).get("status") in ("ok","cached")
                                               for k in RESOURCES)]
            missing = [cik for cik in target if cik not in done]
            checkpoints[str(end)] = dict(completed_cik=done, incomplete_cik=missing,
                                         failure_reasons={cik:{k:receipts.get((cik,k),{}).get("status","not_collected")
                                                               for k in RESOURCES} for cik in missing},
                                         resume=f"python -m scripts.collect_u05 --limit {args.limit}")
            atomic_json(root / "collection_checkpoints.json", checkpoints)
            print(end, len(done), len(missing), flush=True)
            if client.stopped.is_set():
                break
    return 0 if str(args.limit) in checkpoints and not checkpoints[str(args.limit)]["incomplete_cik"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
