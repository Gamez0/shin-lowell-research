"""Offline U01 validation helper. Mechanical checks only; not membership certification."""
import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from pathlib import Path


def ticker(value):
    return str(value or "").strip().upper().replace(".", "-")


def cik(value):
    s = str(value or "").strip()
    if not s.isdigit() or not 0 < int(s) < 10**10:
        raise ValueError("invalid CIK")
    return s.zfill(10)


def read_csv(path, required):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f"Missing required columns: {required}")
        return list(reader)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalize(index, sec, spy):
    required = {"cik", "name", "ticker", "exchange"}
    fields = sec["fields"]
    if not required.issubset(fields):
        raise ValueError("SEC mapping schema mismatch")
    lookup = defaultdict(set)
    for row in sec["data"]:
        if len(row) != len(fields):
            raise ValueError("SEC row length mismatch")
        rec = dict(zip(fields, row))
        if ticker(rec["ticker"]):
            lookup[ticker(rec["ticker"])].add((cik(rec["cik"]), str(rec["exchange"])))
    output = []
    for row in index:
        symbol = ticker(row["ticker"])
        matches = lookup[symbol]
        status = "mapped"
        issuer, exchange = "", ""
        if not symbol or not row["company_name"].strip() or not row["sector"].strip():
            status = "missing_required"
        elif len(matches) != 1:
            status = "unmapped" if not matches else "ambiguous"
        else:
            issuer, exchange = next(iter(matches))
            if row.get("cik", "").strip():
                try:
                    if cik(row["cik"]) != issuer:
                        status = "cik_conflict"
                except ValueError:
                    status = "invalid_source_cik"
            if status == "mapped" and (not exchange or exchange == "None"):
                status = "missing_exchange"
        class_match = re.search(r"\bClass\s+([A-Z0-9]+)\b", row["company_name"], re.IGNORECASE)
        output.append({
            "ticker": symbol, "source_ticker": row["ticker"],
            "company_name": row["company_name"], "sector": row["sector"],
            "cik": issuer, "exchange": exchange, "mapping_status": status,
            "source_cik": row.get("cik", ""),
            "issuer_id": issuer if status == "mapped" else "",
            "security_id": f"{exchange}:{symbol}" if status == "mapped" else "",
            "share_class": class_match.group(1).upper() if class_match else "",
            "member_status": "index_member",
        })
    idx = Counter(r["ticker"] for r in output)
    holdings = Counter(ticker(r["ticker"]) for r in spy)
    mapped = [r for r in output if r["mapping_status"] == "mapped"]
    issuer_securities = defaultdict(list)
    for row in mapped:
        issuer_securities[row["issuer_id"]].append(row["ticker"])
    report = {"multi_security_issuers": {key: sorted(value) for key, value in
                                         sorted(issuer_securities.items()) if len(value) > 1},"index_rows": len(output), "unique_securities": len(idx)-int("" in idx),
              "mapped_rows": len(mapped), "mapped_issuers": len({r["cik"] for r in mapped}),
              "mapping_status_counts": dict(Counter(r["mapping_status"] for r in output)),
              "index_duplicates": sorted(k for k,v in idx.items() if v>1),
              "spy_duplicates": sorted(k for k,v in holdings.items() if v>1),
              "index_only": sorted(set(idx)-set(holdings)),
              "spy_only": sorted(set(holdings)-set(idx)),
              "spy_blank": "" in holdings}
    return output, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("index", "sec", "spy", "out"):
        p.add_argument("--"+name, required=True, type=Path)
    p.add_argument("--as-of", required=True, type=date.fromisoformat)
    p.add_argument("--spy-as-of", required=True, type=date.fromisoformat)
    p.add_argument("--expected-securities", required=True, type=int)
    p.add_argument("--expected-issuers", required=True, type=int)
    p.add_argument("--sources", type=Path, help="Local source provenance from prepare_universe.py")
    p.add_argument("--git-commit")
    p.add_argument("--config", type=Path)
    args = p.parse_args()
    if args.expected_securities <= 0 or args.expected_issuers <= 0:
        p.error("expected counts must be positive")
    if args.out.exists():
        p.error("output directory exists; use a new immutable run directory")
    raw = {key: sha256(getattr(args,key)) for key in ("index","sec","spy")}
    rows, report = normalize(read_csv(args.index, {"ticker","company_name","sector"}),
                             json.loads(args.sec.read_text(encoding="utf-8-sig")),
                             read_csv(args.spy, {"ticker"}))
    if raw != {key: sha256(getattr(args,key)) for key in raw}:
        raise RuntimeError("input changed during run")
    sources = json.loads(args.sources.read_text(encoding="utf-8")) if args.sources else {}
    if args.sources:
        if sources["input_sha256"] != {key: raw[key] for key in ("index", "spy")}:
            p.error("source provenance hashes do not match extracted inputs")
        if sources["spy"]["as_of"] != str(args.spy_as_of):
            p.error("SPY date disagrees with workbook date")
    ok = (args.as_of == args.spy_as_of and report["index_rows"] == args.expected_securities
          and report["unique_securities"] == args.expected_securities
          and report["mapped_rows"] == report["index_rows"]
          and report["mapped_issuers"] == args.expected_issuers
          and not any(report[k] for k in ("index_duplicates","spy_duplicates","index_only","spy_only","spy_blank")))
    manifest = dict(report, as_of=str(args.as_of), spy_as_of=str(args.spy_as_of),
                    expected_securities=args.expected_securities, expected_issuers=args.expected_issuers,
                    input_sha256=raw, mechanical_status="PASS" if ok else "PARTIAL",
                    research_status="PARTIAL", manual_source_review_required=True,
                    verified_at=datetime.now(timezone.utc).isoformat(),
                    git_commit=args.git_commit, config_sha256=sha256(args.config) if args.config else None,
                    source_provenance=sources)
    args.out.mkdir(parents=True, exist_ok=False)
    with (args.out/"universe.csv").open("w", encoding="utf-8", newline="") as f:
        fields = ["ticker", "source_ticker", "company_name", "sector", "cik", "exchange",
                  "mapping_status", "source_cik", "issuer_id", "security_id", "share_class",
                  "member_status"]
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    manifest["universe_sha256"] = sha256(args.out / "universe.csv")
    (args.out/"manifest.json").write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print(json.dumps(manifest,ensure_ascii=False))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
