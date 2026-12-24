#!/usr/bin/env python3
"""流动性提示器：取数、核对、写入、算灯、写简报。只用 Python 标准库，哪台电脑都能跑。

  python3 scripts/update.py              补 data/weeks.json，写 brief.txt。不到两周不动手
  python3 scripts/update.py --force      不管隔了几天都补
  python3 scripts/update.py --trial      把存好的最新两周重新取一遍，跟存的比，什么都不写。看这台机器连不连得上每个网站
  python3 scripts/update.py --ok MU,CN   这几个市场的数字看着怪，但已经确认没错，照样写入
  python3 scripts/update.py --bars 文件   给 Claude 的定时任务用：读数据库导出的一行一周，写出一周一个 json

每个市场、每条规则的来历，看 AGENTS.md。
"""
import argparse, collections, concurrent.futures as cf, datetime as dt, io, json, math, os, re, ssl, statistics as st, sys, threading, time, urllib.request as ur, zipfile
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import parquet

DAY, WEEK, UTC = dt.timedelta(1), dt.timedelta(7), dt.timezone.utc
D = dt.date.fromisoformat
monday = lambda d: d - dt.timedelta(d.weekday())
epoch = lambda d: int(dt.datetime(d.year, d.month, d.day, tzinfo=UTC).timestamp())

# ---------------------------------------------------------------- 市场
YAHOO = dict(BTC='BTC-USD', ETH='ETH-USD', ES='ES=F', NQ='NQ=F', RTY='RTY=F', ZN='ZN=F', GC='GC=F', CL='CL=F', NG='NG=F', NV='NVDA', MU='MU', ANT='ANT', SX='SPCX', AP='AAPL', JP='^N225', EU='^STOXX50E')
SIZE = dict(ES=50, NQ=20, RTY=50, ZN=1000, GC=100, CL=1000, NG=10000)            # 一张期货合约是多少倍的价格
VENUE = ['BN', 'OK', 'BY', 'HL']                                                 # 交易所：每格两个数（全部合约, 只算币）
NAME = dict(ALL='整体资本市场', BTC='比特币', ETH='以太坊', BN='币安', OK='OKX', BY='Bybit', HL='HYPE', ES='标普', NQ='纳指', RTY='罗素', ZN='美债', GC='黄金', CL='原油', NG='天然气', NV='英伟达', MU='美光', ANT='Anthropic', SX='SpaceX', AP='苹果')
LABEL = {**NAME, 'EU': '欧洲50', 'JP': '日经', 'CN': '沪深300', 'SI': '白银'}
STOCK = ['NV', 'MU', 'ANT', 'SX', 'AP']                                          # 按 2026 年 12 月的成交额排。没满 60 周的先不上，后面的递补，一共上三只
CLASS = dict(股票=['ES', 'NQ', 'RTY'], 美债=['ZN'], 商品=['GC', 'CL', 'NG'], 加密=['BTC', 'ETH'])   # 整体只用前三类
EVERY = [*YAHOO, 'CN', 'SI', *VENUE]
# 交易所里哪些合约是币、哪些是股票和商品：大的写死，其余看周末，周末日均成交不到平日 35% 的算股票和商品
COIN = 'BTC ETH SOL XRP BNB DOGE HYPE ZEC ADA SUI LINK'.split()
GOODS = 'XAU XAG XAUT PAXG CL BZ SPY QQQ'.split()
STABLE = 'USDC USDE FDUSD TUSD USD1 USDS USDP BUSD DAI PYUSD RLUSD'.split()
# ---------------------------------------------------------------- 规则
LOW, HIGH, STAY, HOLD, RECENT, YEAR, STEP = .8, 1.2, .1, 8, 8, 52, '差中好'
# 没有完整历史的时候（Claude 那边只存 2025 年 7 月以后的），从 2026-12-20 收周的灯接着算：灯、从哪天开始、那次是升还是降
FROZEN = dt.date(2026, 12, 14)
STATE = dict(ALL='中 2026-12-13 降', BTC='差 2026-12-13 降', ETH='差 2026-11-29 降', BN='中 2026-11-29 降', OK='差 2026-12-06 降', BY='差 2026-11-29 降', HL='中 2026-12-13 降', ES='差 2026-12-13 降', NQ='差 2026-11-29 降', RTY='中 2026-11-08 降', ZN='中 2026-04-26 降', GC='差 2026-12-06 降', CL='中 2026-09-27 升', NG='好 2026-11-15 升', NV='差 2026-11-29 降', MU='中 2026-12-13 降', AP='好 2026-11-01 升')
LINK = os.environ.get('PAGE_URL') or 'https://claude.ai/artifact/Q4xMRnZkcuaVPUMZVVHFnh'

