"""Manual U03 smoke test or U04 pilot against the fixed, local U01/U02 evidence."""
import argparse
from collections import Counter
import csv
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path

from lxml import html

from scripts.pilot_facts import CAPEX_REVIEWED, IssuerFacts, combine, evidence, source_receipts, unavailable
from scripts.pilot_prices import CUTOFF, REVISION, SNAPSHOT, checked_bytes, load_market, shares_on_terminal_basis
from scripts.screen_metrics import EQUITY, INDIVIDUAL, VERSION, evaluate, issuer_market_cap
from scripts.screen_v01 import load_config, score_team

BASE = "86358fcecec547fd0d090846e885cf36e533c43a"
CONFIG_SHA = "496ccfd13d5b9f7d4c7ebc81ca1960cda1e873f8f72564b7b36d0bcbe821b3e1"
UNIVERSE_SHA = "e5b6b4564c2c33d7d5127de11a5c901f8f44d9f2375e4f47a1ca18ed40d947e5"
SAMPLE_SHA = "bd37e1c7a027296a41ce37d4bff4e10cf2498c8627465d72e9e998a0aa53cdac"
SEC_SHA = "280c73a396e351ba1ab64fb0d575a394684421a69af5aeacca5c6262f861a477"
TEAMS = ("pioneer", "opportunity", "compound")
LIMIT = datetime.fromisoformat(CUTOFF)
PER_METRIC_EXCEPTION = {
    "roic_pct", "peg", "pe_historical_discount_pct", "fcf_yield_pct", "normalized_pe",
    "net_debt_ebitda", "interest_coverage", "roic_avg_5y_pct", "roic_wacc_spread_pp",
    "incremental_roic_5y_pct", "fcf_per_share_cagr_5y", "fcf_positive_years_10y",
}
MISSING_POLICY = {
    "normal_tax": "normalized_tax_review_pending", "tax_5": "normalized_tax_review_pending",
    "tax_6": "normalized_tax_review_pending", "capital_2": "nonoperating_cash_policy_pending",
    "opening_capital": "nonoperating_cash_policy_pending", "closing_capital": "nonoperating_cash_policy_pending",
    "capital_6": "nonoperating_cash_policy_pending", "wacc_pct": "risk_free_erp_beta_cost_of_debt_evidence_missing",
    "increment_materiality": "incremental_capital_materiality_pending",
    "forward_eps_growth_pct": "free_point_in_time_forward_consensus_unavailable",
    "cycle_eps": "cycle_and_nonrecurring_adjustment_review_pending",
}
LITERAL_COVER_CLASSES = {
    "AAPL": "common stock", "WMT": "common stock", "AMZN": "common stock", "IBM": "capital stock",
}


def sec_review_ref(book, path, accession, tag, period, unit):
    return dict(kind="edgar_original", cik=book.cik, accession=accession, tag=tag,
                unit=unit, period_start=None, period_end=str(period),
                sha256=sha256(path.read_bytes()).hexdigest(), revision=accession,
                available_at=book.accepted[accession][0].isoformat())


def latest_sources(root, work):
    sec = root / "followup/filings"
    out = {s: (sec / f"{s}.html", acc)
           for s, _cik, acc, _url in (line.split() for line in (sec / "requests.tsv").read_text().splitlines())}
    for s, path in [
        ("AAPL", root / "filings/0000320193.html"),
        ("IBM", work / "evidence/ibm-latest.html"),
    ]:
        if s == "AAPL":
            # Resolve by the primary-document filename from the cached source URL.
            source = next(l.split() for l in (root / "filings/requests.tsv").read_text().splitlines()
                          if l.split()[0] == "0000320193")
            acc = source[2]
        else:
            url = (work / "evidence/requests.tsv").read_text().splitlines()[0].split()[1]
            raw = url.split("/")[-2]
            acc = f"{raw[:10]}-{raw[10:12]}-{raw[12:]}"
        if path.exists():
            out[s] = (path, acc)
    return out


