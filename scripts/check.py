#!/usr/bin/env python3
"""用另一套写法把两个词和灯重算一遍，跟页面（numbers.js）和 update.py 逐个比。改了规则或数据就跑它，有一个对不上就报错。"""
import collections, datetime as dt, json, math, os, statistics as st, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE); sys.dont_write_bytecode = True
import update
d, SUN, WK = dt.date.fromisoformat, dt.timedelta(6), dt.timedelta(7)
J = json.loads(subprocess.run(['node', os.path.join(HERE, 'numbers.js')], capture_output=True, text=True, check=True).stdout); now = {r['market']: r for r in J['now']}
old = json.load(open(os.path.join(ROOT, 'data/old.json'), encoding='utf-8'))['rows']; new = json.load(open(os.path.join(ROOT, 'data/weeks.json'), encoding='utf-8'))
bad = []; good = 0
def same(what, a, b):
    global good
    if a == b: good += 1
    else: bad.append(f'{what}：页面 {a}，重算 {b}')
half = lambda x: math.floor(x + .5)                      # 四舍五入，跟网页一样
VENUE, LOW, FLOW, STIR = ('BN', 'OK', 'BY', 'HL'), 'ES NQ RTY ZN GC CL NG NV MU ANT SX AP EU JP SI'.split(), '差中好', '低中高'

# 每周两个数：价格动 1% 要成交多少、高低点的幅度（%）
S = collections.defaultdict(dict); A = collections.defaultdict(dict)
def put(m, w, l, h, t): ok = t > 0 and h > l; S[m][w] = t * (h + l) / (h - l) / 200 if ok else 0; A[m][w] = (h - l) / (h + l) * 200 if ok else 0
for r in old:
    m, w = r['market'], d(r['week'])
    if 'depth_bn' in r: S[m][w] = r['depth_bn']
    else: put(m, w, r['low'], r['high'], r['turnover_bn'])
    if m in VENUE: S[m + 'C'][w] = r['depth_bn']
for row in new:
    for m, s in row.items():
        if m == 'week' or not s: continue
        v = [float(x) for x in s.split(',')]; w = d(row['week'])
        if len(v) == 2: S[m][w], S[m + 'C'][w] = v
        else: put(m, w, *v)


def third_friday(y, m): x = dt.date(y, m, 1); return x + dt.timedelta((4 - x.weekday()) % 7 + 14)
def skipped(m, w):   # 圣诞、元旦那两周的传统市场；芝商所合约换月的那几周
    if m in LOW and any((w + dt.timedelta(i)).strftime('%m%d') in ('1225', '0101') for i in range(7)): return True
    f = w + dt.timedelta(4)
    if m in ('ES', 'NQ', 'RTY'): return f.month % 3 == 0 and f == third_friday(f.year, f.month)
    if m == 'ZN': return f.month % 3 == 0 and f <= third_friday(f.year, f.month)
    return m == 'CL' and 15 <= (w + dt.timedelta(2)).day <= 21


def reading(g):      # 照定义直接加：每周的分量是 0.5 的（隔了几周 ÷ 4）次方。返回（现在，平常），都是对数
    out = []
    for i in range(len(g)):
        past = [x for x in g[max(0, i - 59):max(0, i - 7)] if x is not None]
        if i < 59 or len(past) < 30: out.append(None); continue
        w = [(.5 ** ((i - j) / 4), g[j]) for j in range(i + 1) if g[j] is not None]; out.append((sum(a * x for a, x in w) / sum(a for a, _ in w), st.median(past)))
    return out


def lamp(points, name=FLOW):   # points：每周的读数，平常是 100。流动性 130 以上算好，活跃度 120 以上算高
    top = 130 if name == FLOW else 120; out = []; on = was = at = None; went = 0
    for i, p in enumerate(points):
        if p is None: out.append(None); continue
        zone = name[0] if p <= 80 else name[2] if p >= top else '中'; change = 0
        if on is None: on = zone
        else:
            want = on if (on == name[0] and p < 90) or (on == name[2] and p > top - 10) else zone
            if want != on:
                step = 1 if name.index(want) > name.index(on) else -1; home = want == '中' and (half(p) <= 100 if on == name[2] else half(p) >= 100)
                if at is None or step == went or i - at >= 8 or home: was, on, at, went, change = on, want, i, step, step
        out.append((on, was, at, change))
    return out