# ---------------------------------------------------------------- 取数
AGENT = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'}
HUB = 'https://huggingface.co/'
WEB = ur.build_opener(ur.HTTPSHandler(context=ssl.create_default_context()))     # 两万多次下载共用一份证书，省一大半运算


def get(url, body=None, tries=5, quiet=(404,)):
    """下载一个网址。quiet 里的状态码当作「没有」，返回 None"""
    why = None
    for k in range(tries):
        try:
            head = {**AGENT, **({'Content-Type': 'application/json'} if body else {})}
            ask = ur.Request(url.replace('//query1.', '//query2.') if k % 2 else url, json.dumps(body).encode() if body else None, head)
            if url.startswith(HUB) and os.environ.get('HF_TOKEN'): ask.add_unredirected_header('Authorization', 'Bearer ' + os.environ['HF_TOKEN'])     # 钥匙只给这一家，跳转也不带走
            return WEB.open(ask, timeout=40).read()
        except Exception as e:
            code = getattr(e, 'code', 0)
            if code in quiet: return None
            if code in (401, 403, 451): raise ConnectionError(f'{url.split("/")[2]} 不让访问（{code}）')
            why = f'错误 {code}' if code else type(getattr(e, 'reason', e)).__name__; time.sleep(6 if code == 429 else 1 + 2 * k)
    raise ConnectionError(f'{url.split("/")[2]} 连不上，{why}')


class Pace:
    """多个线程一起取，也不超过每 gap 秒一次"""
    def __init__(self, gap): self.gap, self.next, self.lock = gap, 0., threading.Lock()
    def wait(self):
        with self.lock: t = max(self.next, time.time()); self.next = t + self.gap
        time.sleep(max(0, t - time.time()))


def fold(rows):   # [(最低, 最高, 成交额)] -> 一周
    return min(r[0] for r in rows), max(r[1] for r in rows), math.fsum(r[2] for r in rows)


def yahoo(sym, over, end, step='1wk'):
    x = json.loads(get(f'https://query1.finance.yahoo.com/v8/finance/chart/{quote(sym, safe="=")}?interval={step}&period1={epoch(over) - 86400}&period2={epoch(end)}&includeAdjustedClose=false'))['chart']['result'][0]
    q = x['indicators']['quote'][0]; out = []
    for t, l, h, v in zip(x.get('timestamp', []), q['low'], q['high'], q['volume']):
        if t >= epoch(over) - 86400 and l is not None: out.append(((dt.datetime.fromtimestamp(t, UTC) + dt.timedelta(hours=9)).date(), l, h, v or 0))
    return out


def from_yahoo(m, over, end):
    W = collections.defaultdict(list)
    for d, l, h, v in yahoo(YAHOO[m], over, end): W[monday(d)].append((l, h, v * (1 if m in ('BTC', 'ETH') else SIZE.get(m, 1) * (l + h) / 2) / 1e9))
    return {w: fold(r) for w, r in W.items()}


def silver(over, end):
    """纽约白银期货：每天取成交最多的那张合约。乘 0.97，跟 2026 年底以前东方财富的数接上"""
    best = {}; pick = []
    for y in range(over.year, end.year + 2):
        for code, mon in zip('HKNUZ', (3, 5, 7, 9, 12)):
            if dt.date(y, mon, 28) >= over: pick.append(f'SI{code}{y % 100}.CMX')
    for s in pick[:4]:
        try: rows = yahoo(s, over, end, '1d')
        except (ConnectionError, KeyError, TypeError): continue
        for d, l, h, v in rows:
            if v > best.get(d, (0, 0, 0))[2]: best[d] = (l, h, v)
    W = collections.defaultdict(list)
    for d, (l, h, v) in best.items(): W[monday(d)].append((l, h, v * .97 * 5000 * (l + h) / 2 / 1e9))
    return {w: fold(r) for w, r in W.items()}


