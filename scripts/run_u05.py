"""Evaluate the frozen U05 stages using verified local SEC and Dolt receipts."""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path

from scripts.pilot_facts import IssuerFacts, evidence, unavailable
from scripts.pilot_prices import CUTOFF, REVISION, SNAPSHOT, adjusted_series, checked_bytes, load_market
from scripts.reconcile_u04 import manual_cases
from scripts.run_u04 import (CONFIG_SHA, LIMIT, PER_METRIC_EXCEPTION, SAMPLE_SHA, SEC_SHA, UNIVERSE_SHA, MISSING_POLICY,
                             TEAMS, audit_alphabet_classes, audited_capex, latest_sources,
                             numeric_inputs, save_csv, save_json)
from scripts.screen_metrics import evaluate
from scripts.screen_v01 import load_config, score_team
from scripts.u05_recovery import ExpandedFacts, recovered_flows
from scripts.u05_classes import recovered_cap, EXPECTED
from scripts.collect_u05 import atomic_json, register

BASE = "1a683e85af007e29517112bcf5330f7bc2a64934"


def calendar():
    import exchange_calendars
    cal = exchange_calendars.get_calendar("XNYS", start="2021-12-01", end="2026-12-31")
    schedule = {d.date().isoformat(): t.to_pydatetime() for d,t in cal.schedule["close"].items()}
    days = [d for d in schedule if "2021-12-09" <= d <= SNAPSHOT]
    if schedule[SNAPSHOT] != LIMIT:
        raise ValueError("Incorrect cutoff")
    return days,[schedule[d] for d in days]


def price_record(digest, sessions):
    return dict(kind="price", accession=None, tag="ohlcv.close", unit="USD/share",
                period_start=sessions[0], period_end=SNAPSHOT, available_at=CUTOFF,
                revision=REVISION, sha256=digest)


def expanded_market(folder, universe, sessions):
    receipt = json.loads((folder/"receipt.json").read_bytes())
    tables = {}
    for name in ("history.csv","split.csv","dividend.csv","symbols.csv"):
        r=receipt[name]
        if r["exit"] != 0 or r["revision"] != REVISION:
            raise ValueError(f"Failed or unpinned market export {name}")
        tables[name] = checked_bytes(folder/name,r["sha256"])
    symbols = {r["ticker"]:r for r in universe}
    provider_keys = {}
    for normalized, row in symbols.items():
        original = row["source_ticker"]
        if original in provider_keys and provider_keys[original] != normalized:
            raise ValueError("Conflicting provider symbol mapping")
        provider_keys[original] = normalized
        provider_keys[normalized] = normalized
    by_security = defaultdict(dict)
    metadata = {r["act_symbol"]:r for r in csv.DictReader(tables["symbols.csv"].decode().splitlines())}
    exchange_alias = {"NASDAQ":"NASDAQ","NYSE":"NYSE","NYSE ARCA":"NYSE ARCA",
                      "NYSE AMERICAN":"NYSE AMERICAN","BATS":"BATS"}
    identity = {}
    for s,item in symbols.items():
        m = metadata.get(s,metadata.get(item["source_ticker"],{}))
        exchange = exchange_alias.get(str(m.get("listing_exchange","")).upper())
        recent = m.get("last_seen","")
        is_equity = str(m.get("is_etf","")).lower() in ("0","false")
        identity[s] = bool(exchange and exchange == item["exchange"].upper() and recent >= "2026-11-15"
                           and is_equity and m.get("security_name",""))
    calendar_days = set(sessions)
    for r in csv.DictReader(tables["history.csv"].decode().splitlines()):
        s,d = provider_keys.get(r["act_symbol"]),r["date"]
        if s not in symbols or d not in calendar_days or d in by_security[s]:
            raise ValueError("Invalid market security, date, or duplicate")
        o,h,l,c = [float(r[key]) for key in ("open","high","low","close")]
        if not all(isfinite(v) and v > 0 for v in (o,h,l,c)) or not l <= min(o,c) <= max(o,c) <= h:
            raise ValueError(f"Invalid OHLC {s} {d}")
        by_security[s][d] = c
    corp = {kind:defaultdict(dict) for kind in ("split","dividend")}
    for kind in corp:
        for r in csv.DictReader(tables[kind+".csv"].decode().splitlines()):
            s,d = provider_keys.get(r["act_symbol"]),r["ex_date"]
            if s not in symbols or not sessions[0] <= d <= SNAPSHOT or d in corp[kind][s]:
                raise ValueError(f"Duplicate or invalid corporate action {s} {d}")
            val = float(r["amount"]) if kind=="dividend" else float(r["to_factor"])/float(r["for_factor"])
            if not isfinite(val) or val <= 0:
                raise ValueError("Invalid provider corporate action magnitude")
            corp[kind][s][d] = val
    alias_review={}
    cboe=folder.parent/"evidence/cboe-exchange.html"
    if cboe.exists():
        from lxml import html
        b=cboe.read_bytes()
        tree=html.fromstring(b)
        cover={node.get("name"):node.text_content().strip() for node in
               tree.xpath('//*[@name="dei:TradingSymbol" or @name="dei:SecurityExchangeName"]')}
        m=metadata.get("CBOE",{})
        if (symbols["CBOE"]["issuer_id"]=="0001374310" and symbols["CBOE"]["exchange"]=="CBOE"
                and cover=={"dei:TradingSymbol":"CBOE","dei:SecurityExchangeName":"CboeBZX"}
                and m.get("listing_exchange")=="BATS" and "Cboe Global Markets" in m.get("security_name","")
                and m.get("last_seen","") >= "2026-11-15" and m.get("is_etf")=="0"):
            identity["CBOE"]=True
            alias_review["CBOE"]={"cover_accession":"0001628280-26-068447",
                                  "cover_sha256":sha256(b).hexdigest(),
                                  "provider_exchange":"BATS","verified_exchange":"CboeBZX"}
    summary = {s:dict(issuer_id=symbols[s]["issuer_id"], security_id=symbols[s]["security_id"],
                      identity_verified=identity[s], snapshot_close_present=SNAPSHOT in by_security[s],
                      rows=len(by_security[s]), provider_splits=corp["split"][s],
                      raw_dividend_count=len(corp["dividend"][s]),
                      quarantined_dividend_dates=sorted(set(corp["dividend"][s])-set(by_security[s])),
                      last_seen=metadata.get(s,metadata.get(symbols[s]["source_ticker"],{})).get("last_seen"),
                      provider_symbol=s if s in metadata else symbols[s]["source_ticker"],
                      scoped_exchange_review=alias_review.get(s))
               for s in symbols}
    return by_security, corp, identity, summary, receipt