void = lambda m, w: m == 'BTC' and d('2022-07-04') <= w <= d('2024-05-06')       # 币安现货免手续费，成交额虚高
def series(O, name):
    out = {}
    for m, o in O.items():
        ws = sorted(o); g = [None if skipped(m, w) or o[w] <= 0 else math.log(o[w]) for w in ws]; R = reading(g); pts = [None if r is None else 100 * math.exp(r[0] - r[1]) for r in R]; out[m] = ws, R, pts, lamp(pts, name), g
    return out
L, B = series(S, FLOW), series(A, STIR)
def tail(ws, s, pts): i = max(j for j, x in enumerate(s) if x); on, was, at, _ = s[i]; return i, [on, was, half(pts[i]), None if at is None else str(ws[at] + SUN), None if at is None else i - at]
def moved(m):        # 刚变中的，是真变了，还是「平常」自己动了
    ws, R, pts, s, _ = L[m]; k = max((j for j, x in enumerate(s) if x and x[3]), default=None)
    if k is None or s[-1][0] != '中': return None
    run = []; j = k - 1
    while j >= 0 and s[j] and s[j][0] == s[k][1]: run.append(j); j -= 1
    far = (min if s[k][1] == '差' else max)(run, key=lambda q: pts[q]); return s[k][1] if (R[k][0] - R[far][0]) / math.log(pts[k] / pts[far]) < .5 else None
text = lambda x: str(half(x)) if x >= 9.95 else f'{x:.1f}'

lit = [m for m in L if any(L[m][3])]
for m in lit:
    ws, R, pts, s, g = L[m]; i, t = tail(ws, s, pts); p = now[m]; same(m, [p['light'], p['was'], p['pct'], p['since'], p['weeks'], p['end'], p['drift']], [*t, str(ws[i] + SUN), moved(m)])
    last = [r for r in R if r][-1]; past = [r[0] for w, r in zip(ws, R) if r and not void(m, w)]; same(m + ' 比现在好', p['deeper'], half(100 * sum(x > last[0] + 1e-6 for x in past) / len(past)))
    if m not in ('EU', 'JP'): same(m + ' 要成交多少', [p['recent_yi'], p['normal_yi']], [half(math.exp(last[0]) * 10), half(math.exp(last[1]) * 10)])
    if m in B and any(B[m][3]):
        ws, R, pts, s, _ = B[m]; i, t = tail(ws, s, pts); r = [r for r in R if r][-1]; same(m + ' 活跃度', [p['act'], p['act_was'], p['act_pct'], p['act_since'], p['act_weeks'], p['range'], p['range_n']], [*t, text(math.exp(r[0])), text(math.exp(r[1]))])
    else: same(m + ' 没有活跃度', p['act'], None)
same('没有灯的', sorted(r['market'] for r in J['now'] if r['depth'] is None), sorted(m for m in L if m not in lit and any(x is not None for x in L[m][4])))
def groups(T, name):
    lv = {m: {w: None if p is None else math.log(p / 100) for w, p in zip(T[m][0], T[m][2])} for m in T}; weeks = sorted(set().union(*lv.values())); mean = lambda v: None if any(x is None for x in v) else st.mean(v)
    G = {c: {w: mean([lv[m].get(w) for m in ms]) for w in weeks} for c, ms in dict(STK=['ES', 'NQ', 'RTY', 'CN'], BND=['ZN'], CMD=['GC', 'CL'], CRY=['BTC', 'ETH']).items()}
    G['ALL'] = {w: mean([G[c][w] for c in ('STK', 'BND', 'CMD')]) for w in weeks}; out = {}
    for m, o in G.items(): pts = [None if o[w] is None else 100 * math.exp(o[w]) for w in weeks]; out[m] = weeks, pts, lamp(pts, name)
    return out