def csi300(over, end):
    """沪深300：腾讯财经的日线，成交额单位是万元"""
    rows = json.loads(get('https://web.ifzq.gtimg.cn/appstock/app/newfqkline/get?param=sh000300,day,,,90,'))['data']['sh000300']['day']; W = collections.defaultdict(list)
    for r in rows:
        if over <= D(r[0]) < end: W[monday(D(r[0]))].append((float(r[4]), float(r[3]), float(r[8]) / 1e5))
    out = {w: fold(r) for w, r in W.items()}; w = over
    while w < end: out.setdefault(w, (0., 0., 0.)); w += WEEK      # 春节、国庆整周休市
    return out


def total(X, goods, over, end, least):
    """X：合约 -> {日期: (高, 低, 成交额)}。每张合约各动 1% 要成交多少，加起来（十亿美元）：(全部, 只算币)"""
    out = {}; w = over
    while w < end:
        if sum(w + DAY * 6 in x for x in X.values()) >= least:
            a = c = 0
            for n, x in X.items():
                v = [x[w + DAY * i] for i in range(7) if w + DAY * i in x]
                if not v: continue
                h = max(p[0] for p in v); l = min(p[1] for p in v); t = math.fsum(p[2] for p in v)
                if h <= l or t <= 0: continue
                z = t * (h + l) / (h - l) / 2e11; a += z; c += 0 if goods(n, x, w) else z
            out[w] = (a, c)
        w += WEEK
    return out


def by_weekend(base):
    def goods(n, x, w):
        b = base(n)
        if b in COIN: return False
        two = [w - WEEK + DAY * i for i in range(14)]; e = [x[d][2] for d in two if d in x and d.weekday() > 4]; f = [x[d][2] for d in two if d in x and d.weekday() < 5]
        return b in GOODS or bool(e and f) and sum(e) / len(e) < .35 * sum(f) / len(f)
    return goods


def binance(over, end):
    """币安官方存档 data.binance.vision：一张合约一天一个 zip"""
    root = 'https://s3-ap-northeast-1.amazonaws.com/data.binance.vision?delimiter=/&prefix=data/futures/um/daily/klines/'; names = []; mark = ''
    while True:
        x = get(root + (f'&marker={quote(mark)}' if mark else '')).decode(); names += re.findall(r'klines/([^/<]+)/</Prefix>', x)
        if '<IsTruncated>true' not in x: break
        mark = re.search(r'<NextMarker>([^<]+)', x)[1]
    base = lambda n: re.sub('(USDT|USDC|USD1|U)$', '', n)
    X = {n: {} for n in names if not re.search(r'_\d{6}$', n) and base(n) not in STABLE}
    def one(job):
        n, d = job; z = get(f'https://data.binance.vision/data/futures/um/daily/klines/{quote(n)}/1d/{quote(n)}-1d-{d}.zip')
        if z: f = zipfile.ZipFile(io.BytesIO(z)); r = f.read(f.namelist()[0]).decode().split()[-1].split(','); X[n][d] = (float(r[2]), float(r[3]), float(r[7]))
    with cf.ThreadPoolExecutor(64) as ex: list(ex.map(one, [(n, over - WEEK + DAY * i) for n in X for i in range((end - over + WEEK).days)]))
    return total(X, by_weekend(base), over, end, 300)


def okx(over, end):
    """OKX 官方接口：全部 USDT 永续。一秒 15 次，官方上限是 20 次"""
    names = [t['instId'] for t in json.loads(get('https://www.okx.com/api/v5/market/tickers?instType=SWAP'))['data'] if t['instId'].endswith('-USDT-SWAP')]; pace = Pace(1 / 15); base = lambda n: n.split('-')[0]
    def one(n):
        pace.wait(); r = json.loads(get(f'https://www.okx.com/api/v5/market/candles?bar=1Dutc&limit={(dt.datetime.now(UTC).date() - over).days + 9}&instId={quote(n)}'))
        return n, {dt.datetime.fromtimestamp(int(c[0]) / 1e3, UTC).date(): (float(c[2]), float(c[3]), float(c[7])) for c in r['data']}
    with cf.ThreadPoolExecutor(8) as ex: X = dict(ex.map(one, [n for n in names if base(n) not in STABLE]))
    return total(X, by_weekend(base), over, end, 300)