def price_inputs(prices, actions, verified, sessions, ref, split_hash):
    available = {}
    if not verified or SNAPSHOT not in prices:
        issue = "price_security_identity_unverified" if not verified else "snapshot_close_missing"
        return {key:unavailable(issue,[ref]) for key in ("close","split_close_252","five_year_price")}, issue
    recent = sessions[-252:]
    p = [prices[d] for d in recent if d in prices]
    r = dict(ref, period_start=recent[0], split_sha256=split_hash,
             action_policy="quarantine_split_or_extreme_unreviewed_price_event")
    # New issuers have no issuer-verified split adjustments. Any such action in the window is held.
    # A discontinuity alone is not treated as a corporate action or repaired.
    unreviewed = any(d >= recent[0] for d in actions)
    discontinuity = any(b/a > 1.5 or b/a < .6 for a,b in zip(p,p[1:]))
    status = ("insufficient_252_session_history" if len(p)!=252 else
              "unreviewed_split_in_252_sessions" if unreviewed else
              "unreviewed_price_discontinuity" if discontinuity else None)
    available["close"] = evidence(prices[SNAPSHOT],dict(ref,period_start=SNAPSHOT))
    available["split_close_252"] = unavailable(status,[r]) if status else evidence(p,r)
    available["five_year_price"] = unavailable("expanded_price_share_basis_unreviewed" if len(prices)==len(sessions)
                                                else "incomplete_five_year_prices", [ref])
    return available, status


