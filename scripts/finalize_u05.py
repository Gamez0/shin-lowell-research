"""Promote full U05 results only after complete independent readback and replay."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import shutil

from scripts.pilot_prices import CUTOFF, REVISION, checked_bytes
from scripts.run_u04 import CONFIG_SHA, SEC_SHA, UNIVERSE_SHA
from scripts.run_u05 import BASE, TEAMS, save_json


def load(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open("rb") as f:
        from hashlib import file_digest
        return file_digest(f, "sha256").hexdigest()


def census(path, fields, expected):
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != expected or len({tuple(r[k] for k in fields) for r in rows}) != expected:
        raise ValueError(f"Invalid or duplicate census {path}")
    return rows


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--work",type=Path,default=Path("data/u05"))
    args=p.parse_args()
    r=args.work
    stage=r/"stage-500"
    manifest=load(stage/"manifest.json")
    prior=load(r/"stage-500-before-replay.json")
    if prior != manifest:
        raise ValueError("Repeated 500-issuer manifest changed")
    for name,value in manifest["sha256"].items():
        checked_bytes(stage/name,value)
        shutil.copyfile(stage/name,r/name)

    plan=load(r/"issuer_plan.json")
    scope={i["issuer_id"] for i in plan}
    s=census(r/"team_scores.csv",("cik","team"),1500)
    m=census(r/"metric_values.csv",("cik","team","metric"),9500)
    assert len(scope)==500 and {x["cik"] for x in s}==scope=={x["cik"] for x in m}
    assert set(Counter((x["cik"],x["team"]) for x in s).values())=={1}
    assert set(Counter(x["cik"] for x in s).values())=={3}
    assert set(Counter(x["cik"] for x in m).values())=={19}
    assert all(x["valuation_cutoff"]==CUTOFF for x in m)
    assert all(x["value"] not in ("",None) if x["status"]=="ok" else x["value"] in ("",None) and x["reason"] for x in m)

    ranks = list(csv.DictReader((r/"rankings.csv").open()))
    eligible={(v["team"],v["cik"]) for v in s if v["rank_eligible"]=="True"}
    assert len(ranks)==len(eligible)==len({(v["team"],v["cik"]) for v in ranks})
    assert {(v["team"],v["cik"]) for v in ranks}==eligible
    assert all(float(v["coverage"])>=.8 for v in ranks)

    collected=load(r/"collection_manifest.json")
    assert len(collected)==1000 and len({(c["cik"],c["resource"]) for c in collected})==1000
    assert {c["cik"] for c in collected}==scope
    assert all(c["status"] in ("ok","cached") for c in collected)
    for row in collected:
        folder=Path("data/u02") if row.get("source_cache")=="u02" else r
        assert digest(folder/"sec"/row["cik"]/(row["resource"]+".json"))==row["sha256"]

    checkpoints=load(r/"checkpoints.json")
    collection=load(r/"collection_checkpoints.json")
    for n in ("30","50","100",*(str(i) for i in range(150,501,50))):
        checkpoint=checkpoints[n]
        assert len(checkpoint["completed_cik"])==int(n) and not checkpoint["collection_failure_reasons"]
        assert not collection[n]["incomplete_cik"] and len(collection[n]["completed_cik"])==int(n)
        st=r/f"stage-{int(n):03}"/"manifest.json"
        assert digest(st)==checkpoint["outputs_manifest_sha256"]
        count=load(st.parent/"coverage_report.json")
        assert count["metric_rows"]==19*int(n) and count["team_rows"]==3*int(n)

    market=load(r/"market_coverage.json")
    assert len(market)==503
    assert all(x["snapshot_close_present"] and x["identity_verified"] for x in market.values())
    assert len({x["security_id"] for x in market.values()})==503
    for name, row in load(r/"market-stream/receipt.json").items():
        assert digest(r/"market-stream"/name)==row["sha256"] and row["revision"]==REVISION

    manual=load(r/"manual_reconciliation.json")
    assert len(manual["pilot_regressions"])==4 and all(x["equal"] for x in manual["pilot_regressions"])
    assert manual["aapl_historical_per"]["identical"] and manual["aapl_historical_per"]["sessions"]==1255
    assert len(load(r/"additional_reconciliation.json"))==5 and all(x["match"] for x in load(r/"additional_reconciliation.json"))
    assert "Ran 29 tests" in (r/"test.log").read_text() and (r/"test.log").read_text().rstrip().endswith("OK")

    cov=load(r/"coverage_report.json")
    teams={team:dict(eligible=cov["teams"][team]["eligible"],
                     use=cov["teams"][team]["use"]) for team in TEAMS}
    targets=list(manifest["sha256"])+["collection_manifest.json","input_recovery_report.json","pilot_before_after.json",
            "manual_reconciliation.json","additional_reconciliation.json","checkpoints.json","collection_checkpoints.json",
            "issuer_plan.json","market_coverage.json","assumptions_review.json","aapl_pit_daily.json","test.log",
            "stage-commands.tsv","stage-500-before-replay.json","market-stream/receipt.json"]
    code_paths=sorted(Path("scripts").glob("*u05*.py")) + [Path("scripts/pilot_facts.py"),Path("scripts/pilot_prices.py"),
                Path("scripts/run_u04.py"),Path("scripts/screen_metrics.py"),Path("scripts/screen_v01.py"),
                Path("tests/test_u05_recovery.py")]
    checksums={name:digest(r/name) for name in sorted(set(targets))}
    latest=dict(status="PASS",execution_complete=True,as_of=CUTOFF,base=BASE,revision=REVISION,
         code_sha256={str(x):digest(x) for x in code_paths},config_sha256=CONFIG_SHA,repeatable=True,
         completed_at=datetime.now(timezone.utc).isoformat(),sha256=checksums,teams=teams,
         run_id=f"u05-20261209-{digest(stage/'manifest.json')[:12]}",staged_manifest_sha256=digest(stage/"manifest.json"),
         indep_validation="self_replay_and_original_filings",
         universe_sha256=UNIVERSE_SHA,frozen_sec_sha256=SEC_SHA,collection_receipts=len(collected),
         issuers=500,index_securities=503,auxiliary_priced_equity_classes=["BRK.A"],metric_rows=9500,team_rows=1500)
    save_json(r/"manifest.json",latest)
    for name,h in load(r/"manifest.json")["sha256"].items():
        assert digest(r/name)==h
    print(latest["run_id"],latest["status"],latest["issuers"],latest["teams"])


if __name__=="__main__":
    main()