def bybit(over, end):
    """Bybit 官方接口在美国打不开，用 Hugging Face 上的公开存档"""
    repo = 'datasets/rogerdehe/klines-bybit'; base = lambda n: n.split('_')[0]; X = {}
    files = [f['path'] for f in json.loads(get(f'{HUB}api/{repo}/tree/main/futures/1d?limit=1000')) if f['path'].endswith('.parquet')]; files = [f for f in files if base(f.split('/')[-1]) not in STABLE]
    for i in range(0, len(files), 40):      # 每次四十个文件，读完就扔，小服务器的内存也够
        part = files[i:i + 40]
        with cf.ThreadPoolExecutor(12) as ex: blobs = list(ex.map(lambda f: get(f'{HUB}{repo}/resolve/main/{quote(f)}'), part))
        for f, r in zip(part, parquet.read_many(blobs, ['date', 'high', 'low', 'volume'])):
            X[f.split('/')[-1]] = {d: (h, l, v * (h + l) / 2) for d, h, l, v in ((dt.datetime.fromtimestamp(t / 1e9, UTC).date(), h, l, v) for t, h, l, v in zip(r['date'][-60:], r['high'][-60:], r['low'][-60:], r['volume'][-60:]))}
    return total(X, by_weekend(base), over, end, 300)


def hyperliquid(over, end):
    """Hyperliquid 官方接口：它自己的合约，加上别人在它上面开的合约"""
    api = 'https://api.hyperliquid.xyz/info'; pace = Pace(.25)
    def ask(b): pace.wait(); x = get(api, b, tries=9, quiet=(400, 422)); return json.loads(x) if x else []
    own = {c['name']: d for d in [''] + [x['name'] for x in ask({'type': 'perpDexs'}) if x] for c in ask({'type': 'meta', **({'dex': d} if d else {})})['universe'] if not c.get('isDelisted')}
    def one(n): return n, {dt.datetime.fromtimestamp(c['t'] / 1e3, UTC).date(): (float(c['h']), float(c['l']), float(c['v']) * (float(c['h']) + float(c['l'])) / 2) for c in ask({'type': 'candleSnapshot', 'req': {'coin': n, 'interval': '1d', 'startTime': epoch(over) * 1000, 'endTime': epoch(end) * 1000 - 1}})}
    with cf.ThreadPoolExecutor(6) as ex: X = dict(ex.map(one, own))
    def goods(n, x, w): t = n.split(':')[-1]; return not (t in COIN + ['XMR', 'TOTAL2', 'OTHERS', 'BTCD', 'HYPE2'] or own[n] in ('', 'hyna') and t not in ('PAXG', 'GOLD', 'SILVER'))
    return total(X, goods, over, end, 150)


def fetch(over, end):
    jobs = {**{m: (from_yahoo, m) for m in YAHOO}, 'CN': (csi300,), 'SI': (silver,), 'BN': (binance,), 'OK': (okx,), 'BY': (bybit,), 'HL': (hyperliquid,)}; out = {}; fail = {}
    def run(m):
        t = time.time(); f, *a = jobs[m]
        try: out[m] = f(*a, over, end); say = f'{len(out[m])} 周，{time.time() - t:.0f} 秒'
        except Exception as e: fail[m] = (str(e) if type(e) is ConnectionError else f'{type(e).__name__} {e}')[:200]; say = '没取到，' + fail[m]
        sys.stdout.write(f'  {LABEL[m]}：{say}\n'); sys.stdout.flush()
    with cf.ThreadPoolExecutor(8) as ex: list(ex.map(run, ['BN', 'HL', 'OK', 'BY', *[m for m in jobs if m not in VENUE]]))
    return out, fail


