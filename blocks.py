"""A cross-parser audit. No raw votes, identifiers or proprietary lists are exported."""
import csv
import gzip
import hashlib
import html
import json
import os
import re
import urllib.request
import zipfile
from collections import Counter, defaultdict
from decimal import Decimal as D
from pathlib import Path

from ledger import BASE, INV, checksum, csv_text, source, PANEL, SHA, REV

LOT_REV = '7583d001ce546259f0f6b61bcaea27a77a760c42'
ROOT = 'https://codeload.github.com/lazrexmc/equalshares/zip/'
PARSER = 'https://raw.githubusercontent.com/slriggss/proxy-voting-panel/' + REV + '/scripts/fetch_npx.js'
PARSER_DIGEST = '6e44e70ed9a6515dda80145bbd68ee61364b664905d681e60d9654395c589c47'
SERIES_COUNT = BASE / 'data/series_counts.csv'
LOT_FILES = BASE / 'data/lotfiles.json'
EPS = D('0.00001')


def get_lots(cache):
    assert checksum(LOT_FILES) == '922a81645251ca1d4c38ba196dcd40e3da3bbd4906e7f7523f34f12628929a84'
    manifest = json.loads(LOT_FILES.read_bytes())
    p = Path(cache) / ('equal-' + LOT_REV + '.zip')
    p.parent.mkdir(exist_ok=True, parents=True)
    tmp = p.with_suffix('.part')
    if not p.exists():
        req = urllib.request.Request(ROOT + LOT_REV, headers={
            'User-Agent': 'GhoulRabbit academic fund research (github.com/GhoulRabbit)'})
        with urllib.request.urlopen(req, timeout=150) as inp:
            data = inp.read(20000001)
        if len(data) > 20000000:
            raise ValueError('Unexpected archive size')
        tmp.write_bytes(data)
    out, meta = defaultdict(dict), {}
    with zipfile.ZipFile(p if p.exists() else tmp) as arc:
        for k, digest in manifest.items():
            name = 'equalshares-' + LOT_REV + '/' + k
            if arc.getinfo(name).file_size > 30000000:
                raise ValueError(k)
            b = arc.read(name)
            if hashlib.sha256(b).hexdigest() != digest:
                raise ValueError(k)
            if not k.endswith('.json'):
                continue
            data = json.loads(b, parse_float=D)
            acc = k.split('/')[3]
            if k.endswith('meta.json'):
                assert data['filing']['accession'] == acc
                meta[acc] = data
                continue
            for row in data['records']:
                j = row['seq']
                assert j not in out[acc]
                out[acc][j] = row
    if not p.exists():
        os.replace(tmp, p)
    assert len(meta) == 4 and meta.keys() == out.keys()
    lots = {}
    for acc, rows in out.items():
        a = meta[acc]
        f = INV[a['filing']['series_id']]
        assert f not in lots and a['filing']['period_of_report'] == '2026-06-30'
        assert len(rows) == a['totals']['records'] == max(rows) and min(rows) == 1
        lots[f] = acc, list(rows.values())
    return lots


def key(day, code, desc):
    # The panel resolves named XML entities. Decode any remaining numeric
    # entities before matching to the XML-based lot export.
    text = re.sub(r'&#(?:[xX][0-9a-fA-F]+|\d+);', lambda m: html.unescape(m[0]), desc or '')
    return day, (code or '').strip(), ' '.join(text.split()).lower()


def read_panel(cache):
    path = source(cache, 'votes.csv.gz', PANEL, SHA)
    source(cache, 'fetch_npx.js', PARSER, PARSER_DIGEST)
    out = defaultdict(list)
    with gzip.open(path, 'rt', encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f):
            s = INV.get(r['series_id'])
            y = int(r['season'])
            if s in ('S', 'I') or (y == 2026 and s in ('F', 'V')):
                out[s, y].append(r)
    return out


def force(a, v, m):
    # Leave one hundred-thousandth of a share on each input.
    return (a > EPS and v > EPS and 10*(a-EPS) >= m+EPS
            and 11*(a-EPS) > 10*(v+EPS))


def uncovered(v, sizes, n, eps=EPS):
    """Minimum votes outside a match into the list if >= n blocks survived.

    The largest list entry can cover at most V/(1+(n-1)/10). Allow eps on
    V and on every other entry. Return the possibly negative lower bound as
    *a fraction of V*, with directed conservatism in the input quantities.
    """
    from fractions import Fraction as F
    assert v>eps and sizes and min(sizes)>=0 and n>=2
    cap = sum(sizes)-max(sizes)+eps*(len(sizes)-1)
    return F(n-1,n+9)-F(cap)/F(v-eps)


