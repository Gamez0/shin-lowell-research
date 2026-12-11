"""Lock a provisional pilot sample using dated membership and pre-pilot fund weights."""
import argparse
import csv
from collections import Counter
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import re

from lxml import etree

from scripts.audit_u06 import ROOT, digest, read_json, write_json

BASE_DAY = "2021-12-31"
SPY_BASE = "spy-0001752724-21-258706.xml"
CASES = {
    "AAPL": "split, dividend and PIT PER regression",
    "WMT": "split, dividend and PIT EPS",
    "GOOGL": "listed share classes and duplicate split feed",
    "FB": "in-window ticker change and later ticker reuse",
    "TWTR": "non-survivor, cash acquisition",
    "ATVI": "non-survivor, cash acquisition",
    "SIVB": "non-survivor, trading halt and bankruptcy",
    "GE": "parent with spin-off",
    "DRE": "non-survivor, stock exchange merger",
    "IBM": "independent issuer-statement reconciliation",
    "AMZN": "independent issuer-statement reconciliation",
    "MSFT": "independent issuer-statement reconciliation",
}


def issuer_name(value):
    terms = re.findall("[a-z0-9]+", value.lower())
    while terms and terms[-1] in {"inc", "incorporated", "corp", "corporation", "co", "company",
                                 "plc", "ltd", "limited", "lp", "holdings", "group"}:
        terms.pop()
    return "".join(terms)


def fund_positions(path):
    tree = etree.parse(str(path), etree.XMLParser(resolve_entities=False, no_network=True))
    def text(node, name):
        return node.findtext("{*}" + name)

    for node in tree.findall(".//{*}invstOrSec"):
        if text(node, "assetCat") == "EC" and text(node, "payoffProfile") == "Long":
            yield dict(name=text(node, "name"), cusip=text(node, "cusip"),
                       weight_pct=Decimal(text(node, "pctVal")))


def register(universe, source):
    with universe.open(newline="") as handle:
        members = {r["ticker"]: r for r in csv.DictReader(handle) if r["cutoff"].startswith(BASE_DAY)}
    if not set(CASES) <= set(members):
        raise ValueError("At least one reserved issuer lacks the pre-pilot snapshot observation")
    fund_weights = {}
    for row in fund_positions(source):
        key = issuer_name(row["name"])
        fund_weights.setdefault(key, []).append(row["weight_pct"])
    name_counts = Counter(issuer_name(row["security_name"]) for row in members.values())
    cohort = {}
    for row in sorted(members.values(), key=lambda r: r["ticker"]):
        key = issuer_name(row["security_name"])
        weight = fund_weights.get(key, [])
        if name_counts[key] == 1 and len(weight) == 1:
            cohort.setdefault(row["issuer_cik"], (row, weight[0]))
    ordered = sorted(cohort.values(), key=lambda item: (item[1], item[0]["issuer_cik"]))
    tier = {r["issuer_cik"]: n * 3 // len(ordered) for n, (r, _) in enumerate(ordered)}
    picked = {}
    def add(row, selection):
        cik = row["issuer_cik"]
        picked[cik] = dict(issuer_cik=cik, historical_ticker=row["ticker"], sector=row["sector"],
                           selection=selection, fund_weight_tercile=tier.get(cik))
    for ticker, reason in CASES.items():
        add(members[ticker], reason)
    # Rotate through fund-weight tiers before filling extra seats while favoring
    # sectors with the fewest representatives. Tie breaks are fixed and input-only.
    pool = sorted(ordered, key=lambda item: sha256(("u06-pilot-v1:" + item[0]["issuer_cik"]).encode()).hexdigest())
    sectors = Counter(row["sector"] for row in picked.values())
    for step in range(30 - len(picked)):
        eligible = [row for row, _ in pool if row["issuer_cik"] not in picked and tier[row["issuer_cik"]] == step % 3]
        row = min(eligible, key=lambda candidate: sectors[candidate["sector"]])
        add(row, "sector balance and pre-pilot fund weight")
        sectors[row["sector"]] += 1
    if len(picked) != 30 or len(sectors) != 11:
        raise ValueError("Registered sample did not meet issuer and sector counts")
    return dict(status="registered_provisional_until_membership_gate", first_snapshot=BASE_DAY,
                holdings_report_date="2021-09-30", holdings_filing_date="2021-11-26",
                holdings_accession="0001752724-21-258706",
                holdings_sha256=digest(source), universe_sha256=digest(universe),
                fund_size_proxy="SPY holding weight, one-to-one normalized issuer name; three tiers among matched issuers",
                fund_weight_match_count=len(cohort), sectors=dict(sectors), issuers=list(picked.values()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=ROOT / "data/u06")
    args = parser.parse_args()
    path = args.work / "pilot_sample.json"
    record = register(args.work / "historical_universe.csv", args.work / "sources" / SPY_BASE)
    if path.exists() and read_json(path) != record:
        parser.exit(1, "Existing pilot registration differs. Review input changes before proceeding.\n")
    write_json(path, record)
    print("Registered 30 provisional historical pilot issuers across 11 sectors")


if __name__ == "__main__":
    main()
