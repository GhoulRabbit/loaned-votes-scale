"""Scale checks for the comparator and a two-sided sensitivity calculation."""
import csv
from collections import defaultdict
from datetime import date
from decimal import Decimal as D
from statistics import median, mean
from math import gcd
from functools import reduce
from design import fitted, divisors, nearest, peer, combine, sensitivity
from ledger import ordinals, csv_text
from nport import SECOND, position_date


def snapshots(books):
    indices = {s: {n:k for k,n in ordinals(books[s]).items()} for s in 'SI'}
    positions = defaultdict(dict)
    with SECOND.open(encoding='ascii', newline='') as fp:
        for r in csv.DictReader(fp):
            s = r['fund']
            m = indices[s][int(r['number'])]
            y, q = m.day.year, (m.day.month-1)//3+1
            assert r['as_of'] == str(position_date(y, q))
            assert (q == 2 and s == 'I') or (q != 2 and books[s][m].season == 2026)
            balance, usd, lent = map(D, (r['balance'], r['usd'], r['loan_usd']))
            assert balance > 0 and usd > 0 and lent >= 0
            group = positions[s, y, q]
            assert m not in group
            group[m] = float(balance), float(balance*lent/usd)
    return positions


def local(book, group, h=25):
    """Nearest zero-loan controls in the same quarter, excluding the security."""
    controls = {m:book[m].vote/group[m][0] for m in group if book[m].loan == 0}
    out = {}
    for m in sorted(group):
        n = min(h, sum(m.security != k.security for k in controls))
        if n == 0:
            continue
        (_, r, gap, size), = nearest(controls, [m], n)
        out[m] = r*group[m][0], gap, size
    return out


def summarize(book, keys, est, f, period, benchmark, screen, snaps=None):
    assert keys
    def loss(m, d):
        r = book[m]
        return abs((r.vote+r.loan/d)/est[m]-1)
    def profile(d):
        return median(loss(m,d) for m in keys)
    lc = 2 if f == 'I' else 11
    profiles = {j:profile(j) for j in range(1,17)}
    return dict(fund=f, sample=period, comparison=benchmark, screen=screen,
                n=len(keys), raw=profile(1), divisor2=profile(2), divisor3=profile(3),
                divisor9=profile(9), divisor11=profile(11),
                improved=sum(loss(m,lc)<loss(m,1) for m in keys),
                implied=median((est[m]-book[m].vote)/book[m].loan for m in keys),
                winners=' '.join(str(j) for j,p in profiles.items() if p == min(profiles.values())),
                portfolio_positive=sum(snaps[m][1]>0 for m in keys) if snaps else '',
                loan_direct=sum(abs(book[m].loan-snaps[m][1])<=0.01 and snaps[m][1]>0
                                for m in keys) if snaps else '',
                loan_adjusted=sum(abs(book[m].loan/lc-snaps[m][1])<=0.01 and snaps[m][1]>0
                                  for m in keys) if snaps else '')


def positions(books):
    allpos = snapshots(books)
    off = defaultdict(dict)
    details, summary = [], []
    for (s,y,q), g in sorted(allpos.items()):
        book = books[s]
        p = local(book, g)
        if q != 2:
            off[s].update({m:(est,g[m]) for m,(est,_,_) in p.items()})
        selected = [m for m in sorted(p) if book[m].loan]
        details.append(dict(fund=s, meeting_year=y, meeting_quarter=q,
            eligible=sum(m.day.year==y and (m.day.month-1)//3+1==q and r.loan>0
                         for m,r in book.items()),
            pairs=len(g), loan_pairs=sum(book[m].loan>0 for m in g),
            predictions=len(p), positives=len(selected),
            min_controls=min((p[m][2] for m in selected),default=''),
            max_days=max((p[m][1] for m in selected),default='')))
        est = {m:v[0] for m,v in p.items()}
        for name, keys in [('positive',selected),
                           ('raw_ge_10pct',[m for m in selected if book[m].share >= .10])]:
            if keys:
                summary.append(summarize(book, keys, est, s, f'{y}Q{q}', 'local', name, g))
    for f,pairs in sorted(off.items()):
        positive = [m for m in sorted(pairs) if books[f][m].loan]
        est, g = ({m:p[idx] for m,p in pairs.items()} for idx in (0,1))
        summary.append(summarize(books[f],positive,est,f,'2026_off','local','positive',g))
    f = 'I'
    for ref in 'FV':
        b = books[f]
        pred = {m:u[0] for m,u in peer(b,books[ref]).items()}
        for season in (2024,2025,2026):
            keys = [m for m in sorted(pred) if b[m].season == season and b[m].loan]
            for name, sel in [('positive',keys),
                              ('raw_ge_10pct',[m for m in keys if b[m].share>=.10])]:
                summary.append(summarize(b,sel,pred,f,str(season),ref,name))
    return details, summary


