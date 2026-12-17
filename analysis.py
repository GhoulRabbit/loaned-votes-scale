"""Generate the numeric exhibits. All rates are shares, not percentages."""
from __future__ import annotations

import math
from random import Random
from statistics import median

from design import (best, combine, divisors, events, fitted, local_march, march,
                    peer, scan, sensitivity)
from ledger import SERIES


def average(seq):
    seq = list(seq)
    return math.fsum(seq) / len(seq)


def coverage(books, audit):
    rows = []
    for f in SERIES:
        d = dict(fund=f, series=SERIES[f])
        for k in ('rows', 'no_code', 'keys', 'vote_range', 'loan_range',
                  'empty', 'keep', 'loan', 'one_share'):
            d[k] = audit[f][k]
        rows.append(d)
    return rows


def scans(books):
    for f in 'SIF':
        for stop in ([2025, 2026] if f == 'S' else [2026]):
            for pi, cap, lo in [(.8, 32, 8), (.55, 64, 8), (.95, 64, 8),
                                (.8, 16, 12)]:
                keep = {m: r for m, r in books[f].items() if r.season <= stop}
                obs, table, cuts = scan(keep, pi, cap, lo)
                k, score, (value, i, a, b), ties = best(table, cuts)
                yield dict(fund=f, last=stop, pi=pi, cap=cap, minimum=lo,
                           n=len(obs), single=k, before=score, after=value,
                           gain=value-score, first=a, second=b,
                           end=obs[i-1][0].day, next_day=obs[i][0].day,
                           cut_count=len(ties), cuts=' '.join(
                               str(obs[j-1][0].day) for _, j, _, _ in ties))


def shuffles(book, n=999):
    r = Random(172917)
    training = {m: x for m, x in book.items() if x.season <= 2025}
    _, table, cuts = scan(training)
    _, base, (top, *_), _ = best(table, cuts)
    for j in range(n + 1):
        if j:
            r.shuffle(table)
        opt = best(table, cuts)[2][0]
        yield dict(order=j, gain=opt-base, at_least=int(opt >= top))


def errors(r, pred, codes, seq):
    keys = sorted(set(pred) & set(seq))
    raw = [abs(r[m].total / pred[m] - 1) for m in keys]
    alt = [abs((r[m].vote + r[m].loan / codes[m]) / pred[m] - 1)
           for m in keys]
    return dict(n=len(keys), md_raw=median(raw), md_alt=median(alt),
                better=sum(u < v for u, v in zip(alt, raw)),
                worse=sum(u > v for u, v in zip(alt, raw)),
                raw_gt20=sum(x > .2 for x in raw),
                alt_gt20=sum(x > .2 for x in alt),
                raw_gt10=sum(x > .1 for x in raw),
                alt_gt10=sum(x > .1 for x in alt),
                n_overshoot=sum(r[m].loan > pred[m] for m in keys),
                scaled_over=sum(r[m].loan / codes[m] > pred[m] for m in keys))


def regimes(book, fit, codes):
    pos = events(book)
    training = {m for m, r in pos.items() if r.season < 2026}
    early = {m for m in pos if m.day <= fit[0]}
    return dict(positive=set(pos), early=early, late_train=training-early,
                late=set(pos)-early, final=set(pos)-training,
                nine={m for m in pos if codes[m] == 9},
                eleven={m for m in pos if codes[m] == 11},
                kept={m for m in pos if codes[m] == 1},
                zero=set(book)-set(pos))


def breakdown(books, fit):
    for f in 'SGIFV':
        book = books[f]
        codes = divisors(book, fit)
        for label, seq in regimes(book, fit, codes).items():
            if not seq or label not in ('early', 'late_train', 'final', 'positive'):
                continue
            keys = sorted(seq)
            raw = [book[m].share for m in keys]
            alt = [book[m].loan / (codes[m]*book[m].vote+book[m].loan) for m in keys]
            d = dict(fund=f, period=label, n=len(keys),
                     multiple=sum(codes[m] != 1 for m in keys),
                     integer=sum(book[m].loan.is_integer() for m in keys),
                     raw=average(raw), scaled=average(alt))
            for percent in (50, 90, 95, 99):
                d[f'raw_gt{percent}'] = sum(x > percent/100 for x in raw)
                d[f'alt_gt{percent}'] = sum(x > percent/100 for x in alt)
            yield d