# ---------------------------------------------------------------- 算灯
class Board:
    """old：2025 年 7 月以前的历史，没有就从 STATE 接着算。weeks：{周一: {市场: '低,高,成交额' 或 '全部,只算币'}}"""
    def __init__(self, weeks, old=()):
        self.W = weeks; self.G = collections.defaultdict(dict); self.C = collections.defaultdict(dict); self.full = bool(old); self.memo = {}
        for r in old:
            z = r['depth_bn'] if 'depth_bn' in r else self.depth(r['low'], r['high'], r['turnover_bn']); w = D(r['week']); self.G[r['market']][w] = z
            if r['market'] in VENUE: self.C[r['market']][w] = z
        for w, d in weeks.items():
            for m, s in d.items():
                if m == 'week': continue
                v = [float(x) for x in s.split(',')]; self.G[m][w] = v[0] if len(v) == 2 else self.depth(*v)
                if len(v) == 2: self.C[m][w] = v[1]
    @staticmethod
    def depth(l, h, t): return t / ((h - l) / ((h + l) / 2) * 100) if t > 0 and h > l else 0.
    @staticmethod
    def roll(m, w):   # 合约换月的那几周，成交分在两张合约上，不算
        if m == 'CL': return 15 <= (w + DAY * 2).day <= 21
        f = w + DAY * 4; q = f.month % 3 == 0
        return q and f.day <= 21 if m == 'ZN' else m in ('ES', 'NQ', 'RTY') and q and 15 <= f.day <= 21
    def level(self, m, coins=False):
        """每周的水位，取对数，0 是平常：最近 8 周的中间值，比再往前 52 周的中间值"""
        if (m, coins) in self.memo: return self.memo[m, coins]
        if m in CLASS or m == 'ALL':
            part = [self.level(x) for x in (CLASS[m] if m != 'ALL' else [c for c in CLASS if c != '加密'])]; out = {w: sum(p[w] for p in part) / len(part) for w in set.intersection(*map(set, part))}
        else:
            S = (self.C if coins else self.G)[m]; ws = sorted(S); g = [None if S[w] <= 0 or self.roll(m, w) else math.log(S[w]) for w in ws]; out = {}
            for j, w in enumerate(ws):
                p = []
                for q in range(j, -1, -1):
                    if g[q] is not None: p.append(q)
                    if len(p) == RECENT: break
                if len(p) == RECENT and p[-1] >= YEAR: out[w] = st.median(g[q] for q in p) - st.median(x for x in g[p[-1] - YEAR:p[-1]] if x is not None)
        self.memo[m, coins] = out; return out
    def lamps(self, m):
        """[(周, 灯, 水位的对数)]。差灯涨回 90 才离开，好灯跌到 110 才离开；变了以后 8 周内不掉头，往同一个方向可以接着变"""
        L = self.level(m); out = []; on = at = None; way = 0
        rows = sorted(set().union(*self.G.values())) if m in CLASS or m == 'ALL' else sorted(self.G[m]); spot = {w: i for i, w in enumerate(rows)}; go_from = None
        if not self.full and m in STATE:     # Anthropic、SpaceX 的数据从上市起就全，不用起点
            on, d, u = STATE[m].split(); at = monday(D(d)); way = 1 if u == '升' else -1; go_from = FROZEN
        for w in sorted(L):
            if go_from and w <= go_from: continue
            k = math.exp(L[w]); zone = STEP[0 if k <= LOW else 2 if k >= HIGH else 1]
            if on is None: on = zone
            else:
                want = on if on == '差' and k < LOW + STAY or on == '好' and k > HIGH - STAY else zone; go = (STEP.index(want) > STEP.index(on)) - (STEP.index(want) < STEP.index(on))
                if go and (at is None or go == way or spot[w] - spot.get(at, -99) >= HOLD): on, at, way = want, w, go
            out.append((w, on, L[w]))
        return out
    def shown(self):
        """页面上那 16 盏：个股只上前三只有灯的"""
        lit = [m for m in STOCK if self.level(m)][:3]; return [m for m in NAME if m != 'ALL' and (m not in STOCK or m in lit)]


pct = lambda x: round(100 * math.exp(x))
space = lambda s: s + ' ' if s[-1].isascii() else s


