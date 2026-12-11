"""Scoped, accession-bound U05 evidence improvements."""
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from pathlib import Path
import re

from lxml import html

from scripts.pilot_facts import IssuerFacts, LIMIT, FLOW_KEYS, evidence
from scripts.run_u04 import sec_review_ref
from scripts.normalize_u02_sec import contexts, quarters


def apple_q4(body, year):
    doc = html.fromstring(body)
    for table in doc.xpath("//table"):
        rows = table.xpath(".//tr")
        labels = [" ".join(row.text_content().split()) for row in rows]
        if not any("Three Months Ended" in label and "Twelve Months Ended" in label for label in labels[:5]):
            continue
        match = re.search(r"September\s+(\d{1,2}),\s*" + str(year), " ".join(labels[:5]))
        if not match:
            continue
        for i, label in enumerate(labels[:-2]):
            if label.strip() != "Earnings per share:":
                continue
            cells = [" ".join(x.text_content().split()) for x in rows[i+2].xpath("./td")]
            cells = [x for x in cells if x and x != "$"]
            if len(cells) != 5 or cells[0] != "Diluted":
                raise ValueError("Earnings statement diluted Q4/FY layout changed")
            return date(year,9,int(match[1])), Decimal(cells[1]), Decimal(cells[3])
    raise ValueError("Reviewed Apple three-month diluted EPS row missing")


class ExpandedFacts(IssuerFacts):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.q4_refs = {}

    def ref(self, row, tag, unit, method=None, taxonomy="us-gaap"):
        if row["accession"] in self.q4_refs and tag == "EarningsPerShareDiluted":
            return dict(self.q4_refs[row["accession"]], method="reported_standalone_q4_diluted_eps",
                        reported_value=str(row["value"]))
        return super().ref(row, tag, unit, method, taxonomy)

    def eps_history(self, first_session, basis, horizon=LIMIT):
        result = super().eps_history(first_session,basis,horizon)
        refs = iter(result["refs"])
        for entry in result.get("value", []):
            sources = [next(refs) for _ in entry["source_acceptances"]]
            entry["source_accessions"] = [{"accession":r["accession"], "period_end":r["period_end"],
                                           "sha256":r["sha256"]} for r in sources]
        return result

    def add_apple_q4(self, folder):
        if self.symbol != "AAPL" or not (folder/"apple-exhibits.tsv").exists():
            return []
        recent = self.submissions["filings"]["recent"]
        index = {a:i for i,a in enumerate(recent["accessionNumber"])}
        approved = []
        tag = "EarningsPerShareDiluted"
        unit = "USD/shares"
        observations = self.facts[tag]["units"][unit]
        for row in (folder/"apple-exhibits.tsv").read_text().splitlines():
            accession, url = row.split()
            i = index[accession]
            accept = datetime.fromisoformat(recent["acceptanceDateTime"][i])
            filed = recent["filingDate"][i]
            if accept > LIMIT or recent["form"][i] != "8-K" or "2.02" not in recent["items"][i]:
                raise ValueError("Apple exhibit submission provenance invalid")
            body = (folder/f"{accession}-ex.html").read_bytes()
            end, q4, annual = apple_q4(body, int(filed[:4]))
            possible = [d for d in self.periods if 70 <= (end-d).days <= 110]
            if not possible or not any(
                r["end"] == str(end) and r.get("start","") < str(end - timedelta(days=300))
                and Decimal(str(r["val"])) == annual for r in observations if r["accn"] in self.accepted
            ):
                raise ValueError("Apple Q4 window or cross-checked FY diluted EPS disagrees")
            start = max(possible)+timedelta(days=1)
            self.accepted[accession] = (accept,end,"8-K",filed)
            observations.append(dict(start=str(start),end=str(end),form="8-K",filed=filed,accn=accession,val=q4))
            ref = dict(kind="edgar_exhibit", cik=self.cik, accession=accession, tag="reported_diluted_EPS",
                       unit=unit, period_start=str(start),period_end=str(end),available_at=accept.isoformat(),
                       revision=accession,sha256=sha256(body).hexdigest(), url=url,
                       submissions_sha256=self.digests["submissions"])
            self.q4_refs[accession] = ref
            approved.append(ref)
        return approved


