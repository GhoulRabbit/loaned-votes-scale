"""Recreate the March holdings check from pinned quarterly SEC tables."""
from __future__ import annotations

import argparse
import json
from datetime import date
from decimal import Decimal as D
from pathlib import Path

from ledger import BASE, SERIES, INV, source, panel, ordinals, csv_text

REVISION = 'a9ace4083d364415e6e558c3514d9e6aa3519519'
ROOT = 'https://huggingface.co/datasets/trader298/sec-nport/resolve/'
MARCH = BASE / 'data/march.csv'


def holdings(cache):
    import duckdb
    files = json.loads((BASE / 'data/nport.json').read_text('utf-8'))
    db = duckdb.connect(config={'threads': 2, 'memory_limit': '450MB'})
    for y in (2024, 2025, 2026):
        for name in ('SUBMISSION', 'FUND_REPORTED_INFO', 'FUND_REPORTED_HOLDING',
                     'SECURITIES_LENDING'):
            filename = f'{name}_{y}q2.parquet'
            info = files[filename]
            p = source(cache, filename, ROOT + REVISION + '/' + info['file'],
                       info['sha256'])
            if p.stat().st_size != info['size']:
                raise ValueError(f'Invalid length {filename}')
            db.read_parquet(str(p.resolve())).create_view(name, replace=True)
        rows = db.execute("""
        SELECT f.series_id, s.report_date, s.filing_date, s.accession_number,
               h.holding_id, h.issuer_cusip, h.balance, h.currency_value,
               l.is_loan_by_fund, l.loan_value
          FROM fund_reported_info f
          JOIN submission s USING (accession_number)
          JOIN fund_reported_holding h USING (accession_number)
          LEFT JOIN securities_lending l USING (holding_id)
         WHERE f.series_id IN (?, ?) AND s.report_date = ?
           AND h.unit = 'NS' AND h.currency_code = 'USD'
           AND h.payoff_profile = 'Long' AND h.asset_cat = 'EC'
           AND h.balance > 0
         ORDER BY f.series_id, h.holding_id
        """, [SERIES['S'], SERIES['G'], date(y, 3, 31)]).fetchall()
        if set(r[0] for r in rows) != {SERIES['S'], SERIES['G']}:
            raise ValueError('Missing fund')
        for sid, day, filed, acc, hid, code, balance, value, flag, lv in rows:
            if (flag == 'Y') != (lv is not None and lv > 0):
                raise ValueError('Ambiguous loan amount')
            x = dict(fund=INV[sid], as_of=day, filed=filed, accession=acc,
                     holding_id=hid, balance=format(balance, 'f'),
                     usd=format(value, 'f'), loan_usd=format(lv or D(0), 'f'))
            yield (INV[sid], y, code), x
    db.close()


def build(cache):
    books, _ = panel(cache)
    cross = {}
    for f in ('S', 'G'):
        for m, i in ordinals(books[f]).items():
            if 4 <= m.day.month <= 6:
                cross.setdefault((f, m.day.year, m.security), []).append(i)
    seen = set()
    out = []
    for key, record in holdings(cache):
        if key not in cross:
            continue
        if key in seen:
            raise ValueError('Multiple positions for a matched security')
        seen.add(key)
        for i in cross[key]:
            out.append(dict(number=i, **record))
    return csv_text(sorted(out, key=lambda x: (x['fund'], x['number'])))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache', type=Path, default=BASE / 'cache')
    p.add_argument('--out', type=Path)
    args = p.parse_args()
    stream = build(args.cache).encode('ascii')
    if args.out:
        args.out.write_bytes(stream)
    elif MARCH.read_bytes() != stream:
        raise ValueError('Holdings verification failed')
    print('Verified March crosswalk,', len(stream.splitlines()) - 1, 'observations.')
