"""Independent statement-precision and share-class arithmetic checks."""
from pathlib import Path
from copy import deepcopy
from decimal import Decimal
import json

from lxml import html
from math import isclose

from scripts.reconcile_u04 import filing_fact
from scripts.run_u04 import save_json
from scripts.u05_recovery import ExpandedFacts,recovered_flows
from scripts.pilot_facts import source_receipts
from scripts.run_u04 import latest_sources

def main():
    base=Path('data/u02'); u04=Path('data/u04'); work=Path('data/u05')
    orig=latest_sources(base,u04)
    sample=json.loads((base/'sample.json').read_bytes()); receipts=source_receipts(base)[0]
    rows=[]
    def precise_statement(tree, tag, interval):
        document = deepcopy(tree)
        # Restrict to monetary statement rows presented in millions; rounded narrative
        # repeats of the same tag and duration use another scale and are excluded.
        for node in document.xpath('//*[@name=$tag]',tag="us-gaap:"+tag):
            if node.get("scale","0")!="6" or not node.xpath("ancestor::tr[1]"):
                node.getparent().remove(node)
        return filing_fact(document,"us-gaap:"+tag,*interval)

    cases=[
    ('WMT','ttm_da',['DepreciationAmortizationAndAccretionNet'],('2025-02-01','2026-01-31'),('2026-02-01','2026-10-31'),('2025-02-01','2025-10-31')),
    ('WMT','ttm_interest',['InterestExpenseDebt','FinanceLeaseInterestExpense'],('2025-02-01','2026-01-31'),('2026-02-01','2026-10-31'),('2025-02-01','2025-10-31')),
    ('AMZN','ttm_interest',['InterestExpenseNonoperating'],('2025-01-01','2025-12-31'),('2026-01-01','2026-09-30'),('2025-01-01','2025-09-30')),
    ]
    for sym,k,tags,prior,now,comparison in cases:
     b=ExpandedFacts(base,next(r for r in sample if r['ticker']==sym),receipts)
     actual=recovered_flows(b,orig,u04)[0][k]["value"]
     a_path=u04/'evidence'/f'{sym}-annual.html'
     a=html.parse(str(a_path)); q=html.parse(str(orig[sym][0]))
     independent=sum(precise_statement(a,t,prior)+precise_statement(q,t,now)
                     -precise_statement(q,t,comparison) for t in tags)
     assert isclose(float(independent),actual,rel_tol=1e-12)
     rows.append(dict(issuer=sym,input=k,expected=str(independent),actual=actual,match=True))
    r=json.loads((work/'input_recovery_report.json').read_bytes())['scoped_flow_mapping']
    for sym in ('BRK-B','MSFT'):
     m=r[sym]['market_cap_verified']
     expected=sum(Decimal(str(c['close']))*c['shares'] for c in m['classes'].values())
     assert isclose(float(expected),m['cap'],rel_tol=1e-12)
     rows.append(dict(issuer=sym,input='issuer_market_cap',expected=str(expected),actual=m['cap'],match=True,
                      classes=m['classes'],filing_acc=m['accession']))
    save_json(work/'additional_reconciliation.json',rows)
    print('additional original arithmetic checks',len(rows))


if __name__ == "__main__":
    main()