def fundamental_inputs(book):
    inputs = {key:unavailable(reason) for key,reason in MISSING_POLICY.items()}
    for name,windows in (("revenue",(4,)),("ebit",(1,4,5,6)),("gross_profit",(4,)),
                         ("cfo",(6,10)),("capex",(6,10)),("shares",(6,))):
        for n in windows:
            item = book.annual(name,n)
            if name == "ebit" and n == 1 and "value" in item:
                item = evidence(item["value"][0],*item["refs"])
            key = f"annual_{name}_{n}" if name!="ebit" or n!=1 else "annual_ebit"
            inputs[key] = item
    inputs["quarter_revenue_12"] = book.quarterly("revenue",12)
    for name in ("cfo","capex","ebit","da","interest"):
        q = book.quarterly(name,4)
        inputs["ttm_"+name] = evidence(sum(q["value"]),*q["refs"]) if "value" in q else q
    latest = book.periods[-1] if book.periods else None
    inputs["cash"] = book.point(("CashAndCashEquivalentsAtCarryingValue",),"USD",latest)
    long = book.point(("LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities",),"USD",latest)
    short = book.point(("ShortTermBorrowings",),"USD",latest)
    inputs["interest_debt"] = (evidence(long["value"]+short["value"],*long["refs"],*short["refs"])
                               if "value" in long and "value" in short
                               else unavailable("no_complete_interest_bearing_debt_components",
                                                long["refs"]+short["refs"]))
    inputs["issuer_cap"] = unavailable("issuer_class_census_or_share_price_unreviewed")
    inputs["diluted_shares_6"] = unavailable("diluted_share_split_basis_unverified")
    return inputs


def output_issuer(issuer, book, inputs, config, digest, failure=None):
    ticker,cik = issuer["ticker"],issuer["issuer_id"]
    sector_policy = book.industry(issuer["sector"]) if book else None
    separate = sector_policy or ("loss_making_biotech_policy_pending" if ticker=="MRNA" else None)
    scores, rows = [], []
    for team in TEAMS:
        effective = dict(inputs)
        if failure:
            from scripts.screen_metrics import EQUITY
            for metric in config["teams"][team]:
                for key in EQUITY[metric][1]:
                    effective.setdefault(key, unavailable(failure))
        m = {name:evaluate(name,effective,LIMIT,sector_policy if name in PER_METRIC_EXCEPTION else None)
             for name in config["teams"][team]}
        score = score_team(config,digest,team,m)
        eligible = score["status"]=="eligible" and not (separate or failure)
        reason = failure or separate or (None if eligible else "weight_coverage_below_80_percent")
        scores.append(dict(ticker=ticker,cik=cik,team=team,status="eligible" if eligible else "excluded",
                           rank_eligible=bool(eligible),exclusion_reason=reason,score=score["score"],
                           available_weight=score["available_weight"],eligible_weight=score["eligible_weight"],
                           coverage=score["coverage"],config_sha256=digest))
        for name,r in score["metrics"].items():
            rows.append(dict(ticker=ticker,cik=cik,team=team,metric=name,valuation_cutoff=CUTOFF,
                             **{key:r.get(key) for key in ("status","value","unit","reason","points","weight","formula_version")},
                             input_refs=json.dumps(r["input_refs"],sort_keys=True,separators=(",",":")),
                             input_issues=json.dumps(r["input_issues"],sort_keys=True)))
    return rows,scores


def reason_group(row):
    reason = row["reason"] or ""
    if row["status"]=="not_applicable":
        return "industry_not_applicable"
    if "collection" in reason:
        return "collection_failure"
    if "policy" in reason or "pending" in reason or "consensus" in reason or "risk_free" in reason:
        return "assumption_unapproved"
    if "period" in reason or "annual" in reason or "incomplete" in reason or "session" in reason:
        return "period_or_chain_insufficient"
    return "data_unavailable"