def audit_lots(panel, lots):
    summaries, meetings, coverage = [], [], []
    for f in 'SIFV':
        acc, items = lots[f]
        groups, rows, peak = defaultdict(list), {}, defaultdict(D)
        for j in items:
            k = key(j['meeting_date'], j['cusip'], j['vote_description'])
            groups[k].append(j)
        for r in panel[f, 2026]:
            assert r['accession'] == acc
            k = key(r['meeting_date'], r['cusip'], r['proposal'])
            assert k not in rows and k[1] and k in groups
            rows[k] = r
            peak[k[:2]] = max(peak[k[:2]], D(r['shares_voted']))
        stats, details = Counter(), defaultdict(list)
        floors = defaultdict(list)
        for k in sorted(rows):
            r = rows[k]
            vs = [D(t['shares_voted'] or 0) for t in groups[k]]
            assert min(vs) >= 0
            a, v, l, m = max(vs), D(r['shares_voted']), D(r['shares_on_loan'] or 0), peak[k[:2]]
            yes = sum(t for t, b in zip(vs, groups[k]) if b['how_voted_raw'] == 'FOR')
            no = sum(t for t, b in zip(vs, groups[k]) if b['how_voted_raw'] in ('AGAINST', 'WITHHOLD'))
            error = max(abs(v-sum(vs)), abs(yes-D(r['shares_for'])), abs(no-D(r['shares_against'])))
            ok = force(a, v, m)
            stats['same'] += abs(v-sum(vs)) <= EPS
            stats['directions'] += error <= EPS
            stats['forced'] += ok
            if l:
                assert a > 0 and v > 0
                w = [D(t['shares_voted']) for t in groups[k] if t['lot_index']>0]
                assert w
                two, eleven = (uncovered(v,w,n) for n in (2,11))
                stats['residual'] += two>0
                stats['cross'] += (two>0 and ok)
                stats['one_lot'] += len(w)==1
                stats['two_lots'] += len(w)==2
                stats['three_lots'] += len(w)==3
                floors[k[:2]].append((two,eleven))
                stats['positive'] += 1
                stats['certified'] += ok
                stats['same_positive'] += abs(v-sum(vs)) <= EPS
                stats['all_three'] += error <= EPS
                details[k[:2]].append((l, a, v, m, ok, len(vs), error))
        for j, (mk, obs) in enumerate(sorted(details.items()), 1):
            ll, aa, vv, mm, good, nn, errors = zip(*obs)
            assert len(set(ll)) == 1
            meetings.append(dict(fund=f, positive_key=j, date=mk[0], proposals=len(obs),
                                 one_block=sum(good), single_lot=sum(n == 1 for n in nn),
                                 min_lot_share=float(min(a/v for a,v in zip(aa,vv))),
                                 min_headroom=float(min(a-10*v/11 for a,v in zip(aa,vv))),
                                 max_ratio=float(max(m/a for a,m in zip(aa,mm))),
                                 max_discrepancy=float(max(errors))))
            two, eleven = zip(*floors[mk])
            coverage.append(dict(fund=f, positive_key=j, date=mk[0], n=len(obs),
                residual=sum(t>0 for t in two), two_min=float(min(two)),
                eleven_min=float(min(eleven))))
            stats['witness'] += any(good)
            stats['every'] += all(good)
            stats['single'] += 1 in nn
        summaries.append(dict(fund=f, accession=acc, published=len(rows), lot_rows=len(items),
                              lot_keys=len(groups), matched=len(rows.keys() & groups.keys()),
                              same=stats['same'], agree_three=stats['directions'],
                              one_block=stats['forced'], positive=stats['positive'],
                              positive_same=stats['same_positive'], positive_agree_three=stats['all_three'],
                              positive_one_block=stats['certified'], meetings=len(details),
                              residual=stats['residual'],both=stats['cross'],one_lot=stats['one_lot'],
                              two_lots=stats['two_lots'],three_lots=stats['three_lots'],
                              all_certified=stats['every'], with_certificate=stats['witness'],
                              with_single_lot=stats['single']))
    return summaries, meetings, coverage


def affordable(costs, budget):
    """Maximum number of whole meetings explainable with a given surplus."""
    assert budget >= 0 and all(c > 0 for c in costs)
    for i, c in enumerate(sorted(costs)):
        if budget < c:
            return i
        budget -= c
    return len(costs)


def record_counts(panel, fit):
    assert checksum(SERIES_COUNT) == '96fac33943d58749ac3714e136667f4c6c764138e1274ad19c2d6af66a2f469f'
    with SERIES_COUNT.open(encoding='utf8', newline='') as f:
        external = {(r['fund'],int(r['season'])):int(r['records']) for r in csv.DictReader(f)}
    for fund, season in [('S',2024),('S',2025),('S',2026),('I',2026)]:
        rs = panel[fund, season]
        assert len(set(r['accession'] for r in rs)) == 1
        totals = external[fund, season]
        spare = totals-len(rs)
        groups = defaultdict(list)
        for r in rs:
            groups[r['meeting_date'], r['cusip']].append(D(r['shares_on_loan'] or 0))
        costs, base = [], []
        for (day, code), ls in groups.items():
            if not any(ls):
                continue
            assert code and len(set(ls)) == 1
            base.append(len(ls))
            u = 2 if fund == 'I' else (fit[1] if day <= fit[0].isoformat() else fit[2])
            if abs(ls[0]-u*round(ls[0]/u)) <= (EPS if fund == 'I' else 0):
                costs.append(len(ls)*(u-1))
        yield dict(fund=fund, season=season, records=totals, rows=len(rs), surplus=spare,
                   positives=len(base), positive_proposals=sum(base),
                   any_join_possible=affordable(base,spare),
                   scaled=len(costs), all_copies_cost=sum(costs),
                   full_replication_possible=affordable(costs, spare))


def outputs(cache, fit):
    panel, lots = read_panel(cache), get_lots(cache)
    stats, by_meeting, coverage = audit_lots(panel, lots)
    counts = list(record_counts(panel, fit))
    return {'block_summary.csv':csv_text(stats), 'block_meetings.csv':csv_text(by_meeting),
            'record_counts.csv':csv_text(counts), 'uncovered.csv':csv_text(coverage)}
