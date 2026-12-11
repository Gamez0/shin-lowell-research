"""Point-in-time SEC inputs for the fixed issuer sample."""
from datetime import date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
import json
from functools import lru_cache

from scripts.check_u02_coverage import FLOW
from scripts.normalize_u02_sec import ANNUAL, contexts, filings_as_of, quarters
from scripts.pilot_prices import CUTOFF, checked_bytes

# The cash-flow statement identifies this broader concept as capital expenditures for these issuers.
CAPEX_REVIEWED = {
    "HD": ("PaymentsToAcquireProductiveAssets", "capital expenditures"),
    "AMZN": ("PaymentsToAcquireProductiveAssets", "purchases of property and equipment"),
}
FLOW_KEYS = {
    "revenue": FLOW["revenue"],
    "ebit": FLOW["operating_income"],
    "gross_profit": FLOW["gross_profit"],
    "cfo": FLOW["cfo"],
    "capex": FLOW["capex"],
    "shares": FLOW["diluted_shares"],
    "eps": ("EarningsPerShareDiluted",),
    "da": ("DepreciationDepletionAndAmortization",),
    "interest": ("InterestExpenseNonOperating", "InterestAndDebtExpense", "InterestExpense"),
}
UNITS = {"shares": "shares", "eps": "USD/shares"}
LIMIT = datetime.fromisoformat(CUTOFF)


def evidence(value, *refs):
    return {"value": value, "refs": list(refs)}


def unavailable(reason, refs=()):
    return {"reason": reason, "refs": list(refs)}


def combine(values, fn, reason):
    refs = [ref for v in values for ref in v.get("refs", [])]
    if not all("value" in v for v in values):
        return unavailable(reason, refs)
    return evidence(fn(*(v["value"] for v in values)), *refs)


