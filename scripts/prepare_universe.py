"""Manually extract local Wikipedia HTML and State Street SPY XLSX for U01."""
import argparse
import csv
import json
import re
from datetime import date
from pathlib import Path

from lxml import html
from openpyxl import load_workbook

from scripts.validate_universe import sha256


def extract_index(path):
    document = html.parse(str(path))
    table, = document.xpath('//table[@id="constituents"]')
    header, *body = table.xpath('./tr|./tbody/tr')

    def cells(row):
        for cell in row.xpath('./th|./td'):
            for note in cell.xpath('.//sup'):
                note.drop_tree()
            yield ' '.join(cell.text_content().split())

    names = list(cells(header))
    columns = dict(ticker='Symbol', company_name='Security', sector='GICS Sector',
                   cik='CIK', date_added='Date added')
    rows = []
    for row in body:
        values = list(cells(row))
        if len(values) != len(names):
            raise ValueError('Unexpected constituent row width')
        fields = dict(zip(names, values))
        rows.append({key: fields[name] for key, name in columns.items()})
    revisions = set(re.findall(r'oldid=(\d+)', ' '.join(document.xpath('//a/@href'))))
    modified = None
    for raw in document.xpath('//script[@type="application/ld+json"]/text()'):
        article = json.loads(raw)
        if isinstance(article, dict) and article.get('@type') == 'Article':
            modified = article.get('dateModified')
            break
    return rows, {'revision_ids': sorted(revisions), 'revision_timestamp': modified}


def extract_spy(path, exclusions):
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = book['holdings'].values
        _, fund, dated, _, header = (next(rows) for _ in range(5))
        if fund[:2] != ('Ticker Symbol:', 'SPY') or dated[0] != 'Holdings:':
            raise ValueError('Unexpected SPY workbook metadata')
        match = re.fullmatch(r'As of (\d{2})-([A-Za-z]{3})-(\d{4})', dated[1])
        if not match:
            raise ValueError('Missing SPY holdings date')
        day, month, year = match.groups()
        months = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()
        as_of = date(int(year), months.index(month) + 1, int(day))
        if header[:4] != ('Name', 'Ticker', 'Identifier', 'SEDOL'):
            raise ValueError('Unexpected SPY workbook columns')
        included, excluded = [], []
        for number, row in enumerate(rows, start=6):
            name, symbol, identifier = row[:3]
            if not any(value is not None for value in row):
                break
            reason = exclusions.get(identifier)
            if reason:
                excluded.append(dict(row=number, ticker=symbol, identifier=identifier,
                                     name=name, reason=reason))
            else:
                included.append(dict(ticker='' if symbol in (None, '-') else symbol))
        if not included or {row['identifier'] for row in excluded} != set(exclusions):
            raise ValueError('Missing holdings or reviewed exclusion did not match')
        return included, {'as_of': as_of.isoformat(), 'excluded': excluded,
                          'holdings_rows': len(included) + len(excluded)}
    finally:
        book.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('index', 'spy', 'out'):
        parser.add_argument('--' + name, required=True, type=Path)
    parser.add_argument('--exclusions', type=Path, help='JSON object of provider identifier to review reason')
    args = parser.parse_args()
    exclusions = json.loads(args.exclusions.read_text()) if args.exclusions else {}
    if not isinstance(exclusions, dict) or not all(isinstance(reason, str) and reason.strip()
                                                  for reason in exclusions.values()):
        parser.error('exclusions must map identifiers to nonempty review reasons')
    hashes = {name: sha256(getattr(args, name)) for name in ('index', 'spy')}
    index, index_meta = extract_index(args.index)
    spy, spy_meta = extract_spy(args.spy, exclusions)
    if hashes != {name: sha256(getattr(args, name)) for name in hashes}:
        raise RuntimeError('Raw source changed during extraction')
    args.out.mkdir(parents=True, exist_ok=False)
    inputs = {}
    for name, rows in [('index', index), ('spy', spy)]:
        path = args.out / (name + '.csv')
        with path.open('w', encoding='utf-8', newline='') as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        inputs[name] = sha256(path)
    provenance = dict(raw_sha256=hashes, input_sha256=inputs, index=index_meta, spy=spy_meta)
    (args.out / 'sources.json').write_text(json.dumps(provenance, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
