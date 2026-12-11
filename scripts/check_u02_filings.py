"""Cross-check normalized source inputs against cached issuer iXBRL filings."""
import argparse
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from pathlib import Path

from lxml import html


def numeric_contexts(body):
    tree = html.fromstring(body)
    contexts = {}
    for element in tree.xpath('//*[name()="xbrli:context"]'):
        start = element.xpath('.//*[name()="xbrli:startdate"]/text()')
        end = element.xpath('.//*[name()="xbrli:enddate"]/text()')
        if start and end and not element.xpath('.//*[name()="xbrldi:explicitmember" or name()="xbrldi:typedmember"]'):
            contexts[element.get("id")] = (start[0], end[0])
    units = {node.get("id") for node in tree.xpath('//*[name()="xbrli:unit"]')
             if node.xpath('.//*[name()="xbrli:measure"]/text()') == ["iso4217:USD"]}
    out = set()
    for node in tree.xpath('//*[name()="ix:nonfraction"]'):
        period = contexts.get(node.get("contextref"))
        if not period or node.get("unitref") not in units or node.get("xsi:nil") == "true":
            continue
        try:
            text = "".join(node.text_content().split()).replace(",", "")
            value = Decimal(text) * (10 ** int(node.get("scale", "0")))
            if node.get("sign") == "-":
                value = -value
        except (ValueError, InvalidOperation):
            continue
        out.add((node.get("name", "").lower(), *period, value))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--normalized", type=Path, required=True)
    p.add_argument("--filings", type=Path, required=True)
    args = p.parse_args()
    normalized = json.loads(args.normalized.read_text())
    lookup = {row["issuer"]: row for row in normalized["issuers"]}
    results = []
    for line in (args.filings / "requests.tsv").read_text().splitlines():
        symbol, cik, accession, url = line.split()
        issuer = lookup[symbol]
        if issuer["cik"] != cik:
            raise ValueError(f"Expected registered issuer for {symbol}")
        body = (args.filings / f"{symbol}.html").read_bytes()
        source = numeric_contexts(body)
        expected = set()
        for metric, data in issuer["metrics"].items():
            for quarter in data.get("quarters", []):
                for row in quarter.get("inputs", []):
                    if row["accession"] == accession:
                        expected.add((metric, data["tag"], row["start"], row["end"], row["value"]))
        checked = []
        for metric, tag, start, end, value in sorted(expected):
            hit = (f"us-gaap:{tag}".lower(), start, end, Decimal(value)) in source
            checked.append(dict(metric=metric, tag=tag, start=start, end=end, status="match" if hit else "unmatched"))
        results.append(dict(symbol=symbol, cik=cik, accession=accession, url=url,
                            sha256=sha256(body).hexdigest(), comparisons=checked))
    (args.filings / "comparison.json").write_text(json.dumps(results, indent=2) + "\n")
    print({row["symbol"]: (sum(c["status"] == "match" for c in row["comparisons"]), len(row["comparisons"]))
           for row in results})
    return 0 if all(row["comparisons"] and all(c["status"] == "match" for c in row["comparisons"])
                    for row in results) else 2


if __name__ == "__main__":
    raise SystemExit(main())
