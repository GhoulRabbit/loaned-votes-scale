"""Complete projection check for small exception budgets, by line intersections."""
from fractions import Fraction as F
from itertools import combinations
from math import gcd, lcm
import frontier
from ledger import csv_text


def line(a, b, c):
    """Clear denominators, preserving the sign of a*x + b*y + c."""
    t = lcm(a.denominator, b.denominator, c.denominator)
    u, v, w = (int(i*t) for i in (a, b, c))
    g = gcd(u, v, w)
    assert g > 0 and (u or v)
    return u//g, v//g, w//g


def strips(obs, c):
    # Both left sides are required to be nonnegative.
    for s, i, q in obs:
        yield (line(s.l, -q*i.l/c, s.v-q*i.v/c),
               line(-s.l, q*i.l*c, q*i.v*c-s.v))


def box(obs, c, k):
    """Any k-feasible point satisfies these bounds by the pigeonhole principle."""
    right = sorted((q*c*i.v-s.v)/s.l for s,i,q in obs if s.l and not i.l)
    top = sorted((s.v*c/q-i.v)/i.l for s,i,q in obs if i.l and not s.l)
    assert 0 <= k < min(len(right),len(top)) and min(right[k],top[k]) > 0
    return right[k],top[k]


def vertices(obs, c, k):
    right, top = box(obs,c,k)
    rules = list(strips(obs,c))
    edges = [edge for r in rules for edge in r]
    edges.extend([line(1,0,0),line(0,1,0),line(-1,0,right),line(0,-1,top)])
    seen = set()
    for (a,b,d),(e,f,g) in combinations(edges,2):
        t = a*f-b*e
        if not t:
            continue
        x,y = b*g-d*f, d*e-a*g
        if t < 0:
            t,x,y = -t,-x,-y
        if x < 0 or y < 0 or x*right.denominator > t*right.numerator or y*top.denominator > t*top.numerator:
            continue
        fail = set()
        for j, ((a1,b1,c1),(a2,b2,c2)) in enumerate(rules,1):
            if a1*x+b1*y+c1*t < 0 or a2*x+b2*y+c2*t < 0:
                fail.add(j)
                if len(fail) > k:
                    break
        if len(fail) <= k:
            pair = F(x,t),F(y,t)
            if pair not in seen:
                seen.add(pair)
                assert {j+1 for j in frontier.failures(obs,*pair,c)} == fail
                yield *pair, fail


def report(obs, c, k):
    # A union of compact convex polygons, one per choice of exempt rows.
    # The reported projections are the extrema, not a claim of connectedness.
    points = sorted(vertices(obs,c,k))
    for r in range(min(len(v[2]) for v in points), k+1):
        kept = [(x,y,z) for x,y,z in points if len(z)<=r]
        xs, ys, sets = zip(*kept)
        assert min(xs)>0 and min(ys)>0
        must, can = set.intersection(*sets), set.union(*sets)
        def gap(x,y):
            return sum(frontier.value(s,x)-frontier.value(i,y) for s,i,_ in obs)
        lo,hi = gap(min(xs),max(ys)),gap(max(xs),min(ys))
        yield dict(factor=str(c),budget=r,vertices=len(kept),
            min_x=str(min(xs)),max_x=str(max(xs)),min_y=str(min(ys)),max_y=str(max(ys)),
            sum_lower=float(lo),sum_upper=float(hi),
            must_miss=' '.join(map(str,sorted(must))),can_miss=' '.join(map(str,sorted(can))))


def rectangle(obs, c):
    """Derive the least-exception rectangle independently of the line sweep."""
    xl, xr, yl, yr = {}, {}, {}, {}
    for j, (s,i,q) in enumerate(obs,1):
        if not i.l:
            xl[j],xr[j] = (q*i.v/c-s.v)/s.l, (c*q*i.v-s.v)/s.l
        if not s.l:
            yl[j],yr[j] = (s.v/(q*c)-i.v)/i.l, (s.v*c/q-i.v)/i.l
    high = {j for j in yl if yl[j]>F(8,5)}
    low = {j for j in yr if yr[j]<F(8,5)}
    assert len(high)==5 and len(low)>=9 and not high & low
    rest = {j:v for j,v in yl.items() if j not in high}
    edges = [max(xl,key=xl.get),min(xr,key=xr.get),max(rest,key=rest.get),min(yr,key=yr.get)]
    assert edges == [50,16,35,18]
    x0,x1,y0,y1 = xl[edges[0]],xr[edges[1]],yl[edges[2]],yr[edges[3]]
    assert 0 < x0 < x1 and 0 < y0 < y1
    points = list(vertices(obs,c,5))
    assert len(points)==4
    assert {(x,y) for x,y,z in points}=={(x,y) for x in [x0,x1] for y in [y0,y1]}
    for x in (x0,x1):
        for y in (y0,y1):
            assert {j+1 for j in frontier.failures(obs,x,y,c)} == high
            inc = sum(frontier.value(s,x)-frontier.value(i,y) for j,(s,i,_) in enumerate(obs,1)
                      if j not in high)
            assert all(s.l==0 for j,(s,i,_) in enumerate(obs,1) if j in high)
            def residual(b):
                return inc-sum(frontier.value(i,y*b) for j,(s,i,_) in enumerate(obs,1) if j in high)
            lo,hi=0,1
            while residual(hi)>0:
                hi *= 2
            while hi>lo+1:
                mid=(lo+hi)//2
                if residual(mid)>0:
                    lo = mid
                else:
                    hi = mid
            assert residual(lo)>0 and residual(hi)<=0
            yield dict(x=str(x),y=str(y),gap_pp=float(100*residual(1)/471),
                       omitted_pp=float(100*inc/466),mean_required=float(inc/5),
                       min_integer_factor=hi,exempt=' '.join(map(str,sorted(high))),
                       large_lower=len(high),small_upper=len(low))


def outputs(books):
    obs = frontier.active(frontier.data(books))
    c = F(11,10)
    return {'projections.csv':csv_text(report(obs,c,8)),
            'rectangle.csv':csv_text(rectangle(obs,c))}
