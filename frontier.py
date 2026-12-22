"""Finite certificates for two unknown units. All comparisons use integers.

For each trial budget we cover the full strictly positive quadrant by boxes
in compact coordinates. A lower bound is evaluated on the closed box. Only
interior points count as examples. No grid or fitted scale is an assumption.
"""
from fractions import Fraction as F
from functools import lru_cache
from math import gcd
from typing import NamedTuple
from design import nearest


class Position(NamedTuple):
    v: int
    l: int


class Pair(NamedTuple):
    s: Position
    i: Position
    q: F


def tick(v):
    a = round(v * 100000)
    assert abs(v - a / 100000) < 0.000005
    return a


def vector(d, k):
    return Position(tick(d[k].vote), tick(d[k].loan))


def data(books, h=25, years=False):
    s, i = books['S'], books['I']
    ms = sorted(s.keys() & i.keys())
    assert all(s[k].season == i[k].season for k in ms)
    keys = [k for k in ms if s[k].season == 2026]
    controls = {k: F(tick(s[k].vote), tick(i[k].vote))
                for k in (keys if years else ms)
                if s[k].loan == i[k].loan == 0}
    # nearest returns the median of all controls through the last tied day.
    # statistics.median preserves exact rationals when the inputs are Fractions.
    q = {m: r for m, r, _, _ in nearest(controls, keys, h)}
    assert set(q) == set(keys) and all(isinstance(x, F) and x > 0 for x in q.values())
    audit = {m: Pair(vector(s, m), vector(i, m), q[m]) for m in keys}
    assert all(r.s.v > 0 and r.i.v > 0 for r in audit.values())
    return audit


def active(audit):
    return [p for p in audit.values() if p.s.l + p.i.l > 0]


def failures(obs, x, y, c):
    assert x > 0 and y > 0 and c >= 1
    result = set()
    for j, (s, i, q) in enumerate(obs):
        u, v = s.v + x * s.l, q * (i.v + y * i.l)
        if u > v*c or v > u*c:
            result.add(j)
    return result


def value(p, x):
    return x * p.l / (p.v + x * p.l)


def point(obs, x, y, c, mode):
    """Exact budget and signed sum at a specified positive rational pair."""
    must = failures(obs, x, y, c)
    if mode == 'fit':
        return len(must), None, sorted(must)
    ds = [value(s, x) - value(i, y) for s, i, _ in obs]
    if mode == 'fixed':
        z = sum(ds)
        return (len(must) if z <= 0 else len(obs)+1), z, sorted(must)
    if mode == 'free':
        # Keep each reported zero at zero. Other shares may be anywhere in [0,1].
        alt = [-int(p.i.l > 0) for p in obs]
    else:
        assert isinstance(mode, int) and mode > 1
        alt = [value(p.s, x/mode)-value(p.i, y*mode) for p in obs]
    gain = [a-b for a, b in zip(ds, alt)]
    z = sum(ds) - sum(gain[j] for j in must)
    for j in sorted(set(range(len(obs)))-must, key=lambda j: (-gain[j], j)):
        if z <= 0:
            break
        z -= gain[j]
        must.add(j)
    return (len(must) if z <= 0 else len(obs)+1), z, sorted(must)


# At u=n/d in [0,1], a unit x=u/(1-u) gives the total below.
# The case of no loan is constant, including at the infinite endpoint.
def total(p, n, d):
    if not p.l:
        return p.v, 1
    return p.v*(d-n)+p.l*n, d-n


def corners(obs, c, x, y):
    """Try the intersections of nearby linear constraints for a tight optimum."""
    lines = []
    for s, i, q in obs:
        for g in (q/c, q*c):
            a, b, e = s.l, -i.l*g, g*i.v - s.v
            error = abs(a*x+b*y-e) / (s.v+s.l*x)
            lines.append((error, a, b, e))
    close = sorted(lines)[:6]
    for j, (_, a, b, e) in enumerate(close):
        for _, d, f, w in close[:j]:
            den = a*f-b*d
            if den:
                x0, y0 = (e*f-b*w)/den, (a*w-d*e)/den
                if x0 > 0 and y0 > 0:
                    yield x0, y0