def brief(board, before, late=()):
    """before：上次更新到的那一周。写成能直接发出去的几行字"""
    mine = board.shown(); old, new, num = {}, {}, {}
    for m in ['ALL', *mine]:
        r = board.lamps(m); a = [x for x in r if x[0] <= before]; old[m] = a[-1][1] if a else (STATE.get(m) or r[0][1])[0]; new[m] = r[-1][1] if r else old[m]; L = board.level(m); num[m] = L[max(L)]
    way = lambda m: f'从{old[m]}{"升" if STEP.index(new[m]) > STEP.index(old[m]) else "降"}到{new[m]}'
    L = board.level('ALL'); ws = sorted(board.W); w = max(L); b = ws.index(w) - 2; T = []; g = {}
    T.append(f'整体资本市场{way("ALL") if old["ALL"] != new["ALL"] else "还是" + new["ALL"]}，水位 {pct(L[w])}' + (f'，两周前 {pct(L[ws[b]])}' if b >= 0 and ws[b] in L else '') + '。平常算 100，120 以上好，80 以下差。')
    T.append('，'.join(f'{c} {pct(board.level(c)[max(board.level(c))])}' for c in CLASS) + '。')
    for m in mine:
        if old[m] != new[m]: g.setdefault(way(m), []).append(NAME[m])
    T.append('这两周变了的灯：' + '；'.join(space('、'.join(v)) + k for k, v in g.items()) + '。' if g else '这两周没有灯变。')
    for s in '好中差': v = sorted((m for m in mine if new[m] == s), key=lambda m: -num[m]); T.append(f'{s}：' + ('、'.join(NAME[m] for m in v) or '没有') + '。')
    late = [NAME[m] for m in mine if m in late]
    if late: T.append(space('、'.join(late)) + '这次没取到新数据，先用之前的。')
    return '\n'.join(T + [LINK])


# ---------------------------------------------------------------- 主流程
numbers = lambda s: [float(x) for x in s.split(',')]


def reasons(markets, fail, other):
    """原因一样的写在一起：比特币、标普（query1.finance.yahoo.com 连不上）"""
    g = {}
    for m in markets: g.setdefault(fail.get(m, other), []).append(LABEL[m])
    return '；'.join('、'.join(v) + f'（{k}）' for k, v in g.items()) or '无'


size = lambda v: v[0] if len(v) == 2 else Board.depth(*v)


def trial(W, newest):
    R, fail = fetch(newest - WEEK, newest + WEEK); far = []
    for m in EVERY:
        for w in (newest - WEEK, newest):
            if w not in R.get(m, {}) or m not in W.get(w, {}) or Board.roll(m, w): continue
            x, y = size(R[m][w]), size(numbers(W[w][m]))
            if y > 0 and abs(x / y - 1) > .1: far.append(f'{space(LABEL[m])}{w} 那周，这次 {x:.4g}，存的 {y:.4g}')
    none = [m for m in EVERY if newest not in R.get(m, {})]
    print('没取到：' + reasons(none, fail, '来源里没有这一周')); print('跟存的差 10% 以上：' + ('；'.join(far) or '无')); done(False, trial='false' if none or far else 'true')
    if none or far: sys.exit(1)
    print(f'{len(EVERY)} 个来源都取到了，跟存的对得上。什么都没写')


