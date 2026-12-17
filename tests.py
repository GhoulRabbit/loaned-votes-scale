"""Small examples that can refute an implementation of the design."""
from datetime import date, timedelta
from itertools import combinations, product
from math import isclose, fsum

from design import nearest, scan, best, sensitivity
from ledger import Row, Meeting


def check():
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
