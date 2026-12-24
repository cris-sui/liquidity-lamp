#!/usr/bin/env python3
"""用另一套写法把灯重算一遍，跟页面（numbers.js）和 update.py 逐个比。改了规则或数据就跑它，有一个对不上就报错。"""
import collections, datetime as dt, json, math, os, statistics as st, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import update
d, SUN = dt.date.fromisoformat, dt.timedelta(6)
J = json.loads(subprocess.run(['node', os.path.join(HERE, 'numbers.js')], capture_output=True, text=True, check=True).stdout); now = {r['market']: r for r in J['now']}
old = json.load(open(os.path.join(ROOT, 'data/old.json'), encoding='utf-8'))['rows']; new = json.load(open(os.path.join(ROOT, 'data/weeks.json'), encoding='utf-8'))
bad = []
same = lambda what, a, b: bad.append(f'{what}：页面 {a}，重算 {b}') if a != b else None

# 每周价格动 1% 要成交多少
S = collections.defaultdict(dict)
for r in old:
    if 'depth_bn' in r: z = r['depth_bn']
    else: l, h, t = r['low'], r['high'], r['turnover_bn']; z = t * (h + l) / (h - l) / 200 if t > 0 and h > l else 0
    S[r['market']][d(r['week'])] = z
    if r['market'] in ('BN', 'OK', 'BY', 'HL'): S[r['market'] + 'C'][d(r['week'])] = z
for row in new:
    for m, s in row.items():
        if m == 'week' or not s: continue
        v = [float(x) for x in s.split(',')]; w = d(row['week'])
        if len(v) == 2: S[m][w], S[m + 'C'][w] = v
        else: S[m][w] = v[2] * (v[1] + v[0]) / (v[1] - v[0]) / 200 if v[2] > 0 and v[1] > v[0] else 0


def third_friday(y, m): x = dt.date(y, m, 1); return x + dt.timedelta((4 - x.weekday()) % 7 + 14)
def skipped(m, w):   # 芝商所合约换月的那几周
    f = w + dt.timedelta(4)
    if m in ('ES', 'NQ', 'RTY'): return f.month % 3 == 0 and f == third_friday(f.year, f.month)
    if m == 'ZN': return f.month % 3 == 0 and f <= third_friday(f.year, f.month)
    return m == 'CL' and 15 <= (w + dt.timedelta(2)).day <= 21


def lamp(points):
    out = []; on = was = at = None; went = 0
    for i, p in enumerate(points):
        if p is None: out.append(None); continue
        zone = '差' if p <= 80 else '好' if p >= 120 else '中'; change = 0
        if on is None: on = zone
        else:
            want = on if (on == '差' and p < 90) or (on == '好' and p > 110) else zone
            if want != on:
                step = 1 if '差中好'.index(want) > '差中好'.index(on) else -1
                if at is None or step == went or i - at >= 8: was, on, at, went, change = on, want, i, step, step
        out.append((on, was, at, change))
    return out


void = lambda m, w: m == 'BTC' and d('2022-07-04') <= w <= d('2024-05-06')       # 币安现货免手续费，成交额虚高
L = {}
for m, o in S.items():
    ws = sorted(o); g = [None if skipped(m, w) or o[w] <= 0 else math.log(o[w]) for w in ws]; R = []; N = []
    for i in range(len(ws)):
        p = [j for j in range(i, -1, -1) if g[j] is not None][:8]; ok = len(p) == 8 and p[-1] >= 52
        R.append(st.median(g[j] for j in p) if ok else None); N.append(st.median(x for x in g[p[-1] - 52:p[-1]] if x is not None) if ok else None)
    pts = [None if a is None else 100 * math.exp(a - b) for a, b in zip(R, N)]; L[m] = ws, R, N, pts, lamp(pts), g


def compare(m, ws, pts, s, deep):
    p = now[m]; i = max(j for j, x in enumerate(s) if x); on, was, at, _ = s[i]
    same(m, [p['light'], p['was'], p['pct'], p['end'], p['since'], p['weeks'], p['deeper']], [on, was, round(pts[i]), str(ws[i] + SUN), at if at is None else str(ws[at] + SUN), at if at is None else i - at, deep])


lit = [m for m in L if any(L[m][4])]
for m in lit:
    ws, R, N, pts, s, g = L[m]; last = [r for r in R if r is not None][-1]; past = [r for w, r in zip(ws, R) if r is not None and not void(m, w)]; compare(m, ws, pts, s, round(100 * sum(r > last for r in past) / len(past)))
    if m not in ('EU', 'JP'): same(m + ' 要成交多少', [now[m]['recent_yi'], now[m]['normal_yi']], [round(math.exp(last) * 10), round(math.exp([x for x in N if x is not None][-1]) * 10)])