def audited_capex(book, original):
    if book.symbol not in CAPEX_REVIEWED or not original:
        return None
    path, acc = original
    if acc not in book.accepted:
        return None
    tag, label = CAPEX_REVIEWED[book.symbol]
    tree = html.parse(str(path))
    nodes = tree.xpath('//*[@name=$tag]', tag="us-gaap:" + tag)
    ancestor_rows = [row for node in nodes for row in node.xpath("ancestor::tr[1]")]
    if not any(label in " ".join(row.text_content().lower().split()) for row in ancestor_rows):
        return None
    return sec_review_ref(book, path, acc, f"us-gaap:{tag}", book.accepted[acc][1], "USD")


def audited_market_cap(book, class_symbols, original, price, price_ref, action):
    s = book.symbol
    if class_symbols != {s} or s not in LITERAL_COVER_CLASSES or not original:
        return unavailable("all_issuer_classes_not_verified", [price_ref])
    path, acc = original
    if acc not in book.accepted:
        return unavailable("share_count_cover_not_accepted", [price_ref])
    tree = html.parse(str(path))
    # SEC cover table names each trading class. Match the registered instrument against the cached fact.
    matches = tree.xpath('//*[@name="dei:Security12bTitle"]')
    common = [n for n in matches if LITERAL_COVER_CLASSES[s] in n.text_content().lower()
              and not any(term in n.text_content().lower() for term in ("notes", "preferred", "depositary"))]
    cover = tree.xpath('//*[@name="dei:EntityCommonStockSharesOutstanding"]')
    common_titles = {" ".join(node.text_content().lower().split()) for node in common}
    equity_titles = {" ".join(node.text_content().lower().split()) for node in matches
                     if any(word in node.text_content().lower()
                            for word in ("common", "capital stock", "preferred", "ordinary share", "depositary share"))}
    if len(common_titles) != 1 or common_titles != equity_titles or len(cover) != 1:
        return unavailable("single_equity_class_cover_not_verified", [price_ref])
    share = book.point(("EntityCommonStockSharesOutstanding",), "shares",
                       book.periods[-1] if book.periods else None, "dei", covering=True)
    if "value" not in share or share["refs"][0]["accession"] != acc:
        return unavailable("latest_shares_not_reconciled_to_cover", [*share["refs"], price_ref])
    displayed = cover[0].text_content().strip().replace(",", "")
    if not displayed.isdigit() or int(displayed) != share["value"] or int(cover[0].get("scale", "0")) != 0:
        return unavailable("cover_share_value_disagrees", [*share["refs"], price_ref])
    if any(day > share["refs"][0]["period_end"] for day in
           set(action["approved_splits"]) | set(action["quarantined_split_dates"])):
        return unavailable("share_count_precedes_corporate_action", [*share["refs"], price_ref])
    cap = issuer_market_cap(class_symbols, {s: (price, share["value"])})
    proof = sec_review_ref(book, path, acc, "dei:Security12bTitle", book.accepted[acc][1], "text")
    return evidence(cap, price_ref, *share["refs"], proof)


def audit_alphabet_classes(book, classes, evidence_dir):
    path = evidence_dir / "googl-classes.html"
    if not path.exists():
        return {"status": "unverified", "reason": "class_cover_unavailable"}
    accession, url = (evidence_dir / "googl-class-request.tsv").read_text().split()
    if accession not in book.accepted:
        raise ValueError("Alphabet share-class filing outside cutoff")
    tree = html.parse(str(path))
    members = {}
    for node in tree.xpath('//*[@name="dei:EntityCommonStockSharesOutstanding"]'):
        dimensions = tree.xpath('//*[@id=$ref]//*[contains(name(),"explicitmember")]/text()',
                                ref=node.get("contextref"))
        if len(dimensions) == 1:
            members[dimensions[0]] = node.text_content().replace(",", "").strip()
    expected = {"us-gaap:CommonClassAMember", "us-gaap:CommonClassBMember", "goog:CapitalClassCMember"}
    if members.keys() != expected or classes != {"GOOG","GOOGL"} or not all(v.isdigit() for v in members.values()):
        raise ValueError("Alphabet public and issuer share classes do not match reviewed structure")
    return dict(status="verified_classes_unpriceable", listed_universe_symbols=sorted(classes),
                members=members, accession=accession, url=url, sha256=sha256(path.read_bytes()).hexdigest(),
                reason="no_verified_class_b_price")


