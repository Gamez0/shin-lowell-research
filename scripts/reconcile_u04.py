"""Read the four independent issuer statements and reconcile actual pilot metrics."""
import argparse
from collections import Counter
import csv
from decimal import Decimal
from hashlib import sha256
import json
from math import isclose
from pathlib import Path

from lxml import html

from scripts.run_u04 import BASE, CONFIG_SHA, CUTOFF, save_json
from scripts.pilot_prices import REVISION, SNAPSHOT, checked_bytes

CFO = "NetCashProvidedByUsedInOperatingActivities"
PPE = "PaymentsToAcquirePropertyPlantAndEquipment"
PRODUCTIVE = "PaymentsToAcquireProductiveAssets"


def filing_fact(tree, concept, start, end):
    values = set()
    for node in tree.xpath('//*[@name=$name]', name=concept):
        context = tree.xpath('//*[@id=$ref]', ref=node.get("contextref"))
        if len(context) != 1:
            continue
        ctx = context[0]
        if ctx.xpath('.//*[contains(name(),"explicitmember") or contains(name(),"typedmember")]'):
            continue
        start_values = ctx.xpath('.//*[contains(name(),"startdate")]/text()')
        end_values = ctx.xpath('.//*[contains(name(),"enddate") or contains(name(),"instant")]/text()')
        if start_values != ([start] if start else []) or end_values != [end]:
            continue
        unit = tree.xpath('//*[@id=$ref]//*[contains(name(),"measure")]/text()', ref=node.get("unitref"))
        expected = ["shares"] if concept == "dei:EntityCommonStockSharesOutstanding" else ["iso4217:USD"]
        if [value.split(":")[-1] for value in unit] != [value.split(":")[-1] for value in expected]:
            continue
        sign = -1 if node.get("sign") == "-" else 1
        values.add(Decimal(node.text_content().strip().replace(",", "")) * 10**int(node.get("scale","0")) * sign)
    if len(values) != 1:
        raise ValueError(f"Ambiguous issuer original {concept} {start} {end}: {values}")
    return values.pop()


def original(path, accession):
    return html.parse(str(path)), dict(accession=accession, file=path.name, sha256=sha256(path.read_bytes()).hexdigest())