same('没有灯的', sorted(r['market'] for r in J['now'] if r['depth'] is None), sorted(m for m in L if m not in lit and any(x is not None for x in L[m][5])))
lv = {m: {w: None if p is None else math.log(p / 100) for w, p in zip(L[m][0], L[m][3])} for m in L}; weeks = sorted(set().union(*lv.values()))
mean = lambda v: None if any(x is None for x in v) else st.mean(v)
G = {c: {w: mean([lv[m].get(w) for m in ms]) for w in weeks} for c, ms in dict(STK=['ES', 'NQ', 'RTY'], BND=['ZN'], CMD=['GC', 'CL', 'NG'], CRY=['BTC', 'ETH']).items()}
G['ALL'] = {w: mean([G[c][w] for c in ('STK', 'BND', 'CMD')]) for w in weeks}; GL = {}
for m, o in G.items():
    pts = [None if o[w] is None else 100 * math.exp(o[w]) for w in weeks]; s = lamp(pts); GL[m] = weeks, pts, s; past = [x for x in pts if x is not None]; compare(m, weeks, pts, s, round(100 * sum(x > past[-1] for x in past) / len(past)))
flips = {(m, str(ws[i] + SUN), x[0]) for m, (ws, *_, s, g) in L.items() for i, x in enumerate(s) if x and x[3]} | {(m, str(ws[i] + SUN), x[0]) for m, (ws, _, s) in GL.items() for i, x in enumerate(s) if x and x[3]}
same('每一次变灯', len({tuple(x) for x in J['flips']} ^ flips), 0)

# 「灯亮了以后，水真是那样吗」和「一年变几次」
stocks = [m for m in ('NV', 'MU', 'ANT', 'SX', 'AP') if m in lit][:3]; real = ['BTC', 'ETH', 'BN', 'OK', 'BY', 'HL', 'ES', 'NQ', 'RTY', *stocks, 'ZN', 'GC', 'CL', 'NG']; same('上板子的', J['shown'], real)
n = collections.Counter(); T = collections.defaultdict(list); mv = [0] * 4; fl = wk = pl = al = 0
for m in real:
    ws, R, N, pts, s, g = L[m]
    for i, x in enumerate(s):
        if x is None or void(m, ws[i]): continue
        wk += 1; n[x[0]] += 1; fl += x[3] != 0; nx = [q for q in g[i + 1:i + 9] if q is not None]
        if i + 8 >= len(ws) or not nx: continue
        T[x[0], ws[i].year < 2024].append(st.mean(nx) - N[i])
        if x[3]: be = st.mean(q for q in g[max(0, i - 25):i + 1] if q is not None); j = 0 if x[3] < 0 else 2; mv[j + 1] += 1; mv[j] += st.mean(nx) < be if x[3] < 0 else st.mean(nx) > be
    keep = [(q, x) for w, q, x in zip(ws, g, s) if not void(m, w)]; on = None
    for i, (q, x) in enumerate(keep):
        if q is None or i < 52: continue
        k = math.exp(q - st.median(y for y, _ in keep[i - 52:i] if y is not None)); z = '差' if k <= .8 else '好' if k >= 1.2 else '中'
        if x: al += 1; pl += on is not None and on != z
        on = z
for r in J['score']: same('检验表 ' + r['light'], [r['share'], r['early'], r['late'], r['down_ok'], r['down_n'], r['up_ok'], r['up_n']], [round(100 * n[r['light']] / wk), *[round(100 * math.exp(st.mean(T[r['light'], y]))) for y in (True, False)], *mv])
t = J['tally'][0]; same('变几次', [t['flips'], t['naive']], [fl, round(pl / (al / 52))]); same('一年几次', abs(float(t['per_year']) - fl / (wk / 52)) < .06, True)

# update.py 写简报用的灯
B = update.Board({d(r['week']): r for r in new}, old); same('update.py 上板子的', sorted(B.shown()), sorted(real))
for m in ['ALL', *B.shown()]:
    r = B.lamps(m)[-1]; same(f'update.py {m}', [now[m]['light'], now[m]['pct'], now[m]['end']], [r[1], update.pct(r[2]), str(r[0] + SUN)])
print('数据到', now['BTC']['end'], '，对了', len(lit) + len(G), '盏灯、', len(flips), '次变灯')
if bad: print('对不上：'); print('\n'.join(bad)); sys.exit(1)
print('全都对得上')