def main():
    p = argparse.ArgumentParser(); p.add_argument('--force', action='store_true'); p.add_argument('--trial', action='store_true'); p.add_argument('--ok', default=''); p.add_argument('--bars'); p.add_argument('--today'); p.add_argument('--check', action='store_true', help='只看要不要更新'); a = p.parse_args(); V = {}
    file = os.path.join(ROOT, 'data', 'weeks.json'); past = os.path.join(ROOT, 'data', 'old.json')
    if a.bars:
        W = {}
        for s in open(a.bars, encoding='utf-8'):
            try: o = json.loads(s)
            except ValueError: continue
            if 'data' in o: W[D(o['id'])] = o['data']; V[D(o['id'])] = o['version']
        old = []
    else: W = {D(d['week']): d for d in json.load(open(file, encoding='utf-8'))}; old = json.load(open(past, encoding='utf-8'))['rows'] if os.path.exists(past) else []
    end = monday(D(a.today) if a.today else dt.datetime.now(UTC).date()); last = end - WEEK
    newest = max(w for w in W if sum(m in W[w] for m in EVERY) >= 15)             # 数据基本齐全的最新一周
    if a.trial: return trial(W, newest)
    born = {m: min((w for w in W if m in W[w]), default=end) for m in EVERY}      # 上市以前的周不用补
    todo = {m: [w for w in (last - WEEK * i for i in range(6)) if w > born[m] and m not in W.get(w, {})] for m in EVERY}; need = sorted({w for v in todo.values() for w in v})
    if not need: print('已经是最新，什么都不用做'); return done(False)
    if (last - newest).days < 14 and not a.force: print(f'这周不用更新，数据到 {newest + DAY * 6}，两周补一次'); return done(False)
    print('要补的周：', [str(w) for w in need])
    if a.check: return done(False)
    over = need[0] - WEEK; R, fail = fetch(over, end); sure = {x.strip() for x in a.ok.split(',')}; bad = []; got = collections.defaultdict(dict)
    cell = lambda w, m: numbers(W[w][m])
    for m in EVERY:
        if m not in R: continue
        if m == 'JP':
            for w in need:
                if w not in R[m] and over in R[m]: R[m][w] = (0., 0., 0.)          # 整周休市
        if over in R[m] and m in W.get(over, {}) and m not in sure and not Board.roll(m, over):   # 上次最后一周再取一遍，跟存的对得上才往下写
            x, y = size(R[m][over]), size(cell(over, m))
            if not (x == y == 0 or y > 0 and abs(x / y - 1) <= .1): bad.append(f'{LABEL[m]}（{m}）{over} 那周这次算出来 {x:.4g}，存的是 {y:.4g}'); continue
        h = [z for z in (size(cell(w, m)) for w in sorted(W) if m in W[w] and not Board.roll(m, w)) if z > 0][-8:]; mid = st.median(h) if h else 0
        for w in todo[m]:
            if w not in R[m]: continue
            v = R[m][w]; z = size(v); shut = m in ('CN', 'JP') and v[2] == 0; free = m in sure or shut or Board.roll(m, w)   # 休市的、换月的周本来就不算，不用拦
            if not free and (z <= 0 or len(v) == 2 and not 0 < v[1] <= v[0] * 1.001 or mid and not .12 < z / mid < 8): bad.append(f'{LABEL[m]}（{m}）{w} 那周算出来 {z:.4g}，最近 8 周的中间值是 {mid:.4g}'); continue
            got[w][m] = ','.join(f'{x:.6g}' for x in v)
    miss = [m for m in EVERY if todo[m] and not any(m in got[w] for w in todo[m])]
    print('没拿到（下次会自动补）：' + reasons(miss, fail, '来源还没出全，或者数字不对劲')); print('没写进去，要人看一眼：' + ('；'.join(bad) or '无'))
    if len(miss) > 8: print('大半都没取到，这次不写'); sys.exit(2)
    before = newest
    for w in sorted(got):
        if not got[w]: continue
        W[w] = {'week': str(w), **{k: v for k, v in W.get(w, {}).items() if k != 'week'}, **got[w]}
        if a.bars: json.dump(W[w], open(f'{w}.json', 'w')); print(f'写 data/liquidity/weeks/{w}  文件 {os.path.abspath(str(w))}.json  ' + (f'ifVersion {V[w]}' if w in V else '新的，不带 ifVersion'))
    if not a.bars: open(file, 'w', encoding='utf-8').write('[\n' + ',\n'.join(json.dumps(W[w], ensure_ascii=False) for w in sorted(W)) + '\n]\n')
    text = brief(Board(W, old), before, miss); open('brief.txt' if a.bars else os.path.join(ROOT, 'brief.txt'), 'w', encoding='utf-8').write(text + ('\n\n没写进去，要人看一眼：\n' + '\n'.join(bad) if bad and not a.bars else '')); print('\n简报：\n' + text); done(True)


def done(yes, **more):   # 告诉 GitHub Actions 这次有没有更新、试跑通没通
    f = os.environ.get('GITHUB_OUTPUT')
    if f: open(f, 'a').write(''.join(f'{k}={v}\n' for k, v in {'updated': 'true' if yes else 'false', **more}.items()))


if __name__ == '__main__': main()
