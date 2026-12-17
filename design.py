"""Diagnostics for scale, benchmark construction and sharp sensitivity bounds."""
from __future__ import annotations

import csv
import math
from collections import defaultdict
from decimal import Decimal
from statistics import median
from typing import NamedTuple

from ledger import BASE, ordinals


def scan(rows, pi=.8, top=32, minimum=8):
    # Chronological observations. Keep all events on one date together.
    obs = [(m, r.loan) for m, r in sorted(rows.items())
           if r.loan > 0 and float(r.loan).is_integer()]
    if len(obs) < 2 * minimum:
        raise ValueError('Not enough whole-share events')
    table = [[math.log((1 - pi) + pi * k) if l % k == 0 else math.log(1 - pi)
              for k in range(1, top + 1)] for m, l in obs]
    cuts = [i for i in range(minimum, len(obs) - minimum + 1)
            if obs[i - 1][0].day != obs[i][0].day]
    return obs, table, cuts


def winner(s):
    b = max(s)
    return s.index(b) + 1, b


def best(table, cuts):
    all_scores = [math.fsum(c) for c in zip(*table)]
    k, score = winner(all_scores)
    left = [0.0] * len(all_scores)
    choices = []
    stop = max(cuts)
    for i, row in enumerate(table, 1):
        left = [x + y for x, y in zip(left, row)]
        if i in cuts:
            a, u = winner(left)
            b, v = winner([x - y for x, y in zip(all_scores, left)])
            choices.append((round(u + v, 10), i, a, b))
        if i == stop:
            break
    # Use the last split among ties. Smaller divisor wins within one segment.
    opt = max(choices)
    return k, score, opt, [c for c in choices if c[0] == opt[0]]


def fitted(book):
    training = {m: r for m, r in book.items() if r.season <= 2025}
    obs, table, cuts = scan(training)
    _, _, (_, i, a, b), _ = best(table, cuts)
    return obs[i-1][0].day, a, b


def divisors(book, fit):
    end, a, b = fit
    out = {}
    for m, r in book.items():
        k = a if m.day <= end else b
        out[m] = k if r.loan > 0 and r.loan % k == 0 else 1
    return out


def nearest(pairs, targets, h, leave_issuer=True):
    """Median ratio among at least h controls, retaining cutoff-day ties."""
    from bisect import bisect_left
    groups = defaultdict(list)
    for m, z in pairs.items():
        groups[m.day].append((m, z))
    days = sorted(groups)
    for m in targets:
        right = bisect_left(days, m.day)
        left = right - 1
        vals = []
        while len(vals) < h and (left >= 0 or right < len(days)):
            lo = (m.day - days[left]).days if left >= 0 else math.inf
            hi = (days[right] - m.day).days if right < len(days) else math.inf
            d = min(lo, hi)
            current = []
            if lo == d:
                current.extend(groups[days[left]])
                left -= 1
            if hi == d:
                current.extend(groups[days[right]])
                right += 1
            for j, z in current:
                if j == m or (leave_issuer and j.security == m.security):
                    continue
                vals.append(z)
        if len(vals) >= h:
            yield m, median(vals), d, len(vals)


def peer(book, other, h=25, *, clean=False, leave_issuer=True):
    keys = sorted(set(book) & set(other))
    control = {m: book[m].vote / other[m].vote for m in keys
               if book[m].loan == other[m].loan == 0}
    targets = [m for m in keys if not clean or other[m].loan == 0]
    return {m: (rate * other[m].total, gap, count)
            for m, rate, gap, count in nearest(control, targets, h, leave_issuer)}


def combine(peers, fn=median, minimum=1):
    pieces = defaultdict(list)
    for p in peers:
        for m, (prediction, _, _) in p.items():
            pieces[m].append(prediction)
    return {m: fn(v) for m, v in pieces.items() if len(v) >= minimum}


class Position(NamedTuple):
    balance: float
    implied: float
    holding: int
    acc: str
    currency_value: str
    loan_value: str


def march(books):
    lookup = {f: {i: m for m, i in ordinals(books[f]).items()} for f in 'SG'}
    snapshots = {'S': {}, 'G': {}}
    with (BASE / 'data/march.csv').open('rt', encoding='ascii', newline='') as f:
        for r in csv.DictReader(f):
            s = r['fund']
            m = lookup[s][int(r['number'])]
            assert str(m.day.year) + '-03-31' == r['as_of']
            assert 4 <= m.day.month <= 6 and m not in snapshots[s]
            value = Decimal(r['usd'])
            balance = Decimal(r['balance'])
            loan = Decimal(r['loan_usd'])
            assert value > 0 and balance > 0 and loan >= 0
            snapshots[s][m] = Position(float(balance), float(loan * balance / value),
                int(r['holding_id']), r['accession'], r['usd'], r['loan_usd'])
    return snapshots


def local_march(book, positions, h=25):
    # Leave the security out. Controls, including the cutoff tie, come
    # from the same year so the estimator cannot bridge different March dates.
    out = {}
    for y in sorted({m.day.year for m in positions}):
        keys = sorted(m for m in positions if m.day.year == y)
        pairs = {m: book[m].vote / positions[m].balance for m in keys
                 if book[m].loan == 0}
        for m, r, gap, count in nearest(pairs, keys, h):
            out[m] = r * positions[m].balance
    return out


def events(book):
    return {m: r for m, r in book.items() if r.loan > 0}


def sensitivity(book, other, estimates, factor):
    # If the upper bound contradicts V already, impose nothing on the row.
    # If tied or looser than V+L, its sharp reduction is zero.
    common = sorted(set(book) & set(other))
    original = math.fsum(book[m].share for m in common)
    reference = math.fsum(other[m].share for m in common)
    reductions = []
    for m in common:
        v, l = book[m].vote, book[m].loan
        if m not in estimates or l <= 0:
            continue
        u = factor * estimates[m]
        if v <= u < v + l:
            reductions.append((book[m].share - (1. - v / u), m))
    reductions.sort(reverse=True)
    n = len(common)
    r = [x for x, _ in reductions]
    path = [(original - math.fsum(r[j:])) / n for j in range(len(r)+1)]
    first = next((i for i, t in enumerate(path) if t >= reference/n), None)
    return dict(n=n, raw=original/n, comparison=reference/n, binding=len(r),
                upper=path[0], first=first, path=path, reductions=reductions)