def row_label(path, tag, prefix):
    doc = html.parse(str(path))
    for node in doc.xpath('//*[@name=$tag]', tag=f"us-gaap:{tag}"):
        tr = node.xpath("ancestor::tr[1]")
        if tr and " ".join(tr[0].text_content().split()).lower().startswith(prefix.lower()):
            return True
    return False


def audited_ttm(book, components, reviews):
    """Only additive cash/expense measures; require original comparable YTD to agree."""
    end = book.periods[-1] if book.periods else None
    if not end or len(book.fiscal_ends) < 2:
        return None
    values, refs = [], []
    annual_end = book.fiscal_ends[-1]
    previous_end = book.fiscal_ends[-2]
    annual_start = previous_end + timedelta(days=1)
    for tag in components:
        rows = book.cache_contexts(tag,"USD")
        annual = rows.get((annual_start,annual_end))
        if annual is None:
            return None
        if end == annual_end:
            chosen = [annual]
            value = annual["value"]
        else:
            ytd = rows.get((annual_end+timedelta(days=1),end))
            prior = [(span, record) for span,record in rows.items()
                     if span[0]==annual_start and abs((span[1]-span[0]).days-(end-annual_end- timedelta(days=1)).days)<=7
                     and span[1] < annual_end]
            candidates = [r for _,r in prior]
            if not ytd or len(candidates)!=1:
                return None
            comparison = candidates[0]
            # If comparative data was re-presented, check the originally available corresponding fact.
            raw = book.facts.get(tag,{}).get("units", {}).get("USD",[])
            earlier_filings = {a: rec for a,rec in book.accepted.items()
                               if rec[0] <= book.accepted[annual["accession"]][0]}
            earlier = contexts(raw, earlier_filings)[0].get(prior[0][0])
            if not earlier or earlier["value"] != comparison["value"]:
                return None
            chosen = [annual,ytd,comparison,earlier]
            value = annual["value"] + ytd["value"] - comparison["value"]
        if value < 0:
            return None
        values.append(value)
        refs.extend(book.ref(r,tag,"USD","FY_plus_current_YTD_minus_comparable_YTD") for r in chosen)
    return evidence(float(sum(values)), *refs, *reviews)


def recovered_flows(book, originals, work):
    result, proofs = {}, []
    original = originals.get(book.symbol)
    if not original:
        return result,proofs
    # For the scoped recovery paths, independently inspect exact labels on each cited issuer report.
    definitions = {
        "AMZN": (("ttm_interest", ("InterestExpenseNonoperating",), ("Interest expense",)),),
        "HD": (("ttm_interest", ("InterestExpenseNonoperating",), ("Interest expense",)),),
        "WMT": (("ttm_da", ("DepreciationAmortizationAndAccretionNet",), ("Depreciation and amortization",)),
                ("ttm_interest", ("InterestExpenseDebt","FinanceLeaseInterestExpense"), ("Debt","Finance lease"))),
    }
    path, acc = original
    if acc not in book.accepted:
        return result,proofs
    for key,tags,labels in definitions.get(book.symbol, ()):
        reports = [(path,acc,labels)]
        annual_path = work / "evidence/WMT-annual.html"
        if book.symbol == "WMT" and annual_path.exists():
            reports.append((annual_path,"0000104169-26-000055",
                            ("Debt","Interest on lease obligations") if key=="ttm_interest" else labels))
        reviewed=[]
        for report, accession, prefixes in reports:
            if accession not in book.accepted or not all(row_label(report,t,lab) for t,lab in zip(tags,prefixes)):
                break
            reviewed.extend(sec_review_ref(book,report,accession,f"us-gaap:{t}",book.accepted[accession][1],"USD")
                            for t in tags)
        else:
            proofs.extend(reviewed)
            candidate = audited_ttm(book,tags,reviewed)
            if candidate:
                result[key] = candidate
    return result,proofs