def manual_cases(root, work):
    close_store = root / f"dolt/{REVISION}-close"
    receipts = json.loads((close_store / "manifest.json").read_bytes())
    filing_dir = root / "followup/filings"
    p = work / "evidence"
    results = []
    periods = {
        "AAPL": (root / "filings/0000320193.html", "0000320193-26-000026",
                 ("2025-09-28","2026-09-26"), None, None, "2026-10-23", PPE, PPE),
        "WMT": (p / "WMT-annual.html", "0000104169-26-000055",
                ("2025-02-01","2026-01-31"), ("2026-02-01","2026-10-31"),
                ("2025-02-01","2025-10-31"), "2026-11-25", PPE, PPE),
        "AMZN": (p / "AMZN-annual.html", "0001018724-26-000004",
                 ("2025-01-01","2025-12-31"), ("2026-01-01","2026-09-30"),
                 ("2025-01-01","2025-09-30"), "2026-10-21", PRODUCTIVE, PRODUCTIVE),
    }
    quarterly = {s: acc for s,_,acc,_ in (r.split() for r in (filing_dir/"requests.tsv").read_text().splitlines())}
    for symbol,(path, accession, annual_period, recent, prior, share_day, annual_tag, quarter_tag) in periods.items():
        annual, source1 = original(path, accession)
        if recent:
            current, source2 = original(filing_dir / f"{symbol}.html", quarterly[symbol])
        else:
            current, source2 = annual, source1
        annual_cfo = filing_fact(annual, f"us-gaap:{CFO}", *annual_period)
        annual_capex = filing_fact(annual, f"us-gaap:{annual_tag}", *annual_period)
        cfo, capex = annual_cfo, annual_capex
        values = {"annual_cfo": annual_cfo, "annual_capex": annual_capex}
        if recent:
            ytd = {f"{label}_{kind}": filing_fact(current, f"us-gaap:{tag}", *window)
                   for kind,tag in (("cfo",CFO),("capex",quarter_tag))
                   for label,window in (("current",recent),("previous",prior))}
            cfo += ytd["current_cfo"] - ytd["previous_cfo"]
            capex += ytd["current_capex"] - ytd["previous_capex"]
            values.update(ytd)
        shares = filing_fact(current, "dei:EntityCommonStockSharesOutstanding", None, share_day)
        receipt = receipts[symbol]
        price = Decimal(str(json.loads(checked_bytes(close_store / receipt["file"],receipt["sha256"]))["rows"][0]["close"]))
        values.update(shares=shares, locked_close=price)
        results.append(dict(ticker=symbol, team="opportunity", metric="fcf_yield_pct",
                            calculation="100 × (annual CFO + ΔYTD CFO − annual CAPEX − ΔYTD CAPEX) / (locked close × cover shares)",
                            expected=float(100*(cfo-capex)/(price*shares)),
                            inputs={key: str(value) for key,value in values.items()},
                            sources=[source1, source2, dict(sha256=receipt["sha256"], revision=REVISION, end=SNAPSHOT)]))
    ibm_sources = [(p/"IBM-2024-exhibit.html","0000051143-25-000015",(62753,61860,60530)),
                   (root/"filings/ibm-annual-exhibit.html","0000051143-26-000010",(67535,62753,61860))]
    verified = []
    for path,acc,amounts in ibm_sources:
        tree, proof = original(path, acc)
        pattern = [f"{v:,}" for v in amounts]
        matching = []
        for row in tree.xpath("//tr[td]"):
            line = " ".join(row.text_content().split())
            positions = [line.find(v) for v in pattern]
            if line.startswith("Total revenue") and all(n >= 0 for n in positions) and positions == sorted(positions):
                matching.append(line)
        if not matching:
            raise ValueError("IBM audited exhibit table row unavailable")
        verified.append(dict(proof, statement_line=matching[0], values_in_USD_millions=list(amounts)))
    opening, closing = ibm_sources[0][2][-1], ibm_sources[1][2][0]
    results.append(dict(ticker="IBM", team="pioneer", metric="revenue_cagr_3y",
                        calculation="100 × ((reported FY2025 revenue / reported FY2022 revenue)^(1/3) − 1)",
                        expected=100*((closing/opening)**(1/3)-1), sources=verified))
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", default=Path("data/u02"), type=Path)
    p.add_argument("--work", default=Path("data/u04"), type=Path)
    a = p.parse_args()
    out = a.work / "pilot"
    rows = list(csv.DictReader((out/"metric_values.csv").open()))
    scores = list(csv.DictReader((out/"team_scores.csv").open()))
    ranks = list(csv.DictReader((out/"rankings.csv").open()))
    submissions = {(r["ticker"],r["team"]):r for r in scores}
    lookup = {(r["ticker"],r["team"],r["metric"]):r for r in rows}
    if len(rows) != 570 or len(lookup) != 570 or len(scores) != 90 or len(submissions) != 90:
        raise ValueError("Pilot output dimensions changed")
    eligible = {k for k,r in submissions.items() if r["rank_eligible"] == "True"}
    if len(ranks) != len(eligible) or {(r["ticker"],r["team"]) for r in ranks} != eligible:
        raise ValueError("Rankings differ from eligible scores")
    if any(float(submissions[k]["coverage"]) < .8 for k in eligible):
        raise ValueError("Coverage-ineligible result ranked")
    cases = manual_cases(a.data, a.work)
    for case in cases:
        r = lookup[(case["ticker"],case["team"],case["metric"])]
        case["actual"] = float(r["value"]) if r["status"] == "ok" else None
        case["match"] = case["actual"] is not None and isclose(case["expected"],case["actual"],rel_tol=1e-9,abs_tol=1e-8)
    audits = json.loads((out/"corporate_actions_audit.json").read_bytes())
    expected_checks = {
        "AAPL_WMT_AMZN_IBM_manual": all(c["match"] for c in cases),
        "Alphabet_all_classes": ("value" not in audits["GOOGL"]["issuer_cap"]
                                 and audits["GOOGL"]["multi_class"]["status"] == "verified_classes_unpriceable"),
        "AMZN_GOOGL_split_once": (len(audits["AMZN"]["approved_splits"]) == len(audits["GOOGL"]["approved_splits"]) == 1
                                  and len(audits["AMZN"]["suppressed_split_rows"]) == len(audits["GOOGL"]["suppressed_split_rows"]) == 1),
        "META_transition_gap": audits["META"]["missing_sessions"] == ["2022-06-09","2022-06-10"],
        "JPM_PGR_PLD_MRNA_separate": all((s,t) not in eligible for s in ("JPM","PGR","PLD","MRNA")
                                        for t in ("pioneer","opportunity","compound")),
        "MU_XOM_normalized_pe_pending": all(lookup[(s,"opportunity","normalized_pe")]["status"]=="missing"
                                            for s in ("MU","XOM")),
        "SN_prelisting_gap": bool(audits["SN"]["missing_sessions"])
                             and lookup[("SN","opportunity","pe_historical_discount_pct")]["reason"]=="incomplete_five_year_prices",
        "missing_values_not_zero": all(r["value"] == "" for r in rows if r["status"]!="ok"),
        "provenance_cutoff": all(r["valuation_cutoff"] == CUTOFF for r in rows),
    }
    save_json(out/"manual_reconciliation.json", dict(cases=cases, checks=expected_checks))
    files = ("metric_values.csv", "team_scores.csv", "rankings.csv", "coverage_report.json",
             "corporate_actions_audit.json", "manual_reconciliation.json", "price_layers.csv")
    hashes = {name:sha256((out/name).read_bytes()).hexdigest() for name in files}
    manifest = dict(status="PASS" if all(expected_checks.values()) else "PARTIAL",
                    formula_version="0.1.0", config_sha256=CONFIG_SHA, base=BASE, revision=REVISION,
                    cutoff=CUTOFF, hashes=hashes, metric_rows=len(rows), team_rows=len(scores),
                    ranked_by_team=dict(Counter(r["team"] for r in ranks)),
                    u03_gate_sha256=sha256((a.work/"u03_gate.json").read_bytes()).hexdigest(),
                    validation="self_recalculation_separate_from_engine", checks=expected_checks)
    save_json(out/"manifest.json", manifest)
    back = json.loads((out/"manifest.json").read_bytes())
    for name,digest in back["hashes"].items():
        checked_bytes(out/name,digest)
    print(json.dumps(dict(status=manifest["status"], ranked=len(ranks), checks=expected_checks), sort_keys=True))
    return 0 if manifest["status"]=="PASS" else 2


if __name__=="__main__":
    raise SystemExit(main())
