"""Verify cached EDGAR receipts and derive dated quarters without filling gaps."""
import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.check_u02_coverage import BALANCE, FLOW, screen_inputs

FORMS = {"10-K", "10-Q", "20-F", "40-F"}
ANNUAL = {"10-K", "20-F", "40-F"}
METRICS = {"revenue": 12, "cfo": 4, "capex": 4, "operating_income": 4}
DAY = timedelta(days=1)


def filings_as_of(submissions, cutoff):
    recent = submissions["filings"]["recent"]
    accepted = {}
    for acc, form, report, stamp, filed in zip(*(recent[key] for key in (
        "accessionNumber", "form", "reportDate", "acceptanceDateTime", "filingDate"
    )), strict=True):
        if form.removesuffix("/A") not in FORMS or not report or not stamp:
            continue
        timestamp = datetime.fromisoformat(stamp)
        if timestamp.tzinfo is None or timestamp > cutoff or date.fromisoformat(report) > cutoff.date():
            continue
        accepted[acc] = (timestamp, date.fromisoformat(report), form, filed)
    return accepted


def contexts(observations, accepted):
    counts = Counter()
    grouped = defaultdict(list)
    for row in observations:
        acc = row["accn"]
        if acc not in accepted:
            counts["accession_unavailable_at_cutoff"] += 1
            continue
        stamp, report, form, filed = accepted[acc]
        if "start" not in row or row["form"] != form or row["filed"] != filed:
            counts["invalid_context"] += 1
            continue
        start, end = date.fromisoformat(row["start"]), date.fromisoformat(row["end"])
        value = Decimal(str(row["val"]))
        if not start <= end <= report or not value.is_finite():
            counts["invalid_context"] += 1
            continue
        grouped[start, end].append((stamp, acc, value, form, filed))
    selected = {}
    for period, candidates in grouped.items():
        stamp = max(row[0] for row in candidates)
        latest = [row for row in candidates if row[0] == stamp]
        if len({row[2] for row in latest}) != 1:
            counts["conflicting_latest_context"] += 1
            continue
        stamp, acc, value, form, filed = max(latest)
        distinct_versions = {row[0] for row in candidates if row[2] == value}
        value_first_seen_at = min(distinct_versions)
        counts["duplicate_observations"] += len(candidates) - len(set(candidates))
        counts["different_prior_values"] += sum(row[2] != value for row in candidates if row[0] < stamp)
        selected[period] = {
            "value": value, "accession": acc, "accepted_at": stamp.isoformat(), "form": form,
            "filed": filed, "start": str(period[0]), "end": str(period[1]),
            "value_first_seen_at": value_first_seen_at.isoformat(),
        }
    return selected, counts


def quarters(ends, fiscal_ends, selected):
    result = []
    for previous, end in zip(ends, ends[1:]):
        start = previous + DAY
        entry = {"start": str(start), "end": str(end)}
        if not 70 <= (end - start).days <= 110:
            result.append(dict(entry, status="non_quarter_period"))
            continue
        direct = selected.get((start, end))
        opening_fiscal = max((d for d in fiscal_ends if d < end), default=None)
        cumulative = None
        if opening_fiscal is not None and opening_fiscal < previous:
            ytd_start = opening_fiscal + DAY
            current_ytd = selected.get((ytd_start, end))
            previous_ytd = selected.get((ytd_start, previous))
            if current_ytd and previous_ytd:
                previous_seen = previous_ytd.get("value_first_seen_at", previous_ytd["accepted_at"])
                if datetime.fromisoformat(previous_seen) <= datetime.fromisoformat(current_ytd["accepted_at"]):
                    cumulative = (current_ytd, previous_ytd)
                elif not direct:
                    result.append(dict(entry, status="incompatible_restatement",
                                       inputs=[current_ytd, previous_ytd]))
                    continue
        if cumulative:
            derived = cumulative[0]["value"] - cumulative[1]["value"]
            if direct and derived != direct["value"]:
                result.append(dict(entry, status="direct_ytd_conflict", inputs=[direct, *cumulative]))
                continue
        if direct:
            result.append(dict(entry, status="ok", method="direct", value=direct["value"], inputs=[direct]))
        elif cumulative:
            result.append(dict(entry, status="ok", method="ytd_difference", value=derived, inputs=cumulative))
        else:
            result.append(dict(entry, status="missing_period_context"))
    return result


