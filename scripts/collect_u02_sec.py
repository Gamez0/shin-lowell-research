"""Manually collect SEC submissions and companyfacts for the preregistered pilot."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import time


def select_sample(spec, universe):
    sectors = spec.split("| GICS 섹터")[1].split("| 추가 검증 유형")[0]
    pairs = re.findall(r"^\| ([\w ]+) \| ([A-Z]+), ([A-Z]+) \|$", sectors, re.M)
    special = re.findall(r"^\| ([^ |].*?) \| ([A-Z]+) \|$", spec, re.M)
    if len(pairs) != 11 or len({sector for sector, *_ in pairs}) != 11 or len(special) != 8:
        raise ValueError("Sample spec must contain 11 distinct sectors and eight special picks")
    samples = []
    for sector, *symbols in pairs:
        for symbol in symbols:
            row = universe[symbol]
            if row["sector"] != sector:
                raise ValueError(f"Sector mismatch for {symbol}")
            samples.append(dict(row, stratum="sector"))
    samples.extend(dict(universe[symbol], stratum=group) for group, symbol in special)
    if len({row["issuer_id"] for row in samples}) != 30:
        raise ValueError("Sample must contain 30 distinct issuer CIKs")
    if not all(re.fullmatch(r"\d{10}", row["issuer_id"]) for row in samples):
        raise ValueError("Invalid issuer CIK")
    return samples


def response_hash(path):
    body = path.read_bytes()
    if int(json.loads(body)["cik"]) != int(path.parent.name):
        raise ValueError("CIK mismatch")
    return sha256(body).hexdigest()


def fetch(url, path, identity):
    pending = path.with_suffix(".tmp")
    for attempt in range(2):
        result = subprocess.run(
            ["curl", "-fsSL", "--max-time", "18", "--write-out", "%{http_code}",
             "--user-agent", identity, "-o", str(pending), url],
            capture_output=True, text=True,
        )
        code = result.stdout
        time.sleep(0.26)
        response = {"http": code, "exit": result.returncode}
        if code in ("403", "429"):
            return dict(response, status="access_limit")
        if result.returncode == 0 and code == "200":
            try:
                digest = response_hash(pending)
            except (ValueError, KeyError, TypeError):
                return dict(response, status="invalid_response")
            pending.replace(path)
            return dict(response, status="ok", sha256=digest)
        if attempt == 0:
            time.sleep(1)
    return dict(response, status="download_error")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/u02"))
    parser.add_argument("--universe", type=Path, default=Path("data/u01/2026-12-09/universe.csv"))
    args = parser.parse_args()
    identity = os.environ.get("SEC_USER_AGENT", "")
    if not identity:
        parser.error("SEC_USER_AGENT must identify the operator and their contact")
    spec = Path("docs/U02.md").read_text(encoding="utf-8").split("## 실행 결과")[0]
    with args.universe.open(encoding="utf-8", newline="") as handle:
        samples = select_sample(spec, {row["ticker"]: row for row in csv.DictReader(handle)})
    root = args.data
    root.mkdir(parents=True, exist_ok=True)
    (root / "sample.json").write_text(json.dumps(samples, indent=2, ensure_ascii=False) + "\n",
                                     encoding="utf-8")
    manifest_path = root / "sec-manifest.json"
    previous = json.loads(manifest_path.read_text()) if manifest_path.exists() else []
    receipts = {(row["cik"], row["resource"]): row for row in previous}
    manifest = []
    blocked = False
    for sample in samples:
        cik = sample["issuer_id"]
        folder = root / "sec" / cik
        folder.mkdir(parents=True, exist_ok=True)
        for resource, route in [("submissions", "submissions"), ("companyfacts", "api/xbrl/companyfacts")]:
            path = folder / (resource + ".json")
            url = f"https://data.sec.gov/{route}/CIK{cik}.json"
            prior = receipts.get((cik, resource), {})
            if path.exists() and response_hash(path) == prior.get("sha256"):
                manifest.append(prior)
                continue
            if blocked:
                result = {"status": "skipped_after_access_limit"}
            else:
                result = fetch(url, path, identity)
                blocked = result["status"] == "access_limit"
            manifest.append(dict(ticker=sample["ticker"], cik=cik, resource=resource, url=url,
                                 retrieved_at=datetime.now(timezone.utc).isoformat(), **result))
    pending = manifest_path.with_suffix(".tmp")
    pending.write_text(json.dumps(manifest, indent=2) + "\n")
    pending.replace(manifest_path)
    counts = Counter(row["status"] for row in manifest)
    print(counts)
    return 0 if counts["ok"] == 60 else 2


if __name__ == "__main__":
    raise SystemExit(main())
