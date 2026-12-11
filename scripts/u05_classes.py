"""Scoped issuer cover census with auxiliary public equity classes."""
import csv
from datetime import date
from hashlib import sha256

from lxml import html

from scripts.pilot_facts import LIMIT, evidence
from scripts.pilot_prices import CUTOFF, REVISION, SNAPSHOT
from scripts.run_u04 import sec_review_ref
from scripts.screen_metrics import issuer_market_cap

# Reviewed equity titles/dimensions only. Debt registered on the same cover is excluded.
EXPECTED = {
    "MSFT": {"MSFT": ("common stock", "us-gaap:CommonStockMember", "")},
    "BRK-B": {"BRK.A": ("class a common stock", "us-gaap:CommonClassAMember", "us-gaap:CommonClassAMember"),
              "BRK.B": ("class b common stock", "us-gaap:CommonClassBMember", "us-gaap:CommonClassBMember")},
}


def cover_census(body, symbol):
    tree = html.fromstring(body)
    contexts = {n.attrib["id"]: n for n in tree.xpath('//*[contains(name(),"context") and @id]')}
    titles = {}
    symbols = {}
    shares = {}
    for node in tree.xpath('//*[@name="dei:Security12bTitle" or @name="dei:TradingSymbol" or @name="dei:EntityCommonStockSharesOutstanding"]'):
        context = contexts[node.attrib["contextref"]]
        members = context.xpath('.//*[contains(name(),"explicitmember")]/text()')
        if len(members) > 1:
            raise ValueError("Ambiguous cover security dimension")
        member, text = next(iter(members), ""), " ".join(node.text_content().split())
        name = node.attrib["name"].split(":")[1]
        if name=="EntityCommonStockSharesOutstanding":
            instant, = context.xpath('.//*[contains(name(),"instant")]/text()')
            key = (int(text.replace(",","")) * 10**int(node.get("scale","0")), instant)
            if member in shares and shares[member] != key:
                raise ValueError("Conflicting cover shares")
            shares[member] = key
        elif name=="Security12bTitle":
            titles[member] = text.lower()
        else:
            symbols[member] = text
    equity_members = {m for m,t in titles.items() if any(k in t for k in ("common stock","capital stock","preferred","ordinary share"))}
    if equity_members != {v[1] for v in EXPECTED[symbol].values()} or set(shares) != {v[2] for v in EXPECTED[symbol].values()}:
        raise ValueError("Incomplete equity class census")
    result = {}
    for ticker,(title,member,share_member) in EXPECTED[symbol].items():
        if not titles[member].startswith(title) or symbols.get(member)!=ticker:
            raise ValueError("Class-to-ticker mismatch")
        count,observed = shares[share_member]
        if count <= 0 or not 0 <= (LIMIT.date()-date.fromisoformat(observed)).days <=120:
            raise ValueError("Stale or nonpositive shares")
        result[ticker] = {"shares":count,"observed":observed}
    return result


def recovered_cap(book, work, raw, index_symbols, price_ref):
    folder=work/"evidence"
    if book.symbol not in EXPECTED or not (folder/"market-cap.tsv").exists():
        return None,None
    records={r[0]:r[1:] for r in (line.split() for line in (folder/"market-cap.tsv").read_text().splitlines())}
    if book.symbol not in records:
        return None,None
    acc,url=records[book.symbol]
    if acc not in book.accepted:
        raise ValueError("Cover submission unavailable at cutoff")
    path=folder/f"{book.symbol}-cover.html"
    observed=cover_census(path.read_bytes(),book.symbol)
    prices={}
    auxiliary = folder/"auxiliary-classes.csv"
    quotes = {}
    if auxiliary.exists():
        quotes={r["act_symbol"]:float(r["close"]) for r in csv.DictReader(auxiliary.open()) if r["date"]==SNAPSHOT}
    refs=[]
    for ticker,row in observed.items():
        key=ticker.replace(".","-")
        if key in index_symbols:
            if key not in raw:
                return None,None
            prices[ticker]=raw[key]
            if ticker in quotes and quotes[ticker]!=raw[key]:
                raise ValueError("Primary/auxiliary price mismatch")
            p=dict(price_ref)
        elif ticker in quotes:
            prices[ticker]=quotes[ticker]
            p=dict(price_ref,kind="auxiliary_listed_equity",sha256=sha256(auxiliary.read_bytes()).hexdigest(),
                   tag="ohlcv.close:"+ticker,revision=REVISION,available_at=CUTOFF)
        else:
            return None,None
        row.update(close=prices[ticker],index_member=key in index_symbols)
        refs.extend((p,sec_review_ref(book,path,acc,"dei:EntityCommonStockSharesOutstanding:"+ticker,
                                     date.fromisoformat(row["observed"]),"shares")))
    valuation = issuer_market_cap(observed,{t:(r["close"],r["shares"]) for t,r in observed.items()})
    return evidence(valuation,*refs),dict(accession=acc,url=url,classes=observed,cap=valuation)