GL, GB = groups(L, FLOW), groups(B, STIR)
for m in GL:
    p = now[m]; ws, pts, s = GL[m]; i, t = tail(ws, s, pts); past = [x for x in pts if x is not None]; same(m, [p['light'], p['was'], p['pct'], p['since'], p['weeks'], p['end'], p['deeper']], [*t, str(ws[i] + SUN), half(100 * sum(x > past[-1] * 1.000001 for x in past) / len(past))])
    ws, pts, s = GB[m]; same(m + ' 活跃度', [p['act'], p['act_was'], p['act_pct'], p['act_since'], p['act_weeks']], tail(ws, s, pts)[1])
every = lambda T, G: {(m, str(x[0][i] + SUN), y[0]) for m, x in T.items() for i, y in enumerate(x[3]) if y and y[3]} | {(m, str(ws[i] + SUN), y[0]) for m, (ws, _, s) in G.items() for i, y in enumerate(s) if y and y[3]}
flips = every(L, GL); same('流动性每一次变灯', len({tuple(x) for x in J['flips']} ^ flips), 0); same('活跃度每一次变灯', len({tuple(x) for x in J['stirs']} ^ every(B, GB)), 0)

# 「灯亮了以后，真是那样吗」「四象限也一样」和「一年变几次」
stocks = [m for m in ('NV', 'MU', 'ANT', 'SX', 'AP') if m in lit][:3]; real = ['BTC', 'ETH', 'BN', 'OK', 'BY', 'HL', 'ES', 'NQ', 'RTY', *stocks, 'ZN', 'GC', 'CL', 'CN']; same('上板子的', J['shown'], real)
geo = lambda v: half(100 * math.exp(st.mean(v))); rows = collections.Counter(); T = collections.defaultdict(list); mv = [0] * 4; fl = wk = pl = al = 0
for m in real:
    ws, R, pts, s, g = L[m]
    for i, x in enumerate(s):
        if x is None or void(m, ws[i]): continue
        wk += 1; rows[x[0]] += 1; fl += x[3] != 0; nx = [q for q in g[i + 1:i + 9] if q is not None]
        if i + 8 >= len(ws) or not nx: continue
        T[x[0], ws[i].year < 2024].append(st.mean(nx) - R[i][1])
        if x[3]: be = st.mean(q for q in g[max(0, i - 25):i + 1] if q is not None); j = 0 if x[3] < 0 else 2; mv[j + 1] += 1; mv[j] += st.mean(nx) < be if x[3] < 0 else st.mean(nx) > be
    keep = [(q, x) for w, q, x in zip(ws, g, s) if not void(m, w)]; on = None
    for i, (q, x) in enumerate(keep):
        if q is None or i < 52: continue
        k = math.exp(q - st.median(y for y, _ in keep[i - 52:i] if y is not None)); z = '差' if k <= .8 else '好' if k >= 1.3 else '中'
        if x: al += 1; pl += on is not None and on != z
        on = z
for r in J['score']: same('检验表 流动性' + r['light'], [r['share'], r['early'], r['late'], r['down_ok'], r['down_n'], r['up_ok'], r['up_n']], [half(100 * rows[r['light']] / wk), *[geo(T[r['light'], y]) for y in (True, False)], *mv])
t = J['tally'][0]; same('变几次', [t['flips'], t['naive']], [fl, half(pl / (al / 52))]); same('一年几次', abs(float(t['per_year']) - fl / (wk / 52)) < .06, True)
rows.clear(); T.clear(); fl = 0; corner = collections.Counter(); C = collections.defaultdict(lambda: ([], [])); stay = collections.defaultdict(list)
for m in real:
    if m in VENUE: continue
    ws, R, pts, s, g = B[m]; _, Q, q, z, h = L[m]; shift = len(L[m][0]) - len(ws); at = None; n = 0
    for i, x in enumerate(s):
        j = i + shift; ok = x and z[j] and not void(m, ws[i]); nx = [k for k in range(i + 1, min(i + 9, len(ws))) if g[k] is not None]; whole = i + 8 < len(ws) and nx
        if x: rows[x[0]] += 1; fl += x[3] != 0
        if x and whole: T[x[0], ws[i].year < 2024].append(st.mean(g[k] for k in nx) - R[i][1])
        c = (('右' if pts[i] > 100 * (1 + 1e-12) else '左') + ('上' if q[j] > 100 * (1 + 1e-12) else '下') + '角') if ok else None
        if c != at:
            if at: stay[at].append(n)
            at, n = c, 0
        n += 1
        if c: corner[c] += 1
        if c and whole: C[c][0].append(st.mean(h[k + shift] for k in nx) - Q[j][1]); C[c][1].append(st.mean(g[k] for k in nx) - R[i][1])
    if at: stay[at].append(n)