def predictors(books, snaps):
    book = books['S']
    base = {p: peer(book, books[p]) for p in 'IVF'}
    pred = {'median': combine(base.values()),
            'VFmax': combine([base['V'], base['F']], max),
            'VFboth': combine([base['V'], base['F']], max, minimum=2),
            'allmax': combine(base.values(), max),
            'march': {m: v.balance for m, v in snaps['S'].items()},
            'march_local': local_march(book, snaps['S'])}
    for p in 'IVF':
        pred[p] = combine([base[p]])
    for h in (10, 50):
        pred[f'median{h}'] = combine([peer(book, books[p], h) for p in 'IVF'])
    pred['zero_peer'] = combine([peer(book, books[p], clean=True) for p in 'IVF'])
    pred['two_weeks'] = combine([{m: z for m, z in base[p].items() if z[1] <= 14}
                                 for p in 'IVF'], minimum=2)
    return pred


def comparisons(books, pred, fit, snaps):
    f = 'S'
    book = books[f]
    code = divisors(book, fit)
    for name, vals in pred.items():
        for label, seq in regimes(book, fit, code).items():
            if set(vals) & seq:
                yield dict(fund=f, method=name, group=label, **errors(book, vals, code, seq))
        for year in (2024, 2025, 2026):
            seq = {m for m in events(book) if m.day.year == year}
            if set(vals) & seq:
                yield dict(fund=f, method=name, group=str(year),
                           **errors(book, vals, code, seq))
    for f in 'GIF':
        book = books[f]
        keys = events(book)
        if f == 'G':
            vals = {m: r.balance for m, r in snaps[f].items()}
            for name, est in [('march', vals), ('march_local', local_march(book, snaps[f]))]:
                for label, seq in [('positive', keys), ('zero', set(book)-set(keys))]:
                    yield dict(fund=f, method=name, group=label, **errors(
                        book, est, divisors(book, fit), seq))
        else:
            refs = [peer(book, books[p]) for p in 'IVF' if p != f]
            for k in [1, 25]:
                codes = {m: k if r.loan % k == 0 else 1 for m, r in book.items()}
                yield dict(fund=f, method='lot'+str(k), group='positive',
                           **errors(book, combine(refs), codes, keys))


def alternative_scales(book, pred, fit):
    sets = regimes(book, fit, divisors(book, fit))
    for label in ('early', 'late_train', 'final', 'late'):
        for method in ('median', 'zero_peer', 'march', 'march_local'):
            for k in range(1, 33):
                # Every loan, with no divisibility filter.
                seq = sets[label]
                x = errors(book, pred[method], dict.fromkeys(seq, k), seq)
                yield dict(group=label, method=method, k=k, n=x['n'],
                           med=x['md_alt'], gt20=x['alt_gt20'])


def paired(books, fit, strict):
    a, b = books['S'], books['I']
    code = divisors(a, fit)
    keys = sorted(set(a) & set(b))
    for season in (0, 2024, 2025, 2026):
        ms = [m for m in keys if not season or a[m].season == season]
        raw = [a[m].share for m in ms]
        other = [b[m].share for m in ms]
        alt = [a[m].loan / (code[m]*a[m].vote + a[m].loan) for m in ms]
        gain = [x-y for x, y in zip(raw, alt)]
        shortfall = math.fsum(other) - math.fsum(alt)
        dec = sorted(gain, reverse=True)
        first = next((j for j in range(len(dec)+1)
                      if math.fsum(dec[:j]) >= shortfall), -1)
        grouped = {}
        for m, x in zip(ms, gain):
            grouped[m.security] = grouped.get(m.security, 0.0) + x
        blocks = sorted(grouped.values(), reverse=True)
        group_first = next((j for j in range(len(blocks)+1)
                            if math.fsum(blocks[:j]) >= shortfall), -1)
        yield dict(strict=int(strict), season=season, n=len(ms),
                   s_positive=sum(x > 0 for x in raw),
                   i_positive=sum(x > 0 for x in other),
                   changed=sum(x != 0 for x in gain),
                   raw=average(raw), alt=average(alt), other=average(other),
                   undo=first, undo_by_security=group_first)


