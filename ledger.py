"""Pin input bytes and build one position per series, security and meeting day."""
from __future__ import annotations

import csv
import gzip
import hashlib
import math
import os
import urllib.request
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import NamedTuple

BASE = Path(__file__).resolve().parent
SERIES = {'S': 'S000006983', 'I': 'S000004310', 'V': 'S000002839',
          'F': 'S000006027', 'G': 'S000053058'}
INV = {v: k for k, v in SERIES.items()}
REV = 'e4dd80bd5ef2c49f3ac5e623cf69ec7146682633'
PANEL = ('https://raw.githubusercontent.com/slriggss/proxy-voting-panel/'
         + REV + '/data/votes.csv.gz')
SHA = 'aa43a569f6dd0626bfb572d9123cca4c8d7ff54f6736a3409e39affa183e26fb'


def checksum(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def source(cache, name, url, digest):
    cache = Path(cache)
    p = cache / name
    if not p.exists():
        cache.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + '.part')
        request = urllib.request.Request(url, headers={
            'User-Agent': 'GhoulRabbit academic fund research (github.com/GhoulRabbit)'})
        with urllib.request.urlopen(request, timeout=150) as inp, tmp.open('wb') as out:
            while b := inp.read(1024 * 1024):
                out.write(b)
        if checksum(tmp) != digest:
            raise ValueError(f'Invalid downloaded source {name}')
        os.replace(tmp, p)
    if checksum(p) != digest:
        raise ValueError(f'Invalid source {name}')
    return p


class Meeting(NamedTuple):
    day: date
    security: str


class Row(NamedTuple):
    vote: float
    loan: float
    season: int
    issuer: str
    accession: str
    n: int

    @property
    def total(self):
        return self.vote + self.loan

    @property
    def share(self):
        return self.loan / self.total


def panel(cache, strict=False):
    raw = defaultdict(list)
    audit = {s: Counter() for s in SERIES}
    p = source(cache, 'votes.csv.gz', PANEL, SHA)
    with gzip.open(p, 'rt', encoding='utf-8-sig', newline='') as f:
        for a in csv.DictReader(f):
            fund = INV.get(a['series_id'])
            if not fund:
                continue
            audit[fund]['rows'] += 1
            if not a['cusip'].strip():
                audit[fund]['no_code'] += 1
                continue
            k = Meeting(date.fromisoformat(a['meeting_date']), a['cusip'].strip())
            raw[fund, k].append((float(a['shares_voted']),
                                 float(a['shares_on_loan'] or 0),
                                 int(a['season']), a['issuer'], a['accession']))
    books = {f: {} for f in SERIES}
    for (f, m), pairs in sorted(raw.items()):
        c = audit[f]
        c['keys'] += 1
        v, l, y, names, acc = zip(*pairs)
        if len(set(y)) != 1 or len(set(acc)) != 1:
            raise ValueError('Ambiguous filing')
        if not all(x >= 0 and math.isfinite(x) for x in v + l):
            raise ValueError('Nonfinite or negative shares')
        if max(v) - min(v) > 1e-6:
            c['vote_range'] += 1
            continue
        if max(l) - min(l) > (1e-6 if strict else 1.000001):
            c['loan_range'] += 1
            continue
        if max(v) + max(l) == 0:
            c['empty'] += 1
            continue
        row = Row(max(v), max(l), y[0], names[0], acc[0], len(pairs))
        books[f][m] = row
        c['keep'] += 1
        c['loan'] += int(row.loan > 0)
        c['one_share'] += int(max(l) > min(l) + 1e-6)
    return books, audit


def ordinals(book):
    return {m: j for j, m in enumerate(sorted(book), 1)}


def csv_text(rows):
    import io
    rows = list(rows)
    buf = io.StringIO(newline='')
    w = csv.DictWriter(buf, fieldnames=rows[0].keys(), lineterminator='\n')
    w.writeheader()
    for row in rows:
        w.writerow({k: (format(x, '.10f') if isinstance(x, float) else x)
                    for k, x in row.items()})
    return buf.getvalue()
