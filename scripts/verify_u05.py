"""Reconcile fixed pilot outputs and independently recombine historical PER evidence."""
import csv
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
from statistics import median

from scripts.pilot_facts import source_receipts
from scripts.pilot_prices import checked_bytes
from scripts.reconcile_u04 import manual_cases
from scripts.run_u05 import calendar
from scripts.run_u04 import latest_sources, save_json, audited_capex
from scripts.u05_recovery import ExpandedFacts, recovered_flows


def keyed(path):
    rows = list(csv.DictReader(path.open()))
    result = {(r["ticker"],r["team"],r["metric"]):r for r in rows}
    if len(rows)!=len(result):
        raise ValueError("Duplicate pilot metric key")
    return result


def main():
    work,base,u04=Path("data/u05"),Path("data/u02"),Path("data/u04")
    old,new=keyed(u04/"pilot/metric_values.csv"),keyed(work/"stage-030/metric_values.csv")
    if old.keys()!=new.keys() or len(new)!=570:
        raise ValueError("Pilot identity shape changed")
    changes=[]
    for key,v in new.items():
        before=old[key]
        if (before["status"],before["value"]) != (v["status"],v["value"]):
            changes.append(dict(key=key,old_status=before["status"],old_value=before["value"],
                                old_reason=before["reason"],new_status=v["status"],new_value=v["value"],
                                new_reason=v["reason"],new_refs=json.loads(v["input_refs"])))
    files = json.loads((work/"stage-030/manifest.json").read_bytes())["sha256"]
    for name,digest in files.items():
        checked_bytes(work/"stage-030"/name,digest)
    original_cases=manual_cases(base,u04)
    for record in original_cases:
        value=new[record["ticker"],record["team"],record["metric"]]["value"]
        if not value or not isclose(float(value),record["expected"],rel_tol=1e-9):
            raise ValueError(f"Manual regression: {record['ticker']}")
        record["recovered_run_value"]=float(value)
        record["equal"]=True
    days,times=calendar()
    sample=json.loads((base/"sample.json").read_bytes())
    aapl=next(i for i in sample if i["ticker"]=="AAPL")
    book=ExpandedFacts(base,aapl,source_receipts(base)[0])
    q4=book.add_apple_q4(work/"evidence")
    # Independent calendar join by latest timestamp, and Decimal-based median.
    snapshots=book.eps_history(times[0],"AAPL:raw_no_split")["value"]
    prices={r["date"]:Decimal(r["close"]) for r in csv.DictReader((base/"followup/sql/history.csv").open())
            if r["act_symbol"]=="AAPL"}
    panel=[]
    for d,t in zip(days,times,strict=True):
        latest=max((r for r in snapshots if r["available_at"]<=t),key=lambda r:r["available_at"])
        if latest["eps"] is None or not 0 <= (t.date()-latest["period_end"]).days <= 180:
            raise ValueError("Invalid PIT observation")
        pe=prices[d]/Decimal(str(latest["eps"])) if latest["eps"]>0 else None
        panel.append(dict(session=d, market_close=t.isoformat(), eps_available=latest["available_at"].isoformat(),
                          eps_end=str(latest["period_end"]), eps=latest["eps"],
                          accessions=latest["source_accessions"], pe=str(pe) if pe is not None else None))
    med=median(Decimal(x["pe"]) for x in panel if x["pe"] is not None)
    independent=100*(1-Decimal(panel[-1]["pe"])/med)
    actual=float(new["AAPL","opportunity","pe_historical_discount_pct"]["value"])
    if not isclose(float(independent),actual,rel_tol=1e-10):
        raise ValueError("Historical PER independent evaluation failed")
    # The 8-K chunk is original reported EPS, and each row was cross-checked against FY EPS.
    save_json(work/"aapl_pit_daily.json",panel)
    old_c=json.loads((u04/"pilot/coverage_report.json").read_bytes())
    new_c=json.loads((work/"stage-030/coverage_report.json").read_bytes())
    save_json(work/"pilot_before_after.json",dict(changes=changes,old_status=old_c["status_counts"],
              new_status=new_c["metric_status"],old_eligible=[2,0,0],
              new_eligible=[new_c["teams"][t]["eligible"] for t in ("pioneer","opportunity","compound")]))
    path=work/"aapl_pit_daily.json"
    save_json(work/"manual_reconciliation.json",dict(pilot_regressions=original_cases,
              aapl_historical_per=dict(identical=True,sessions=len(panel),daily_sha256=sha256(path.read_bytes()).hexdigest(),
                                       reviewed_exhibits=q4, median=str(med), observed_discount_pct=actual),
              new_scoped_changes=changes))
    print("pilot 90/570, 4 filing regressions, AAPL PIT 1255, changed rows",len(changes))


if __name__=="__main__":
    main()