def robustness(book, other, pred):
    for name in ('VFmax', 'VFboth', 'allmax', 'median', 'march', 'march_local'):
        vals = pred[name]
        ctr = [m for m in vals if book[m].loan == 0 and m in other]
        for r in (100, 105, 110, 115, 120, 125, 130, 135, 140, 150, 200):
            t = sensitivity(book, other, vals, r/100)
            reductions = t['reductions']
            blocks = {}
            for v, m in reductions:
                blocks[m.security] = blocks.get(m.security, 0.0) + v
            seq = sorted(blocks.values(), reverse=True)
            q = next((j for j in range(len(seq)+1) if
                      t['raw'] - math.fsum(seq[j:])/t['n'] >= t['comparison']), -1)
            yield dict(method=name, pct=r, n=t['n'], controls=len(ctr),
                       controls_over=sum(book[m].vote > vals[m]*r/100 for m in ctr),
                       positive=sum(book[m].loan > 0 and m in other for m in vals),
                       vote_over=sum(book[m].loan > 0 and m in other and
                           book[m].vote > vals[m]*r/100 for m in vals),
                       binding=t['binding'], bound=t['upper'], other=t['comparison'],
                       first=t['first'], first_by_security=q,
                       upper_1=t['path'][min(1, len(reductions))],
                       upper_5=t['path'][min(5, len(reductions))],
                       upper_6=t['path'][min(6, len(reductions))])


def vote_floors(book, other, pred):
    for b in (100, 99, 97.5, 95, 92.5, 90, 85, 80):
        floors = {m: r._replace(vote=r.vote * b / 100) for m, r in book.items()}
        t = sensitivity(floors, other, pred['VFmax'], 1.20)
        yield dict(vote_pct=b, binding=t['binding'], upper=t['upper'],
                   upper_5=t['path'][5], other=t['comparison'], first=t['first'])


def cases(books, fit, pred, snap):
    # The Pinnacle West series and the early failure are selected in the paper.
    symbols = ('Pinnacle West', 'Ralph Lauren', 'Omnicom', 'Albemarle',
               'The Hershey', 'Pool Corp', 'Revvity', 'Super Micro')
    for f in 'SG':
        codes = divisors(books[f], fit)
        for m, row in events(books[f]).items():
            if not row.issuer.lower().startswith(tuple(x.lower() for x in symbols)):
                continue
            k = codes[m]
            part = snap[f].get(m)
            yield dict(fund=f, meeting=m.day, issuer=row.issuer,
                       accession=row.accession, v=row.vote, l=row.loan, k=k,
                       adjusted=row.loan/k, total=row.vote+row.loan/k,
                       peer=pred['median'].get(m, '') if f == 'S' else '',
                       nport=part.acc if part else '', holding=part.holding if part else '',
                       march=part.balance if part else '',
                       march_value=part.currency_value if part else '',
                       march_loan_value=part.loan_value if part else '',
                       implied=part.implied if part else '')


def outputs(books, audit, strict):
    from ledger import csv_text
    fit = fitted(books['S'])
    snap = march(books)
    pred = predictors(books, snap)
    tables = dict(coverage=coverage(books, audit), scans=scans(books),
        shuffles=shuffles(books['S']), fractions=breakdown(books, fit),
        checks=comparisons(books, pred, fit, snap),
        scales=alternative_scales(books['S'], pred, fit),
        paired=list(paired(books, fit, False))+list(paired(strict, fit, True)),
        frontier=robustness(books['S'], books['I'], pred),
        floors=vote_floors(books['S'], books['I'], pred),
        cases=cases(books, fit, pred, snap))
    return {key + '.csv': csv_text(value) for key, value in tables.items()}
