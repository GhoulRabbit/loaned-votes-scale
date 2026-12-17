"""Construct the typeset exhibits directly from the regenerated results."""
import csv
import io
from math import log10

from design import combine, events, fitted, peer


def pct(x):
    return format(float(x) * 100, '.3f')


def figure(books):
    s = books['S']
    pred = combine(peer(s, books[f]) for f in 'IVF')
    last = fitted(s)[0]
    z = [r'\begin{tikzpicture}[x=4.95cm,y=4.5cm,font=\small]',
         r'\draw[-] (0,1.425) -- (0,-.055) -- (2.39,-.055);']
    for v in (1, 2, 5, 10, 20, 50, 100, 200):
        x = log10(v)
        z.append(r'\draw (%.6f,-.055) -- ++(0,-.013) node[below] {%s};' % (x,v))
        if v <= 20:
            z.append(r'\draw (0,%.6f) -- ++(-.013,0) node[left] {%s};' % (x,v))
    z += [r'\node at (1.18,-.26) {Panel total relative to votes, $(V+L)/V$};',
          r'\node[rotate=90] at (-.235,.68) {Peer estimate relative to votes, $B/V$};']
    for k, style, top, bump in ((1,'dotted,thick',1.35,0),
                                 (9,'solid',2.31,.042),
                                 (11,'densely dashed',2.31,-.024)):
        pts = [(top*j/140, log10(1+(10**(top*j/140)-1)/k)) for j in range(141)]
        points = ' '.join('(%.6f,%.6f)' % q for q in pts)
        z.append(r'\draw[%s] plot coordinates {%s};' % (style,points))
        x, y = pts[-1]
        z.append(r'\node[anchor=west] at (%.6f,%.6f) {$k=%d$};' % (x+.02, y+bump, k))
    for m, r in events(s).items():
        x, y = log10(r.total/r.vote), log10(pred[m]/r.vote)
        assert 0 <= x < 2.39 and -.055 <= y <= 1.425
        style = 'fill=white' if m.day <= last else 'fill=black'
        z.append(r'\draw[%s] (%.6f,%.6f) circle [radius=1.42pt];' % (style,x,y))
        if r.issuer == 'Ralph Lauren Corporation':
            z.append(r'\draw[<-] (%.5f,%.5f) -- (.76,1.19) node[left] {Ralph Lauren};'
                     % (x-.018,y+.016))
    z += [r'\end{tikzpicture}']
    return '\n'.join(z)


def exhibits(data, books):
    src = {name.removesuffix('.csv'): list(csv.DictReader(io.StringIO(text)))
           for name, text in data.items()}

    def entry(tab, **pairs):
        row, = [r for r in src[tab] if all(r[key] == str(val) for key,val in pairs.items())]
        return row

    out = []
    def macro(name, lines):
        out.append('\\newcommand{\\'+name+'}{%\n'+
                   '\n'.join(' & '.join(str(z) for z in line)+r' \\' for line in lines)+'%\n}')
    macro('coverageRows', [[r[x] for x in ('fund','series','keys','keep','loan')]
                            for r in src['coverage']])
    check = []
    for method, group, label in (
        ('median','positive','All positive records'),
        ('median','nine','Divisible, early'),
        ('median','eleven','Divisible, late'),
        ('median','kept','Left unchanged'),
        ('median','final','Final filing'),
        ('median','zero','Zero-loan controls'),
        ('median10','positive','10 nearest'),
        ('median50','positive','50 nearest'),
        ('zero_peer','positive','Zero-loan peers'),
        ('two_weeks','positive','Two close peers'),
        ('I','positive','iShares only'),
        ('V','positive','Vanguard only'),
        ('F','positive','Fidelity only')):
        r = entry('checks',fund='S',method=method,group=group)
        check.append([label,r['n'],pct(r['md_raw']),pct(r['md_alt']),r['better'],
                      r['worse'],r['alt_gt20']])
    macro('peerRows', check)
    keys = (1,8,9,10,11,12)
    m = []
    for method in ('median','march','march_local'):
        for p, label in [('early','Early'),('late_train','Late, filing 2'),('final','Filing 3')]:
            rows = [entry('scales',group=p,method=method,k=k) for k in keys]
            m.append([label,rows[0]['n']] + [pct(r['med']) for r in rows])
    macro('scaleA',m[:3])
    macro('scaleB',m[3:6])
    macro('scaleC',m[6:])
    checks = []
    for fund, m, label in (('S','march','S, March'),
                           ('S','march_local','S, local'),
                           ('G','march','G, March'),
                           ('G','march_local','G, local')):
        r = entry('checks',fund=fund,method=m,group='positive')
        c = entry('checks',fund=fund,method=m,group='zero')
        checks.append([label,r['n'],pct(r['md_raw']),pct(r['md_alt']),r['raw_gt20'],
                       r['alt_gt20'],c['n'],pct(c['md_raw'])])
    macro('marchRows',checks)
    macro('pnwRows',[[r['meeting'][:4],int(float(r['v'])),int(float(r['l'])),r['k'],
                       int(float(r['adjusted'])),int(float(r['implied'])),
                       int(float(r['total'])),int(float(r['march']))]
                     for r in src['cases'] if r['issuer'].startswith('Pinnacle West')])
    ranks = []
    for r in src['paired']:
        if int(r['strict']) and int(r['season']):
            continue
        lab = 'Strict' if int(r['strict']) else ('Pooled' if r['season']=='0' else r['season'])
        ranks.append([lab,r['n'],r['changed'],pct(r['raw']),pct(r['other']),
                      pct(r['alt']),r['undo'],r['undo_by_security']])
    macro('rankRows', ranks[1:4] + [ranks[0], ranks[-1]])
    limits = []
    for factor in (105,110,120,130,140):
        r = entry('frontier',method='VFmax',pct=factor)
        limits.append([format(factor/100,'.2f'),r['controls_over'],r['binding'],pct(r['bound']),
                       pct(r['upper_5']),r['first'],r['first_by_security']])
    macro('capRows', limits)
    out.append('\\newcommand{\\profileFigure}{%\n'+figure(books)+'%\n}')
    return '\n\n'.join(out)+'\n'