al = sum(rows.values())
for r in J['stir']: same('检验表 活跃度' + r['act'], [r['share'], r['early'], r['late']], [half(100 * rows[r['act']] / al), *[geo(T[r['act'], y]) for y in (True, False)]]); same('活跃度一年几次', abs(float(r['per_year']) - fl / (al / 52)) < .06, True)
for r in J['corner']: c = r['at']; same('四象限 ' + c, [r['share'], r['depth'], r['range'], r['stay']], [half(100 * corner[c] / sum(corner.values())), geo(C[c][0]), geo(C[c][1]), half(st.mean(stay[c]))])

# 五条规律底下「现在碰上的」
turned = lambda s: (lambda i: None if s[i][2] is None else i - s[i][2])(max(j for j, x in enumerate(s) if x))
def state(m):        # 流动性的灯、读数、变了几周，活跃度的灯、读数、变了几周
    (s, p), (b, q) = [((G[m][2], G[m][1]) if m == 'ALL' else (T[m][3], T[m][2])) if m == 'ALL' or m in T else (None, None) for T, G in ((L, GL), (B, GB))]
    f = lambda s, p: (None, None, None) if not s or not any(s) else ([x for x in s if x][-1][0], half([x for x in p if x is not None][-1]), turned(s)); return f(s, p) + f(b, q)
fact = {m: state(m) for m in ['ALL', *real]}
want = [[m for m, (a, p, n, b, q, k) in fact.items() if b == '高' and k is not None and k < 8 and a != '差' and p < 100], [m for m, (a, p, n, b, q, k) in fact.items() if a == '差' and b == '高'], [m for m, (a, p, *_) in fact.items() if a == '差' and p <= 60], [m for m, (a, p, n, *_) in fact.items() if a == '差' and n is not None and n < 3 and m != 'ALL'], [m for m, (a, p, n, b, q, k) in fact.items() if b and min(p, q) >= 105]]
for k in range(5): same(f'第 {k + 1} 条规律碰上的', J['hits'][k], want[k])

# update.py：写简报用的灯和四象限那两句。再试一遍只有 2025 年 7 月以后的数据时（Claude 那边就是这样），接着算出来的一不一样
full = update.Board({d(r['week']): r for r in new}, old); short = update.Board({d(r['week']): r for r in new}); same('update.py 上板子的', sorted(full.shown()), sorted(real))
for m in ['ALL', *full.shown()]:
    r = full.lamps(m)[-1]; same(f'update.py {m}', [now[m]['light'], now[m]['pct'], now[m]['end'], now[m].get('drift') is not None], [r[1], update.pct(r[2]), str(r[0] + SUN), m != 'ALL' and full.drift(m)])
    if m not in VENUE: r = full.lamps(m, True)[-1]; same(f'update.py {m} 活跃度', [now[m]['act'], now[m]['act_pct']], [r[1], update.pct(r[2])])
    for busy in (False, True):
        if busy and m in VENUE: continue
        a, b = short.lamps(m, busy), {w: (x, v) for w, x, v in full.lamps(m, busy)}; same(f'update.py {m} 接着算', [str(w) for w, x, v in a if b[w][0] != x or abs(b[w][1] - v) > .002], [])      # 短数据少了最早那几十周的一点零头，差在小数点后五六位，不能按四舍五入比
        w = max(full.level(m, busy=busy)); same(f'update.py {m} 短数据', abs(full.level(m, busy=busy)[w] - short.level(m, busy=busy)[w]) < .002, True)
print('数据到', now['BTC']['end'], '，核对了', good, '处，', len(flips), '次变灯')
if bad: print('对不上：'); print('\n'.join(bad)); sys.exit(1)
print('全都对得上')