class IssuerFacts:
    def __init__(self, root, issuer, receipts, capex_verified=None):
        self.symbol = issuer["ticker"]
        self.cik = issuer["issuer_id"]
        records = {}
        self.digests = {}
        for kind in ("companyfacts", "submissions"):
            self.digests[kind] = receipts[self.cik, kind]["sha256"]
            body = checked_bytes(root / "sec" / self.cik / f"{kind}.json", self.digests[kind])
            records[kind] = json.loads(body, parse_float=Decimal)
            if int(records[kind]["cik"]) != int(self.cik):
                raise ValueError("Issuer CIK mismatch")
        self.facts = records["companyfacts"]["facts"].get("us-gaap", {})
        self.dei = records["companyfacts"]["facts"].get("dei", {})
        self.submissions = records["submissions"]
        self.accepted = filings_as_of(self.submissions, LIMIT)
        self.periods, self.fiscal_ends = self.period_calendar(self.accepted)
        self.capex_verified = capex_verified
        self.sic = int(self.submissions["sic"] or 0)

    def industry(self, sector):
        if 6000 <= self.sic < 6100:
            return "bank_policy_pending"
        if 6300 <= self.sic < 6400:
            return "insurance_policy_pending"
        if sector == "Real Estate" and self.sic == 6798:
            return "reit_policy_pending"
        return None

    @staticmethod
    def period_calendar(accepted):
        return (sorted({row[1] for row in accepted.values() if not row[2].endswith("/A")}),
                sorted({row[1] for row in accepted.values() if row[2] in ANNUAL}))

    def ref(self, row, tag, unit, method=None, taxonomy="us-gaap"):
        return dict(kind="edgar", cik=self.cik, accession=row["accession"], tag=f"{taxonomy}:{tag}",
                    unit=unit, period_start=row.get("start"), period_end=row["end"],
                    available_at=row["accepted_at"], revision=row["accession"],
                    sha256=self.digests["companyfacts"], submissions_sha256=self.digests["submissions"],
                    reported_value=str(row["value"]), method=method)

    @lru_cache(maxsize=None)
    def cache_contexts(self, tag, unit):
        return contexts(self.facts.get(tag, {}).get("units", {}).get(unit, []), self.accepted)[0]

    def concepts(self, key):
        if key == "capex" and self.capex_verified:
            return (*FLOW_KEYS[key], CAPEX_REVIEWED[self.symbol][0])
        return FLOW_KEYS[key]

    def annual(self, key, count):
        ends = self.fiscal_ends[-count - 1:]
        if len(ends) != count + 1 or any(not 330 <= (b - a).days <= 400 for a,b in zip(ends, ends[1:])):
            return unavailable("incomplete_fiscal_year_calendar")
        unit = UNITS.get(key, "USD")
        for tag in FLOW_KEYS[key]:
            rows = self.cache_contexts(tag, unit)
            series = [rows.get((a + timedelta(days=1), b)) for a,b in zip(ends, ends[1:])]
            if all(series):
                if key == "capex" and any(r["value"] < 0 for r in series):
                    continue
                refs = [self.ref(r, tag, unit, "annual") for r in series]
                if key == "capex" and tag not in FLOW_KEYS["capex"]:
                    refs.append(self.capex_verified)
                return evidence([float(r["value"]) for r in series], *refs)
        return unavailable(f"incomplete_annual_{key}")

    def quarterly(self, key, count):
        ends = self.periods[-count - 1:]
        if len(ends) != count + 1:
            return unavailable("incomplete_quarter_calendar")
        unit = UNITS.get(key, "USD")
        best = []
        for tag in self.concepts(key):
            rows = quarters(ends, self.fiscal_ends, self.cache_contexts(tag, unit))
            refs = [self.ref(r, tag, unit, q.get("method", q["status"]))
                    for q in rows for r in q.get("inputs", [])]
            if len(refs) > len(best):
                best = refs
            if all(q["status"] == "ok" and (key != "capex" or q["value"] >= 0) for q in rows):
                if key == "capex" and tag not in FLOW_KEYS["capex"]:
                    refs.append(self.capex_verified)
                return evidence([float(q["value"]) for q in rows], *refs)
        return unavailable(f"incomplete_quarter_chain:{key}", best)

    def point(self, tags, unit, target, namespace="us-gaap", covering=False):
        if not target:
            return unavailable("no_accepted_report_period")
        facts = self.facts if namespace == "us-gaap" else self.dei
        for tag in tags:
            valid = []
            for r in facts.get(tag, {}).get("units", {}).get(unit, []):
                filing = self.accepted.get(r["accn"])
                if not filing or "start" in r or r["filed"] != filing[3] or r["form"] != filing[2]:
                    continue
                end, filed = date.fromisoformat(r["end"]), date.fromisoformat(filing[3])
                if (end != target if not covering else not (target <= end <= filed and (LIMIT.date()-end).days <= 120)):
                    continue
                value = Decimal(str(r["val"]))
                if value.is_finite():
                    valid.append((end, filing[0], r["accn"], value))
            if not valid:
                continue
            end, stamp, _, _ = max(valid)
            chosen = [row for row in valid if row[:2] == (end, stamp)]
            if len({row[3] for row in chosen}) != 1:
                return unavailable("conflicting_latest_instant")
            _, _, acc, value = max(chosen)
            row = dict(accession=acc, accepted_at=stamp.isoformat(), end=str(end), value=value)
            return evidence(float(value), self.ref(row, tag, unit, "instant", namespace))
        return unavailable("verified_instant_not_found:" + "/".join(tags))

    def eps_history(self, first_session, basis, horizon=LIMIT):
        # EPS is nonadditive across YTD periods with different diluted denominators.
        # Only four direct standalone quarters or one directly reported annual EPS are used.
        tag = FLOW_KEYS["eps"][0]
        observations = self.facts.get(tag, {}).get("units", {}).get("USD/shares", [])
        if not observations:
            return unavailable("diluted_eps_tag_missing")
        active_stamps = sorted({v[0] for v in self.accepted.values() if v[0] <= horizon})
        snapshots, refs = [], []
        for stamp in active_stamps:
            filings = {key: v for key,v in self.accepted.items() if v[0] <= stamp}
            ends, annual = self.period_calendar(filings)
            if not ends:
                continue
            end = ends[-1]
            selected, _ = contexts(observations, filings)
            inputs = []
            if end in annual and len(annual) >= 2:
                row = selected.get((annual[-2] + timedelta(days=1), end))
                if row and 330 <= (end - annual[-2]).days <= 400:
                    inputs = [row]
            if not inputs and len(ends) >= 5:
                ends = ends[-5:]
                if all(70 <= (b-a).days <= 110 for a,b in zip(ends, ends[1:])):
                    direct = [selected.get((a + timedelta(days=1), b)) for a,b in zip(ends, ends[1:])]
                    if all(direct):
                        inputs = direct
            value = float(sum(r["value"] for r in inputs)) if inputs else None
            snapshots.append(dict(available_at=stamp, period_end=end, eps=value, basis=basis,
                                  source_acceptances=[datetime.fromisoformat(r["accepted_at"]) for r in inputs]))
            refs.append([self.ref(r, tag, "USD/shares", "pit_ttm_eps") for r in inputs])
        if not snapshots:
            return unavailable("no_pit_eps_snapshots")
        keep = max([i for i,r in enumerate(snapshots) if r["available_at"] <= first_session], default=0)
        return evidence(snapshots[keep:], *(ref for group in refs[keep:] for ref in group))


def source_receipts(root):
    body = (root / "sec-manifest.json").read_bytes()
    receipts = {(r["cik"],r["resource"]):r for r in json.loads(body)}
    if len(receipts) != 60:
        raise ValueError("Expected fixed 60 SEC receipts")
    return receipts, sha256(body).hexdigest()