def save_stage(path, rows, scores, command_limit, failures, receipts, invocation_limit):
    path.mkdir(parents=True,exist_ok=True)
    if (len(rows),len(scores),len({(r["cik"],r["team"],r["metric"]) for r in rows}),
        len({(r["cik"],r["team"]) for r in scores})) != (command_limit*19,command_limit*3,command_limit*19,command_limit*3):
        raise ValueError("Incomplete or duplicate issuer scoring keys")
    if any(r["status"] not in {"ok","missing","not_applicable"} or
           (r["status"]=="ok" and r["value"] is None) or
           (r["status"]!="ok" and (r["value"] is not None or not r["reason"])) for r in rows):
        raise ValueError("Unexplained or contaminated metric")
    excluded = [dict(r,reason_group=reason_group(r)) for r in rows if r["status"]!="ok"]
    ranks, teams = [], {}
    for t in TEAMS:
        entrants = sorted((r for r in scores if r["team"]==t and r["rank_eligible"]),
                          key=lambda r:(-r["score"],r["ticker"]))
        assert all(r["coverage"]>=.8 for r in entrants)
        rank = 0
        last = None
        for position,r in enumerate(entrants,1):
            if r["score"] != last:
                rank = position
            ranks.append(dict(rank=rank,**r))
            last = r["score"]
        teams[t] = dict(eligible=len(entrants),research_candidates=[r["ticker"] for r in entrants[:10]],
                        use="eligible_research_only" if entrants else "no_eligible_candidates")
    save_csv(path/"metric_values.csv",rows,list(rows[0]))
    save_csv(path/"team_scores.csv",scores,list(scores[0]))
    save_csv(path/"rankings.csv",ranks,["rank",*scores[0]])
    save_csv(path/"partial_evaluations.csv",[r for r in scores if not r["rank_eligible"]],list(scores[0]))
    save_csv(path/"exclusions_and_failures.csv",excluded,list(rows[0])+["reason_group"])
    summary = dict(issuers=command_limit,metric_rows=len(rows),team_rows=len(scores),
                   metric_status=dict(Counter(r["status"] for r in rows)),
                   metric_coverage={k:dict(Counter(r["status"] for r in rows if r["metric"]==k))
                                    for k in sorted({r["metric"] for r in rows})},
                   exclusion_groups=dict(Counter(r["reason_group"] for r in excluded)),
                   failures=failures,teams=teams,groups={"shield":"mapping_pending","liquidity":"mapping_pending"})
    save_json(path/"coverage_report.json",summary)
    manifest = dict(base=BASE,command=f"python -m scripts.run_u05 --limit {invocation_limit}",stage_limit=command_limit,revision=REVISION,
                    cutoff=CUTOFF,config_sha256=CONFIG_SHA,collection_sha256=receipts,
                    sha256={p.name:sha256(p.read_bytes()).hexdigest() for p in sorted(path.iterdir())
                            if p.is_file() and p.name!="manifest.json"})
    # Test immediate readback of every generated byte artifact.
    save_json(path/"manifest.json",manifest)
    for f,d in json.loads((path/"manifest.json").read_bytes())["sha256"].items():
        checked_bytes(path/f,d)
    print(command_limit,summary["metric_status"],{k:v["eligible"] for k,v in teams.items()},
          "collection failures",len(failures),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--limit",type=int,choices=(30,50,100,500),required=True)
    a=p.parse_args()
    root,base,u04=Path("data/u05"),Path("data/u02"),Path("data/u04")
    universe=list(csv.DictReader(checked_bytes(Path("data/u01/2026-12-09/universe.csv"),UNIVERSE_SHA).decode().splitlines()))
    samples=json.loads(checked_bytes(base/"sample.json",SAMPLE_SHA))
    plan=register(universe,samples)
    if json.loads((root/"issuer_plan.json").read_bytes()) != plan:
        raise ValueError("Unregistered issuer plan")
    config,digest=load_config()
    if digest!=CONFIG_SHA:
        raise ValueError("Unexpected v0.1 configuration")
    source=root/"collection_manifest.json"
    base_source=base/"sec-manifest.json"
    pilot_rows=json.loads(checked_bytes(base_source,SEC_SHA))
    collected=json.loads(source.read_bytes()) if source.exists() else []
    receipts={(r["cik"],r["resource"]):r for r in [*collected,*pilot_rows]}
    if a.limit>30 and not source.exists():
        raise ValueError("Expansion requires collection manifest")
    days,moments=calendar()
    close_root=base/f"dolt/{REVISION}-close"
    locked=json.loads((close_root/"manifest.json").read_bytes())
    close={i["ticker"]:float(json.loads(checked_bytes(close_root/locked[i["ticker"]]["file"],
                                                     locked[i["ticker"]]["sha256"]))["rows"][0]["close"]) for i in samples}
    prices,actions,ref=load_market(base,u04/"evidence",samples,close,days)
    original=latest_sources(base,u04)
    pilot_symbols={r["ticker"] for r in samples}
    action_receipts=json.loads((base/"prices/corporate-actions-manifest.json").read_bytes())
    market=None
    if a.limit>30:
        market=expanded_market(root/"market-stream",universe,days)
        market_prices,corp,identity,market_audit,market_receipts=market
        expanded_ref=price_record(market_receipts["history.csv"]["sha256"],days)
        save_json(root/"market_coverage.json",market_audit)
    observations, fail, eps_review, reports = [], {}, {}, {}
    scores=[]
    checkpoints={}
    for i,issuer in enumerate(plan[:a.limit],1):
        symbol,cik=issuer["ticker"],issuer["issuer_id"]
        good=all(receipts.get((cik,k),{}).get("status") in ("ok","cached") for k in ("submissions","companyfacts"))
        failure=None if good else "sec_collection_failure"
        if not good:
            fail[cik]={k:receipts.get((cik,k),{}).get("status","not_attempted") for k in ("submissions","companyfacts")}
        book=ExpandedFacts(base if symbol in pilot_symbols else root,issuer,receipts) if good else None
        if symbol in pilot_symbols:
            if not book:
                raise ValueError("Missing fixed pilot SEC input")
            q4=book.add_apple_q4(root/"evidence")
            book.capex_verified=audited_capex(book,original.get(symbol))
            classes={r["ticker"] for r in universe if r["cik"]==cik}
            relevant_action=dict(actions[symbol], noncash_distribution_breaks=[
                d for d in actions[symbol]["noncash_distribution_breaks"] if d >= days[0]
            ])
            data=numeric_inputs(book,prices[symbol],relevant_action,ref,days,moments,classes,
                                original.get(symbol),action_receipts)
            replacement, proofs = recovered_flows(book,original,u04)
            # Keep previously complete paths and only fill audited gaps.
            improved={k:v for k,v in replacement.items() if "value" not in data[k]}
            data.update(improved)
            if proofs or book.capex_verified:
                reports[symbol]={"reviewed_report_lines":proofs+([book.capex_verified] if book.capex_verified else []),
                                 "filled":sorted(improved)}
            if symbol=="GOOGL":
                audit=audit_alphabet_classes(book,classes,u04/"evidence")
                data["issuer_cap"]=unavailable(audit["reason"],data["issuer_cap"]["refs"])
                reports[symbol]={"market_cap_class_audit":audit}
            if symbol in ("AAPL","IBM","WMT"):
                status=evaluate("pe_historical_discount_pct",data,LIMIT)
                eps_review[symbol]={"status":status["status"],"reason":status.get("reason"),"value":status.get("value"),
                                    "reported_Q4_count":len(q4),"requires_standalone_EPS":True,"sessions":len(days)}
                snapshots = data.get("pit_eps",{}).get("value", [])
                if not snapshots and symbol=="WMT":
                    snapshots=book.eps_history(moments[0],"diagnostic_only_unverified_split_basis").get("value",[])
                eps_review[symbol]["candidate_eps_snapshots"] = len(snapshots)
                eps_review[symbol]["candidate_eps_missing"] = sum(r["eps"] is None for r in snapshots)
                if status["status"]=="ok":
                    eps_review[symbol]["first_snapshot"]=snapshots[0]["available_at"].isoformat()
        else:
            data=fundamental_inputs(book) if book else {}
            p,_issue=price_inputs(market_prices.get(symbol,{}),corp["split"][symbol],identity[symbol],days,
                                  expanded_ref,market_receipts["split.csv"]["sha256"])
            data.update(p)
            if book and symbol in EXPECTED:
                index_symbols={r["ticker"] for r in universe if r["cik"]==cik}
                raw={s:market_prices[s][SNAPSHOT] for s in index_symbols
                     if identity[s] and SNAPSHOT in market_prices.get(s,{})}
                cap,cap_audit=recovered_cap(book,root,raw,index_symbols,expanded_ref)
                if cap:
                    data["issuer_cap"]=cap
                    reports[symbol]={"market_cap_verified":cap_audit}
        rr,ss=output_issuer(issuer,book,data,config,digest,failure)
        IssuerFacts.cache_contexts.cache_clear()
        observations.extend(rr)
        scores.extend(ss)
        if i in (30,50,100) or i % 50 == 0:
            d=root/f"stage-{i:03d}"
            save_stage(d,observations,scores,i,fail,
                       sha256((source if a.limit>30 else base_source).read_bytes()).hexdigest(),a.limit)
            checkpoints[str(i)]={"completed_cik":[r["issuer_id"] for r in plan[:i]],
                                 "not_yet_processed_cik":[r["issuer_id"] for r in plan[i:]],
                                 "collection_failure_reasons":dict(fail),
                                 "outputs_manifest_sha256":sha256((d/"manifest.json").read_bytes()).hexdigest(),
                                 "resume":f"PYTHONPATH=data/u02/followup/packages python -m scripts.run_u05 --limit {a.limit}"}
            atomic_json(root/"checkpoints.json",checkpoints)
    save_json(root/"input_recovery_report.json",dict(pit_eps=eps_review,scoped_flow_mapping=reports,
              unapproved_policy=["normal_tax","nonoperating_cash","wacc","normalized_eps"],
              market_cap_policy="all issued participating classes need verified prices and shares",
              growth_acceleration="initial wording prior TTM is ambiguous; U03 prior-quarter convention unchanged"))
    return 0 if not fail else 2


if __name__=="__main__":
    raise SystemExit(main())
