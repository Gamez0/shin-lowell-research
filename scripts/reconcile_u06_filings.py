"""Cross-check as-filed SEC statement facts against cached companyfacts."""
import argparse
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from lxml import html

from scripts.audit_u06 import ROOT, digest, read_json, write_json

REVENUE = ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet")
EBIT = ("OperatingIncomeLoss",)
EPS = ("EarningsPerShareDiluted",)


def statement_facts(tree, concepts, unit):
    contexts, units = {}, {}
    for node in tree.xpath('//*[local-name()="xbrli:context"]'):
        if node.xpath('.//*[contains(name(),"explicitmember") or contains(name(),"typedmember")]'):
            continue
        start = node.xpath('.//*[contains(name(),"startdate")]/text()')
        end = node.xpath('.//*[contains(name(),"enddate")]/text()')
        if len(start) == len(end) == 1:
            contexts[node.get("id")] = (start[0], end[0])
    for node in tree.xpath('//*[local-name()="xbrli:unit"]'):
        measures = node.xpath('.//*[contains(name(),"measure")]/text()')
        units[node.get("id")] = [m.rsplit(":", 1)[-1] for m in measures]
    result = defaultdict(set)
    expected = ["USD", "shares"] if unit == "USD/shares" else ["USD"]
    for tag in concepts:
        for node in tree.xpath('//*[@name=$key]', key=f"us-gaap:{tag}"):
            period = contexts.get(node.get("contextref"))
            if not period or units.get(node.get("unitref")) != expected:
                continue
            if node.text_content().strip() in {"—", "–", "-"}:
                continue
            value = Decimal(node.text_content().strip().replace(",", ""))
            value = value.scaleb(int(node.get("scale", "0")))
            result[tag, *period].add(-value if node.get("sign") == "-" else value)
    return result


def comparable_periods(facts, concepts, end):
    for concept in concepts:
        current = [(start, values) for (tag, start, stop), values in facts.items()
                   if tag == concept and stop == end and len(values) == 1]
        if not current:
            continue
        start, values = max(current)
        previous = [(b, e, nums) for (tag, b, e), nums in facts.items() if tag == concept
                    and 350 <= (date.fromisoformat(end) - date.fromisoformat(e)).days <= 380
                    and 350 <= (date.fromisoformat(start) - date.fromisoformat(b)).days <= 380
                    and len(nums) == 1]
        if len(previous) == 1:
            prior_start, prior_end, prior = previous[0]
            return concept, start, end, next(iter(values)), prior_start, prior_end, next(iter(prior))
    return None


def check_filing(path, record):
    if digest(path) != record["sha256"]:
        raise ValueError(f"Original filing checksum mismatch for {record['ticker']}")
    accepted = datetime.fromisoformat(record["acceptanceDateTime"])
    cutoff = datetime.fromisoformat(record["cutoff"])
    if accepted.tzinfo is None or cutoff.tzinfo is None or accepted > cutoff:
        raise ValueError(f"Unavailable at point-in-time cutoff for {record['ticker']}")
    return html.parse(str(path))


def comparison(tree, tags, unit, period_end):
    row = comparable_periods(statement_facts(tree, tags, unit), tags, period_end)
    if not row:
        return None
    tag, start, end, current, prior_start, prior_end, prior = row
    return dict(tag=tag, unit=unit, start=start, end=end, current=str(current),
                prior_start=prior_start, prior_end=prior_end, prior=str(prior),
                yoy_pct=float(100 * (current / prior - 1)) if prior > 0 else None)


def companyfacts_file(cik):
    for dataset in ("u02", "u05"):
        path = ROOT / f"data/{dataset}/sec/{cik}/companyfacts.json"
        if path.exists():
            return path
    raise FileNotFoundError(f"Missing cached companyfacts {cik}")


def match_as_filed(path, accession, fact):
    records = read_json(path)["facts"]["us-gaap"].get(fact["tag"], {}).get("units", {}).get(fact["unit"], [])
    result = []
    for start, end, value in [(fact["start"], fact["end"], fact["current"]),
                              (fact["prior_start"], fact["prior_end"], fact["prior"])]:
        matches = {Decimal(str(r["val"])) for r in records if r["accn"] == accession
                   and r.get("start") == start and r["end"] == end}
        result.append(matches == {Decimal(value)})
    return all(result)


def reconcile(work):
    results, receipts = [], []
    source = work / "sources"
    for record in read_json(source / "sec-historical-receipts.json"):
        path = source / record["file"]
        tree = check_filing(path, record)
        cache = companyfacts_file(record["cik"])
        accepted = record["acceptanceDateTime"]
        source_ref = dict(accession=record["accessionNumber"], cik=record["cik"], ticker=record["ticker"],
                          report_date=record["reportDate"], accepted_at=accepted, cutoff=record["cutoff"],
                          url=record["url"], filing_sha256=record["sha256"], companyfacts_sha256=digest(cache))
        receipts.append(source_ref)
        values = {}
        for name, tags, unit in [("revenue", REVENUE, "USD"), ("ebit", EBIT, "USD"), ("eps", EPS, "USD/shares")]:
            item = comparison(tree, tags, unit, record["reportDate"])
            if item:
                item["same_accession_context_matches"] = match_as_filed(cache, record["accessionNumber"], item)
            values[name] = item
        results.append(dict(source=source_ref, metrics=values))
    write_json(work / "pit_input_manifest.json", receipts)
    write_json(work / "manual_reconciliation.json", results)
    print(f"Compared statement facts on {len(results)} issuer-cutoffs from {len({r['cik'] for r in receipts})} issuers")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=ROOT / "data/u06")
    reconcile(parser.parse_args().work)


if __name__ == "__main__":
    main()
