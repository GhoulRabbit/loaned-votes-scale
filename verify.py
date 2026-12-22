"""Separate verification of the joint minimum-exception table.

This check reads the original vote panel directly. It rebuilds the common
sample and the control medians. For global exclusion it uses a second
subdivision (different cells) and a dynamic program over exception counts.
It imports no other module from the replication package.
"""
import argparse
import csv
import gzip
import hashlib
from collections import defaultdict
from datetime import date
from fractions import Fraction as R
from functools import cache
from pathlib import Path

HERE = Path(__file__).resolve().parent


def reconstruct(path):
    with path.open('rb') as f:
        assert hashlib.file_digest(f, 'sha256').hexdigest() == (
            'aa43a569f6dd0626bfb572d9123cca4c8d7ff54f6736a3409e39affa183e26fb')
    pair = {'S000006983':0,'S000004310':1}
    hist = defaultdict(list)
    with gzip.open(path,'rt',encoding='utf-8-sig',newline='') as stream:
        for row in csv.DictReader(stream):
            f = pair.get(row['series_id'])
            if f is None or not row['cusip'].strip():
                continue
            mk = date.fromisoformat(row['meeting_date']), row['cusip'].strip()
            hist[f,mk].append((R(row['shares_voted']), R(row['shares_on_loan'] or '0'),
                               int(row['season'])))
    s, i = {}, {}
    for (f,m), values in hist.items():
        a, b, year = zip(*values)
        assert len(set(year)) == 1
        if max(a)-min(a) > R(1,10**6) or max(b)-min(b) > R(1000001,10**6):
            continue
        if max(a)+max(b) > 0:
            (s,i)[f][m] = round(100000*max(a)), round(100000*max(b)), year[0]
    keys = sorted(s.keys() & i.keys())
    assert len(keys) == 1471
    return [(m, s[m][0], s[m][1], i[m][0], i[m][1], s[m][2]) for m in keys]


def sample(pairs, tag):
    n = int(tag.split('_')[0])
    ref = [(k,R(a,c)) for k,a,b,c,d,y in pairs if b==d==0 and ('_' not in tag or y==2026)]
    out = []
    for k,a,b,c,d,y in pairs:
        if y != 2026 or b+d == 0:
            continue
        local = sorted((abs((k[0]-z[0]).days), r) for z,r in ref if k[1] != z[1])
        radius = local[n-1][0]
        rates = sorted(t for gap,t in local if gap <= radius)
        q = (rates[(len(rates)-1)//2]+rates[len(rates)//2])/2
        out.append((a,b,c,d,q.numerator,q.denominator))
    assert len(out) == 89
    return out


def check_example(rows, target, c, mode, x, y, ids):
    assert x > 0 and y > 0 and target == len(ids) == len(set(ids))
    assert all(1 <= j <= len(rows) for j in ids)
    gap = R(0)
    for j,(a,b,d,e,q,r) in enumerate(rows,1):
        p = (a+x*b)*r / ((d+y*e)*q)
        if j not in ids:
            assert 1/c <= p <= c
        if mode == 'fit':
            continue
        if mode == 'free' and j in ids:
            gap -= int(e > 0)
        else:
            z = int(mode) if mode.isnumeric() and j in ids else 1
            gap += x*b/(z*a+x*b) - y*z*e/(d+y*z*e)
    assert mode == 'fit' or gap < 0


def exclude(rows, target, factor, mode):
    """Reject all budgets strictly below target on the positive quadrant."""
    unit = 10**10
    inf = 500*unit
    stretch = int(mode) if mode.isnumeric() else 1
    u,v = factor.numerator, factor.denominator
    # Coordinates x=z/(10-10z), y=w/(2-2w). Split both sides at
    # once. Coordinates are rational. Scores are rounded outwards.
    @cache
    def evaluate(which, start, end, denominator):
        div = 10 if which==0 else 2
        values = []
        for s,l,i,j,p,q in rows:
            base, loan = (s,l) if which==0 else (i,j)
            if not loan:
                values.append((base,1,base,1,0,0))
                continue
            lower = base*div*(denominator-start)
            upper = base*div*(denominator-end)
            left, right = loan*start, loan*end
            if which == 0:
                r = left*unit//(lower+left)
                z = left*unit//(lower*stretch+left)
            else:
                r = -((right*unit+upper+right-1)//(upper+right))
                z = -((right*stretch*unit+upper+stretch*right-1)//(upper+right*stretch))
            values.append((lower+left,div*(denominator-start),
                           upper+right,div*(denominator-end),r,z))
        return values

    def closed(a,b,n):
        x = evaluate(0,a,a+1,n)
        y = evaluate(1,b,b+1,n)
        flags, count = [], 0
        for k, (_,_,_,_,p,q) in enumerate(rows):
            lx,dx,hx,ex,_,_ = x[k]
            ly,dy,hy,ey,_,_ = y[k]
            fail = (hx*dy*q*u < ly*ex*p*v or lx*ey*q*v > hy*dx*p*u)
            count += fail
            if count >= target:
                return True
            flags.append(fail)
        if mode == 'fit':
            return False
        if mode == 'fixed':
            return sum(l[4]+r[4] for l,r in zip(x,y)) > 0
        values = [0] + [inf]*(target-1)
        for k, flag in enumerate(flags):
            cost = x[k][4]+y[k][4] if not flag else inf
            alt = -int(rows[k][3]>0)*unit if mode=='free' else x[k][5]+y[k][5]
            values = [min(a1+cost,a2+alt) for a1,a2 in zip(values,[inf]+values)]
        return min(values)>0

    work = [(0,0,1)]
    count = 0
    while work:
        a,b,n = work.pop()
        count += 1
        if not closed(a,b,n):
            if n > 2**48:
                raise RuntimeError(('undecided', mode, target, factor))
            work.extend((2*a+i,2*b+j,n*2) for i in range(2) for j in range(2))
    evaluate.cache_clear()
    return count


def check(cache_dir):
    obs = reconstruct(cache_dir/'votes.csv.gz')
    versions = {t:sample(obs,t) for t in ['10','25','50','25_yr']}
    size, seen = 0, set()
    with (HERE/'results/minimum_exceptions.csv').open(encoding='ascii',newline='') as f:
        for line in csv.DictReader(f):
            mode = line['mode']
            h = line['design']
            c = R(int(line['factor100']),100)
            k = int(line['budget'])
            x,y = R(line['x']),R(line['y'])
            case = h, c, mode
            assert case not in seen and k > 0
            seen.add(case)
            rows = versions[h]
            check_example(rows,k,c,mode,x,y,[int(v) for v in line['relaxed'].split()])
            size += exclude(rows,k,c,mode)
    assert len(seen) == 114
    print('Checked',len(seen),'optima and witnesses with',size,'independent boxes.')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    ap = argparse.ArgumentParser()
    ap.add_argument('--cache',type=Path,default=HERE/'cache')
    check(ap.parse_args().cache)