def integers(books):
    for y in (2024, 2025, 2026):
        vals = [r.loan for r in books['I'].values() if r.season == y and r.loan]
        ns = [round(v) for v in vals]
        tail = [n for n in ns if n%100]
        yield dict(season=y, n=len(vals),
                   max_residual=max(abs(n-D(str(v))) for v,n in zip(vals,ns)),
                   even=sum(n%2==0 for n in ns), hundreds=sum(n%100==0 for n in ns),
                   two_hundreds=sum(n%200==0 for n in ns),
                   off_grid=len(tail), off_even=sum(n%2==0 for n in tail),
                   divisor=reduce(gcd,ns), off_divisor=reduce(gcd,tail))


def matched(books):
    s, i = books['S'], books['I']
    d = divisors(s, fitted(s))
    keys = sorted(s.keys() & i.keys())
    def share(r, mult):
        return r.loan/(r.vote*mult+r.loan)
    for y in (2024,2025,2026,0):
        subset = [k for k in keys if not y or s[k].season == y]
        sr = mean(s[k].share for k in subset)
        ir = mean(i[k].share for k in subset)
        sc = mean(share(s[k],d[k]) for k in subset)
        ic = mean(share(i[k],2 if i[k].season==2026 else 1) for k in subset)
        yield dict(year=y, n=len(subset), raw_s=sr, scaled_s=sc, raw_i=ir, scaled_i=ic,
                   raw=sr-ir, s_only=sc-ir, i_only=sr-ic, both=sc-ic,
                   mode='full')
        if y not in (2026,0):
            continue
        # Two conspicuous position shortfalls. An ex post stress test.
        omit = [k for k in subset if (str(k.day), i[k].issuer.upper().strip()) in {
            ('2025-09-16','THE TRADE DESK, INC.'), ('2026-05-21','SERVICENOW, INC.')}]
        assert len(omit) == 2
        sub = [k for k in subset if k not in omit]
        a, b = mean(s[k].share for k in sub), mean(i[k].share for k in sub)
        c = mean(share(s[k],d[k]) for k in sub)
        p = mean(share(i[k],2 if i[k].season==2026 else 1) for k in sub)
        yield dict(year=y,n=len(sub),raw_s=a,scaled_s=c,raw_i=b,scaled_i=p,
                   raw=a-b,s_only=c-b,i_only=a-p,both=c-p,mode='two_removed')


def cap_comparison(books):
    s,i = books['S'],books['I']
    keys = sorted(s.keys() & i.keys())
    pred = combine([peer(s,books[r]) for r in 'VF'], max)
    for f in (100,105,110,115,120,125,130,140):
        z = sensitivity(s,i,pred,f/100)
        ref = mean(i[k].loan/(i[k].vote*(2 if i[k].season==2026 else 1)+i[k].loan)
                   for k in keys)
        first = next((j for j,x in enumerate(z['path']) if x>=ref),None)
        yield dict(factor100=f,upper=z['upper'],raw_i=z['comparison'],half_last_i=ref,
                   tie_raw=z['first'],tie_half=first,one_exception=z['path'][1])


def examples(books):
    """Expose the selected portfolio checks by stable ordinals without security codes."""
    by_id = ordinals(books['I'])
    for (f,y,q),g in sorted(snapshots(books).items()):
        if f!='I':
            continue
        predictions = local(books[f],g)
        for m in sorted(predictions):
            r = books[f][m]
            if r.season!=2026 or not r.loan:
                continue
            est,gap,n = predictions[m]
            balance,implied = g[m]
            yield dict(ordinal=by_id[m],day=m.day,as_of=position_date(y,q),
                       as_reported=r.total/est-1,half=(r.vote+r.loan/2)/est-1,
                       near=int(implied>0 and abs(r.loan/2-implied)<=.01),
                       radius=gap,neighbors=n)


def outputs(books):
    info, summary = positions(books)
    return {'portfolio_checks.csv':csv_text(summary),'portfolio_keys.csv':csv_text(info),
            'rounding.csv':csv_text(integers(books)),'joint.csv':csv_text(matched(books)),
            'cap_comparison.csv':csv_text(cap_comparison(books)),
            'portfolio_details.csv':csv_text(examples(books))}