def numeric_inputs(book, series, action, provenance, sessions, moments, classes, original, action_receipts):
    inputs = {key: unavailable(reason) for key,reason in MISSING_POLICY.items()}
    for key, nvalues in (("revenue", (4,)), ("ebit", (4,5,6)), ("gross_profit", (4,)),
                         ("cfo", (6, 10)), ("capex", (6, 10))):
        for n in nvalues:
            inputs[f"annual_{key}_{n}"] = book.annual(key, n)
    annual_ebit = book.annual("ebit", 1)
    inputs["annual_ebit"] = combine([annual_ebit], lambda v: v[0], annual_ebit.get("reason", "missing_annual_ebit"))
    inputs["quarter_revenue_12"] = book.quarterly("revenue", 12)
    for key in ("cfo", "capex", "ebit", "da", "interest"):
        quarters = book.quarterly(key, 4)
        if key == "interest" and "value" in quarters and min(quarters["value"]) < 0:
            quarters = unavailable("interest_expense_sign_inconsistent", quarters["refs"])
        inputs["ttm_" + key] = combine([quarters], sum, quarters.get("reason", "incomplete_ttm"))
    latest = book.periods[-1] if book.periods else None
    inputs["cash"] = book.point(("CashAndCashEquivalentsAtCarryingValue",), "USD", latest)
    # Combined long-term debt inclusive of maturities plus an explicit separately disclosed short-term balance.
    long_term = book.point(("LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities",),
                           "USD", latest)
    short_term = book.point(("ShortTermBorrowings",), "USD", latest)
    inputs["interest_debt"] = combine([long_term, short_term], lambda long,short: long + short,
                                      "no_complete_interest_bearing_debt_components")
    close = series[SNAPSHOT]["raw_close"]
    inputs["close"] = evidence(close, dict(provenance, period_start=SNAPSHOT))
    inputs["issuer_cap"] = audited_market_cap(book, classes, original, close, inputs["close"]["refs"][0], action)
    shares = book.annual("shares", 6)
    if (action["approved_splits"] or action["quarantined_split_dates"]
            or action["noncash_distribution_breaks"] or
            (shares.get("refs") and shares["refs"][0]["period_start"] < sessions[0])):
        # The fixed action inventory starts in December 2021. Six-year share growth
        # cannot cross its start without independently proven historical share basis.
        shares = unavailable("diluted_share_split_basis_unverified", shares["refs"])
    if "value" in shares:
        observations = list(zip((ref["period_end"] for ref in shares["refs"]), shares["value"], strict=True))
        values = shares_on_terminal_basis(observations, action["approved_splits"], sessions[0])
        shares = evidence(values, *shares["refs"])
    inputs["diluted_shares_6"] = shares
    adjusted_ref = dict(provenance, tag="split_adjusted_close", period_start=sessions[-252],
                        split_sha256=action_receipts["split"]["sha256"],
                        split_review=action["issuer_evidence"])
    recent = [series.get(day, {}).get("split_close") for day in sessions[-252:]]
    if any(d >= sessions[-252] for d in action["noncash_distribution_breaks"]):
        inputs["split_close_252"] = unavailable("noncash_price_comparability_pending", [adjusted_ref])
    elif any(v is None for v in recent):
        inputs["split_close_252"] = unavailable("incomplete_or_unverified_252_session_price", [adjusted_ref])
    else:
        inputs["split_close_252"] = evidence(recent, adjusted_ref)
    long_ref = dict(adjusted_ref, period_start=sessions[0])
    inputs["five_year_sessions"] = evidence(moments, long_ref)
    inputs["valuation"] = evidence(moments[-1], long_ref)
    inputs["split_basis"] = evidence(book.symbol + ":raw_no_split", long_ref)
    if action["missing_sessions"]:
        inputs["five_year_price"] = unavailable("incomplete_five_year_prices", [long_ref])
    elif action["quarantined_split_dates"] or action["approved_splits"] or action["noncash_distribution_breaks"]:
        inputs["five_year_price"] = unavailable("historical_eps_share_basis_or_noncash_action_unverified", [long_ref])
    else:
        # No split or noncash event in this verified slice. Keep exchange-local closes across DST.
        inputs["five_year_price"] = evidence(
            {moment: series[day]["split_close"] for day,moment in zip(sessions,moments,strict=True)}, long_ref)
        eps = book.eps_history(moments[0], inputs["split_basis"]["value"])
        inputs["pit_eps"] = eps
        if eps.get("value") and eps["value"][-1]["eps"] is not None:
            inputs["ttm_eps"] = evidence(eps["value"][-1]["eps"], *eps["refs"])
    return inputs


