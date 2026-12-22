"""Small examples that can refute an implementation of the design."""
from datetime import date, timedelta
from itertools import combinations, product
from math import isclose, fsum

from design import nearest, scan, best, sensitivity
from ledger import Row, Meeting
from fractions import Fraction as F
from decimal import Decimal as D
from blocks import force, affordable, uncovered
from frontier import Position, Pair, point, value, failures, bounds
import csv


def toy_checks():
    assert force(D('100'), D('109.99990'), D('999.99980'))
    assert not force(D('100'), D('110'), D('110'))
    assert not force(D('100'), D('100'), D('1000'))
    assert not force(D('0'), D('0'), D('0'))
    # Two retained blocks with totals 100 and 10 attain the coverage cutoff.
    assert uncovered(D(110),[D(100),D(10)],2,eps=D(0))==0
    assert uncovered(D(110),[D(100),D(9)],2,eps=D(0))==F(1,110)
    assert uncovered(D(200),[D(100)]+[D(10)]*10,11,eps=D(0))==0
    costs = [12,13,2,4,9,5]
    for budget in range(sum(costs)+1):
        assert affordable(costs,budget)==max(len(u) for m in range(len(costs)+1)
            for u in combinations(costs,m) if sum(u)<=budget)

    def pair(a,b,c,d):
        return Pair(Position(a,b),Position(c,d),F(1))
    obs = [pair(10,7,12,0), pair(12,6,10,3),pair(4,20,15,2),pair(8,0,5,30)]
    m = len(obs)
    assert failures([pair(10,1,10,0),pair(10,0,10,1)],F(1),F(1),F(11,10))==set()
    for x,y,c,mode in product((F(1,10),F(1)), (F(1,2),F(5,4)), (F(11,10),F(2)),
                               ('fit','fixed',2,4,'free')):
        best = m+1
        for k in range(m+1):
            for subset in combinations(range(m),k):
                if any(not 1/c <= (s.v+x*s.l)/(i.v+y*i.l) <= c
                       for j,(s,i,q) in enumerate(obs) if j not in subset):
                    continue
                z = F(0)
                for j,(s,i,q) in enumerate(obs):
                    if j in subset and mode=='free':
                        z -= int(i.l>0)
                    else:
                        b = mode if j in subset and isinstance(mode,int) else 1
                        z += value(s,x/b)-value(i,y*b)
                if mode=='fit' or z<=0:
                    best=min(best,k)
        assert point(obs,x,y,c,mode)[0]==best
    # The allowed x-intervals are disjoint. Either strip alone is feasible.
    toy = [Pair(Position(1,1),Position(t,0),F(1)) for t in [2,4]]
    assert bounds(toy,F(41,40),'fit',(F(1),F(1)))['budget']==1


def check_outputs(outputs):
    counts = {r['fund']:r for r in csv.DictReader(outputs['block_summary.csv'].splitlines())}
    for f,n in [('S',306),('I',842)]:
        assert all(int(counts[f][k])==n for k in ['positive_one_block','residual','both'])
    lower = [r for r in csv.DictReader(outputs['uncovered.csv'].splitlines()) if r['fund']=='S']
    assert len(lower)==27 and min(float(r['eleven_min']) for r in lower)>.4971
    assert min(float(r['two_min']) for r in lower)>.088
    by = {}
    for r in csv.DictReader(outputs['minimum_exceptions.csv'].splitlines()):
        a = r['design'],int(r['factor100'])
        z = by.setdefault(a,{})
        assert r['mode'] not in z
        z[r['mode']] = int(r['budget'])
        assert len(r['relaxed'].split())==int(r['budget'])
    assert len(by)==19
    last={}
    for (d,c),r in sorted(by.items()):
        v=[r[k] for k in ['fixed','2','4','10','free','fit']]
        assert v==sorted(v,reverse=True)
        if d in last:
            assert all(i<=j for i,j in zip(v,last[d]))
        last[d]=v
    assert by['25',110]==dict(zip(['fit','fixed','2','4','10','free'],[5,22,13,10,8,5]))
    points=list(csv.DictReader(outputs['rectangle.csv'].splitlines()))
    assert len(points)==4 and min(int(r['min_integer_factor']) for r in points)==251
    assert {r['exempt'] for r in points}=={'3 25 31 43 62'}


def check():
    toy_checks()
    def key(i, sec='X'):
        return Meeting(date(2025, 1, 1) + timedelta(i), sec)

    def row(v, l):
        return Row(v, l, 2025, 'example', 'test', 1)

    rates = {key(0): 500, key(0, 'A'): 4, key(1, 'B'): 1, key(1, 'C'): 2,
             key(3, 'X'): 999, key(4, 'D'): 12, key(2, 'A'): 100}
    assert list(nearest(rates, [key(0)], 2)) == [(key(0), 2, 1, 3)]
    assert not list(nearest(rates, [key(0)], 6))
    left = {key(i, 'Z'): row(v, l) for i, (v, l) in enumerate(
        [(10, 8), (12, 50), (5, 28), (3, 4), (10, 50), (8, 0)])}
    right = {m: row(11, 8) for m in left}
    cap = dict(zip(left, [10, 30, 6, 100, 9, 7]))
    t = sensitivity(left, right, cap, 1.)
    assert t['binding'] == 3
    # Check every exception budget against all subsets of keys.
    for q, answer in enumerate(t['path']):
        values = []
        for exceptions in combinations(left, q):
            upper = []
            for m, r in left.items():
                b = cap[m]
                upper.append(r.share if m in exceptions or b < r.vote else
                             min(r.share, 1-r.vote/b))
            values.append(fsum(upper)/len(upper))
        assert isclose(answer, max(values), abs_tol=1e-13)
    # Explicit search over endpoints and divisor pairs.
    synthetic = {key(i): row(25, l) for i, l in enumerate(
        [9, 27, 9, 9, 9, 45, 11, 11, 22, 11, 33, 11])}
    _, table, cuts = scan(synthetic, top=12, minimum=2)
    result = best(table, cuts)
    b = max((round(fsum(table[t][i-1 if t < q else j-1] for t in range(12)), 10),
             q, i, j) for i, j, q in product(range(1,13), range(1,13), cuts))
    assert b == result[2] and b[1:] == (6, 9, 11)
    # A calendar tie cannot form a cut.
    synthetic[key(5,'Y')] = row(20,18)
    assert 6 not in scan(synthetic, minimum=2)[2]
    for v, l, k in product((1., 17., 43.5), (0., 10., 220.), (1, 9, 11)):
        assert isclose((l/k)/(v+l/k), l/(k*v+l), abs_tol=1e-14)
        assert (l/k > 0) == (l > 0)


if __name__ == '__main__':
    check()
    print('Deterministic tests passed.')