def normalize(facts, accepted, sic):
    ends = sorted({row[1] for row in accepted.values() if not row[2].endswith("/A")})
    fiscal_ends = {row[1] for row in accepted.values() if row[2] in ANNUAL}
    output = {}
    for name, needed in METRICS.items():
        if (6000 <= sic < 6100 or 6300 <= sic < 6400) and name == "operating_income":
            output[name] = {"status": "industry_exception", "reason": "financial_sector_operating_income_definition"}
            continue
        if len(ends) < 5:
            output[name] = {"status": "missing_filing_calendar"}
            continue
        best = None
        for tag in FLOW[name]:
            present = facts.get(tag, {}).get("units", {})
            if "USD" not in present:
                continue
            selected, counts = contexts(present["USD"], accepted)
            rows = quarters(ends[-needed - 1:], fiscal_ends, selected)
            if name == "capex":
                for row in rows:
                    if row["status"] == "ok" and row["value"] < 0:
                        row["status"] = "negative_capex_payment"
            ready = sum(row["status"] == "ok" for row in rows)
            candidate = {"status": ("ok" if ready == needed else "missing_filing_calendar"
                                    if len(ends) <= needed else "incomplete_quarter_chain"),
                         "tag": tag, "unit": "USD", "quarters": rows, "quarantine_counts": counts,
                         "ready_quarters": ready}
            if best is None or ready > best["ready_quarters"]:
                best = candidate
            if ready == needed:
                break
        if best is None:
            output[name] = {"status": "missing_supported_usd_tag"}
            continue
        rows = best["quarters"]
        if all(row["status"] == "ok" for row in rows[-4:]):
            best["ttm"] = sum(row["value"] for row in rows[-4:])
        if name == "revenue" and best["status"] == "ok":
            values = [row["value"] for row in rows]
            denominators = sum(values[4:8]), sum(values[3:7])
            if min(denominators) > 0:
                best["acceleration_pp"] = 100 * (
                    sum(values[8:12]) / denominators[0] - sum(values[7:11]) / denominators[1]
                )
            else:
                best["acceleration_status"] = "nonpositive_comparison_revenue"
        output[name] = best
    return output


def annual_as_of(facts, accepted, cutoff):
    tags = {tag for options in (FLOW | BALANCE).values() for tag in options}
    filtered = {}
    for tag in tags & facts.keys():
        units = {}
        for unit, rows in facts[tag]["units"].items():
            eligible = []
            for row in rows:
                filing = accepted.get(row["accn"])
                if filing and row["form"] == filing[2] and row["filed"] == filing[3] and (
                    date.fromisoformat(row["end"]) <= filing[1]
                ):
                    eligible.append(row)
            units[unit] = eligible
        filtered[tag] = {"units": units}
    return screen_inputs(filtered, (cutoff + DAY).isoformat())[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/u02"))
    parser.add_argument("--as-of", required=True, type=date.fromisoformat)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    cutoff = datetime.combine(args.as_of, datetime.strptime("16:00", "%H:%M").time(),
                              ZoneInfo("America/New_York")).astimezone(timezone.utc)
    sample_body = (args.data / "sample.json").read_bytes()
    receipt_body = (args.data / "sec-manifest.json").read_bytes()
    sample = json.loads(sample_body)
    receipts = {(row["cik"], row["resource"]): row for row in json.loads(receipt_body)}
    if len(sample) != 30 or len({row["issuer_id"] for row in sample}) != 30 or len(receipts) != 60:
        raise ValueError("Fixed pilot requires 30 unique issuers and 60 source receipts")
    issuers = []
    for issuer in sample:
        cik = issuer["issuer_id"]
        docs = {}
        for kind in ("submissions", "companyfacts"):
            body = (args.data / "sec" / cik / f"{kind}.json").read_bytes()
            if sha256(body).hexdigest() != receipts[cik, kind]["sha256"]:
                raise ValueError(f"SEC source SHA-256 mismatch: {cik} {kind}")
            docs[kind] = json.loads(body, parse_float=Decimal)
            if int(docs[kind]["cik"]) != int(cik):
                raise ValueError(f"SEC source CIK mismatch: {cik} {kind}")
        facts = docs["companyfacts"]["facts"].get("us-gaap", {})
        accepted = filings_as_of(docs["submissions"], cutoff)
        sic = int(docs["submissions"]["sic"] or 0)
        normalized = normalize(facts, accepted, sic)
        annual = annual_as_of(facts, accepted, args.as_of)
        issuers.append(dict(issuer=issuer["ticker"], cik=cik, metrics=normalized, annual_inputs=annual))
    result = {
        "as_of": cutoff.isoformat(), "sample_sha256": sha256(sample_body).hexdigest(),
        "source_manifest_sha256": sha256(receipt_body).hexdigest(),
        "metric_status": {name: Counter(row["metrics"][name]["status"] for row in issuers) for name in METRICS},
        "ttm_coverage": {name: sum("ttm" in row["metrics"][name] for row in issuers) for name in METRICS},
        "ttm_fcf_inputs": sum(all("ttm" in row["metrics"][name] for name in ("cfo", "capex")) for row in issuers),
        "acceleration_coverage": sum("acceleration_pp" in row["metrics"]["revenue"] for row in issuers),
        "annual_inputs": {key: sum(row["annual_inputs"][key] for row in issuers)
                          for key in issuers[0]["annual_inputs"]},
        "quarter_reasons": {name: Counter(q["status"] for row in issuers
                                         for q in row["metrics"][name].get("quarters", [])) for name in METRICS},
    }
    args.output.write_text(json.dumps(dict(result, issuers=issuers), indent=2, default=str) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
