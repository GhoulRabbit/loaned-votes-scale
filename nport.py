"""Rebuild the two portfolio extracts from the six pinned SEC data conversions."""
from __future__ import annotations

import argparse
import json
from datetime import date, timedelta
from decimal import Decimal as D
from pathlib import Path

from ledger import BASE, SERIES, INV, source, panel, ordinals, csv_text

REVISION = 'a9ace4083d364415e6e558c3514d9e6aa3519519'
ROOT = 'https://huggingface.co/datasets/trader298/sec-nport/resolve/'
MARCH = BASE / 'data/march.csv'
SECOND = BASE / 'data/other_positions.csv'
QUARTERS = ((2024, 2), (2025, 2), (2026, 2), (2025, 3), (2025, 4), (2026, 1))


def position_date(y, q):
    return date(y, 3*q-2, 1) - timedelta(days=1)


def holdings(cache):
    import duckdb
    files = json.loads((BASE / 'data/nport.json').read_bytes())
    assert len(files) == 24
    db = duckdb.connect(config={'threads': 2, 'memory_limit': '450MB'})
    for y, q in QUARTERS:
        for name in ('SUBMISSION', 'FUND_REPORTED_INFO', 'FUND_REPORTED_HOLDING',
                     'SECURITIES_LENDING'):
            filename = f'{name}_{y}q{q}.parquet'
            info = files[filename]
            p = source(cache, filename, ROOT + REVISION + '/' + info['file'],
                       info['sha256'])
            if p.stat().st_size != info['size']:
                raise ValueError(f'Invalid length {filename}')
            db.read_parquet(str(p.resolve())).create_view(name, replace=True)
        wanted = 'SGI' if q == 2 else 'SI'
        out = db.execute("""
        SELECT f.series_id, s.report_date, s.filing_date, s.accession_number,
               h.holding_id, h.issuer_cusip, h.balance, h.currency_value,
               l.is_loan_by_fund, l.loan_value
          FROM fund_reported_info f
          JOIN submission s USING (accession_number)
          JOIN fund_reported_holding h USING (accession_number)
          LEFT JOIN securities_lending l USING (holding_id)
         WHERE f.series_id IN (?, ?, ?) AND s.report_date = ?
           AND h.unit = 'NS' AND h.currency_code = 'USD'
           AND h.payoff_profile = 'Long' AND h.asset_cat = 'EC'
           AND h.balance > 0
         ORDER BY f.series_id, h.holding_id
        """, [SERIES['S'], SERIES['I'], SERIES['G'] if q == 2 else None,
              position_date(y, q)]).fetchall()
        assert {a[0] for a in out} == {SERIES[f] for f in wanted}
        assert len({a[3] for a in out}) == len(wanted)
        for sid, day, filed, acc, hid, code, balance, value, flag, lv in out:
            if not code or len(code.strip()) != 9 or code.strip() == '000000000':
                continue
            if (flag == 'Y') != (lv is not None and lv > 0):
                raise ValueError('Ambiguous loan amount')
            rec = dict(fund=INV[sid], as_of=day, filed=filed, accession=acc,
                       holding_id=hid, balance=format(balance, 'f'),
                       usd=format(value, 'f'), loan_usd=format(lv or D(0), 'f'))
            yield (INV[sid], y, q, code.strip()), rec
    db.close()


def build(cache):
    books, _ = panel(cache)
    cross = {}
    for f in 'SGI':
        for m, i in ordinals(books[f]).items():
            y, q = m.day.year, (m.day.month-1)//3+1
            if (y, q) in QUARTERS and (q == 2 or f != 'G'):
                cross.setdefault((f, y, q, m.security), []).append(i)
    seen, rows = set(), [[], []]
    for index, record in holdings(cache):
        if index not in cross:
            continue
        if index in seen:
            raise ValueError('Multiple positions for a matched security')
        seen.add(index)
        f, _, q, _ = index
        for i in cross[index]:
            rows[int(q != 2 or f == 'I')].append(dict(number=i, **record))
    return [csv_text(sorted(out, key=lambda x: (x['fund'], x['number']))).encode('ascii')
            for out in rows]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=BASE / 'cache')
    parser.add_argument('--output', type=Path, help='Create a new directory for the two extracts.')
    args = parser.parse_args()
    streams = build(args.cache)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=False)
    for path, s in zip((MARCH, SECOND), streams):
        if args.output:
            (args.output/path.name).write_bytes(s)
        elif path.read_bytes() != s:
            raise ValueError('Holdings verification failed for ' + path.name)
        print(path.name, len(s.splitlines())-1, 'rows')