def bounds(obs, c, mode, xy, depth_cap=72):
    """Verify minimality given a candidate or refine it by subdivision.

    Coordinates under subdivision are u=x/(1+x), v=y/(1+y).
    The stack stores a rectangle [a,b] x [e,f] with common denominator d.
    The algorithm stops with an error if the depth limit is reached.
    """
    flex = mode == 'free' or (isinstance(mode, int) and mode > 1)
    assert mode in ('fit', 'fixed') or flex
    assert isinstance(c, F) and all(isinstance(t, F) for t in xy)
    best, z, index = point(obs, *xy, c, mode)
    assert best <= len(obs)
    prec = 10**12
    @lru_cache(None)
    def edge(side, n, d):
        totals, ratios = [], []
        for r in obs:
            p = r[side]
            h, k = total(p, n, d)
            totals.append((h, k))
            # Lower rounding for S, upper rounding for I.
            if p.l:
                ratios.append((p.l*n*prec+side*(h-1))//h)
            else:
                ratios.append(0)
        return totals, ratios

    def endpoint(side, n, d):
        z = gcd(n, d)
        return edge(side, n//z, d//z)

    c1, c2 = c.numerator, c.denominator
    cond = [(p.q.denominator*c2, p.q.numerator*c1,
             p.q.denominator*c1, p.q.numerator*c2) for p in obs]
    extremes = [-prec * int(p.i.l > 0) for p in obs]
    def rejected(a, b, e, f, d):
        low_s, ds = endpoint(0, a, d)
        top_i, di = endpoint(1, f, d)
        z = sum(ds)-sum(di)
        if mode == 'fixed' and z > 0:
            return True
        if isinstance(mode, int):
            # u=a/d represents x=a/(d-a). An exceptional pair may instead
            # use x/mode and y*mode. The adverse corner is still (a,f).
            _, bad_s = endpoint(0, a, a+mode*(d-a))
            _, bad_i = endpoint(1, mode*f, mode*f+d-f)
            bottoms = [j-k for j, k in zip(bad_s, bad_i)]
            if sum(bottoms) > 0:
                return True
        else:
            bottoms = extremes
        top_s, _ = endpoint(0, b, d)
        low_i, _ = endpoint(1, e, d)
        count = 0
        w = []
        for j, (ll, lr, hl, hr) in enumerate(cond):
            sn, sd = low_s[j]
            im, id0 = top_i[j]
            sm, st = top_s[j]
            il, it = low_i[j]
            if sn*id0*ll > im*sd*lr or sm*it*hl < il*st*hr:
                count += 1
                if count >= best:
                    return True
                if flex:
                    z -= ds[j]-di[j]-bottoms[j]
            elif flex:
                w.append(ds[j]-di[j]-bottoms[j])
        if flex:
            # Even granting the best-1-count largest optional gains.
            z -= sum(sorted(w, reverse=True)[:best-1-count])
            if z > 0:
                return True
        return False

    visits = leaves = depth = 0
    stack = [(0, 1, 0, 1, 1, 0)]
    while stack:
        a, b, e, f, d, lev = stack.pop()
        visits += 1
        depth = max(depth, lev)
        if best == 0 or rejected(a, b, e, f, d):
            leaves += 1
            continue
        # A refinement may lower the bound sought. Earlier exclusions stay valid.
        t, u = a+b, e+f
        guess = (F(t, 2*d-t), F(u, 2*d-u))
        trial = failures(obs, *guess, c)
        if len(trial) < best:
            k, sign, inds = point(obs, *guess, c, mode)
            if k < best:
                best, z, index, xy = k, sign, inds, guess
                if best == 0 or rejected(a, b, e, f, d):
                    leaves += 1
                    continue
        if lev in (32, 54):
            for near in corners(obs, c, *guess):
                k, sign, inds = point(obs, *near, c, mode)
                if k < best:
                    best, z, index, xy = k, sign, inds, near
            if best == 0 or rejected(a, b, e, f, d):
                leaves += 1
                continue
        if lev >= depth_cap:
            raise RuntimeError(('undecided', mode, str(c), lev, best, float(guess[0]), float(guess[1])))
        if lev % 2 == 0:
            stack.extend([(2*a, t, 2*e, 2*f, 2*d, lev+1),
                          (t, 2*b, 2*e, 2*f, 2*d, lev+1)])
        else:
            stack.extend([(2*a, 2*b, 2*e, u, 2*d, lev+1),
                          (2*a, 2*b, u, 2*f, 2*d, lev+1)])
    assert visits == 2*leaves-1
    assert (best, z, index) == point(obs, *xy, c, mode)
    edge.cache_clear()
    return dict(budget=best, x=str(xy[0]), y=str(xy[1]),
                gap_sum=float(z) if z is not None else '',
                relaxed=' '.join(str(j+1) for j in index),
                leaves=leaves, depth=depth)


def outputs(books):
    import csv
    from ledger import BASE, csv_text, ordinals
    choices = {'25':(25,False), '10':(10,False), '50':(50,False), '25_yr':(25,True)}
    charts, tab, rows = {}, [], []
    ord_s, ord_i = (ordinals(books[t]) for t in 'SI')
    with (BASE/'data/starts.csv').open(encoding='ascii',newline='') as fp:
        for r in csv.DictReader(fp):
            design = r['design']
            if design not in charts:
                charts[design] = data(books, *choices[design])
            panel = charts[design]
            obs = active(panel)
            assert len(obs) == 89 and len(panel) == 471
            c = F(int(r['factor100']), 100)
            mode = int(r['mode']) if r['mode'].isdigit() else r['mode']
            point0 = F(r['x']), F(r['y'])
            opt = bounds(obs, c, mode, point0)
            tab.append(dict(design=design,factor100=r['factor100'],mode=mode,**opt))
    assert len(tab) == len({(t['design'], t['factor100'], t['mode']) for t in tab}) == 114
    j = 0
    for k, (s,i,q) in charts['25'].items():
        yes = bool(s.l+i.l)
        j += int(yes)
        ratio = lambda x,y: float((s.v+x*s.l)/(q*(i.v+y*i.l)))
        rows.append(dict(event=j if yes else '', s_ordinal=ord_s[k], i_ordinal=ord_i[k],
                         date=k.day, s_positive=int(s.l>0), i_positive=int(i.l>0),
                         raw=ratio(1,1), s_only=ratio(F(1,11),1), both=ratio(F(1,11),F(1,2))))
    tests = []
    for d,panel in charts.items():
        act = active(panel)
        ctl = [p for p in panel.values() if p.s.l+p.i.l == 0]
        for a in (101,102,105,110,115,120,125,130,140,150):
            c = F(a, 100)
            tests.append(dict(design=d,factor100=a,n=len(act),zero=len(ctl),
                              zero_miss=len(failures(ctl,F(1),F(1),c)),
                              raw=len(failures(act,F(1),F(1),c)),
                              s_only=len(failures(act,F(1,11),F(1),c)),
                              both=len(failures(act,F(1,11),F(1,2),c))))
    return {'minimum_exceptions.csv':csv_text(tab),'checks_2026.csv':csv_text(rows),
            'ratio_counts.csv':csv_text(tests)}