def save_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n")


def save_csv(path, rows, fields):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def build(args, samples, universe, config, digest):
    import exchange_calendars

    cal = exchange_calendars.get_calendar("XNYS", start="2021-12-01", end="2026-12-31")
    sessions = [v.date().isoformat() for v in cal.sessions if "2021-12-09" <= v.date().isoformat() <= SNAPSHOT]
    close_root = args.data / f"dolt/{REVISION}-close"
    locked = json.loads((close_root / "manifest.json").read_bytes())
    snapshot = {k: float(json.loads(checked_bytes(close_root / locked[k]["file"], locked[k]["sha256"]))
                         ["rows"][0]["close"]) for k in (r["ticker"] for r in samples)}
    close_schedule = {d.date().isoformat(): ts.to_pydatetime()
                      for d, ts in cal.schedule["close"].items()}
    moments = [close_schedule[day] for day in sessions]
    if moments[-1] != LIMIT:
        raise ValueError("Snapshot market calendar cutoff differs from approved cutoff")
    market, action, provenance = load_market(args.data, args.work / "evidence", samples, snapshot, sessions)
    action_receipts = json.loads((args.data / "prices/corporate-actions-manifest.json").read_bytes())
    receipts, receipt_hash = source_receipts(args.data)
    if receipt_hash != SEC_SHA:
        raise ValueError("Fixed SEC receipt hash mismatch")
    originals = latest_sources(args.data, args.work)
    metric_rows, scores = [], []
    for issuer in samples:
        ticker, cik = issuer["ticker"], issuer["issuer_id"]
        book = IssuerFacts(args.data, issuer, receipts)
        book.capex_verified = audited_capex(book, originals.get(ticker))
        classes = {r["ticker"] for r in universe if r["cik"] == cik}
        inputs = numeric_inputs(book, market[ticker], action[ticker], provenance, sessions, moments, classes,
                                originals.get(ticker), action_receipts)
        sector_policy = book.industry(issuer["sector"])
        separate = sector_policy or ("loss_making_biotech_policy_pending" if ticker == "MRNA" else None)
        if ticker == "GOOGL":
            audit = audit_alphabet_classes(book, classes, args.work / "evidence")
            action[ticker]["multi_class"] = audit
            if audit["status"] == "verified_classes_unpriceable":
                ref = sec_review_ref(book, args.work / "evidence/googl-classes.html", audit["accession"],
                                     "dei:EntityCommonStockSharesOutstanding", book.accepted[audit["accession"]][1],
                                     "shares")
                inputs["issuer_cap"] = unavailable(audit["reason"], [*inputs["issuer_cap"]["refs"], ref])
        action[ticker]["issuer_cap"] = inputs["issuer_cap"]
        action[ticker]["wacc_status"] = inputs["wacc_pct"]["reason"]
        for team in TEAMS:
            metrics = {metric: evaluate(metric, inputs, LIMIT,
                                       sector_policy if metric in PER_METRIC_EXCEPTION else None)
                       for metric in config["teams"][team]}
            score = score_team(config, digest, team, metrics)
            eligible = score["status"] == "eligible" and separate is None
            status = "eligible" if eligible else "excluded"
            reason = separate or (None if eligible else "weight_coverage_below_80_percent")
            scores.append(dict(ticker=ticker, cik=cik, team=team, status=status,
                               rank_eligible=eligible, exclusion_reason=reason, score=score["score"],
                               available_weight=score["available_weight"], eligible_weight=score["eligible_weight"],
                               coverage=score["coverage"], config_sha256=digest))
            for metric, result in score["metrics"].items():
                row = {key: result.get(key) for key in ("status", "value", "unit", "reason", "points", "weight", "formula_version")}
                metric_rows.append(dict(ticker=ticker, cik=cik, team=team, metric=metric,
                                        valuation_cutoff=CUTOFF, **row, input_refs=result["input_refs"],
                                        input_issues=json.dumps(result["input_issues"], sort_keys=True)))
    return metric_rows, scores, action, market


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", default=Path("data/u02"), type=Path)
    p.add_argument("--universe", default=Path("data/u01/2026-12-09/universe.csv"), type=Path)
    p.add_argument("--work", default=Path("data/u04"), type=Path)
    p.add_argument("--mode", required=True, choices=("smoke", "pilot"))
    args = p.parse_args()
    samples = json.loads(checked_bytes(args.data / "sample.json", SAMPLE_SHA))
    universe = list(csv.DictReader(checked_bytes(args.universe, UNIVERSE_SHA).decode().splitlines()))
    if len(samples) != 30 or len({r["issuer_id"] for r in samples}) != 30 or len(universe) != 503 or len({r["cik"] for r in universe}) != 500:
        raise ValueError("Frozen U01/U02 counts changed")
    config, digest = load_config()
    if digest != CONFIG_SHA or set(EQUITY) != set().union(*(config["teams"][s] for s in TEAMS)):
        raise ValueError("v0.1 design or formula mapping changed")
    if any(set(metrics) != config["teams"][team]["anchors"].keys() for team,metrics in INDIVIDUAL.items()):
        raise ValueError("Group individual metric mapping incomplete")
    if args.mode == "pilot":
        approval = json.loads((args.work / "u03_gate.json").read_bytes())
        if (approval.get("status"), approval.get("config_sha256"), approval.get("baseline")) != ("PASS", digest, BASE):
            raise ValueError("U03 PASS evidence gate missing or invalid")
        hashes = approval["sha256"]
        required = {"smoke/metric_values.csv", "smoke/coverage_report.json",
                    "smoke/corporate_actions_audit.json", "test.log"}
        if required != hashes.keys():
            raise ValueError("Incomplete U03 test, smoke and price audit gate receipts")
        for path in sorted(required):
            checked_bytes(args.work / path, hashes[path])
        code_files = {"scripts/run_u04.py", "scripts/pilot_facts.py", "scripts/pilot_prices.py",
                      "scripts/screen_v01.py", "scripts/screen_metrics.py"}
        if set(approval["code_sha256"]) != code_files:
            raise ValueError("Missing U03 validated code receipts")
        for path in sorted(code_files):
            checked_bytes(Path(path), approval["code_sha256"][path])
    out = args.work / args.mode
    out.mkdir(parents=True, exist_ok=True)
    rows, scores, actions, market = build(args, samples, universe, config, digest)
    summary = {
        "mode": args.mode, "candidates": len(samples), "cutoff": CUTOFF, "metric_rows": len(rows),
        "status_counts": dict(Counter(row["status"] for row in rows)),
        "metrics": {name: dict(Counter(row["status"] for row in rows if row["metric"] == name))
                    for name in EQUITY}, "teams": {},
    }
    for team in TEAMS:
        team_rows = [r for r in scores if r["team"] == team]
        summary["teams"][team] = dict(Counter(r["exclusion_reason"] or "eligible" for r in team_rows))
    summary["pending_groups"] = {team: score_team(config, digest, team, {}) for team in INDIVIDUAL}
    for row in rows:
        row["input_refs"] = json.dumps(row["input_refs"], sort_keys=True, separators=(",", ":"))
    save_csv(out / "metric_values.csv", rows, list(rows[0]))
    save_json(out / "coverage_report.json", summary)
    save_json(out / "corporate_actions_audit.json", actions)
    if args.mode == "pilot":
        save_csv(out / "team_scores.csv", scores, list(scores[0]))
        layer_rows = (dict(ticker=ticker, session=day, **values) for ticker, history in market.items()
                      for day, values in history.items())
        save_csv(out / "price_layers.csv", layer_rows, [
            "ticker", "session", "raw_close", "split_close", "total_return_segment", "daily_total_return",
            "total_return_eligible_for_scoring",
        ])
        ranked = []
        for team in TEAMS:
            entrants = sorted((r for r in scores if r["team"] == team and r["rank_eligible"]),
                              key=lambda r: (-r["score"], r["ticker"]))
            last = None
            for position,row in enumerate(entrants, 1):
                rank = position if row["score"] != last else rank
                ranked.append(dict(rank=rank, **row))
                last = row["score"]
        save_csv(out / "rankings.csv", ranked, ["rank", *scores[0]])
    print(json.dumps({key: summary[key] for key in ("metric_rows", "status_counts", "teams")}, sort_keys=True))


if __name__ == "__main__":
    main()
