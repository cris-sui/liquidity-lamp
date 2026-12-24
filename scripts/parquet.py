"""只用标准库读一个简单的 parquet 文件（Bybit 的公开存档就是这种）。装了 pyarrow 就用 pyarrow。"""
import base64, ctypes, io, json, struct, subprocess


def read(blob, want):
    """返回 {列名: 数值列表}。时间列是纳秒整数。"""
    try:
        import pyarrow.parquet as pq
    except ImportError:
        return read_many([blob], want)[0]
    t = pq.read_table(io.BytesIO(blob), columns=want)
    return {c: t.column(c).cast('int64' if c == 'date' else 'float64').to_pylist() for c in want}


def read_many(blobs, want):
    try:
        import pyarrow.parquet  # noqa: F401
        return [read(b, want) for b in blobs]
    except ImportError:
        pass
    plans = [pages(b, want) for b in blobs]
    frames = [f for p in plans for col in p.values() for f in col['frames']]
    raw = iter(unzstd(frames))
    return [{c: decode(col, [next(raw) for _ in col['frames']]) for c, col in p.items()} for p in plans]


def unzstd(frames):
    """frames: [(压缩数据, 压缩方式)]，方式 6 是 zstd，0 是没压缩"""
    todo = [f for f, codec in frames if codec == 6]; done = []
    for way in (by_python, by_system, by_node):       # 有哪个用哪个，都不用另外装
        try: done = way(todo) if todo else []; break
        except (ImportError, OSError): continue
    else: raise ValueError('解不开 zstd：换 Python 3.14，或者装 Node 22.15 以上')
    done = iter(done)
    res = []
    for f, codec in frames:
        if codec not in (0, 6):
            raise ValueError(f'没见过的压缩方式 {codec}，请装 pyarrow')
        res.append(next(done) if codec == 6 else f)
    return res


def by_python(todo):      # Python 3.14 起自带
    from compression import zstd
    return [zstd.decompress(f) for f in todo]


def by_system(todo):      # 系统里的 libzstd，Ubuntu、Debian、Amazon Linux 都有
    lib = ctypes.CDLL('libzstd.so.1'); size = ctypes.c_size_t; out = []
    lib.ZSTD_getFrameContentSize.restype = ctypes.c_ulonglong; lib.ZSTD_getFrameContentSize.argtypes = [ctypes.c_char_p, size]
    lib.ZSTD_decompress.restype = size; lib.ZSTD_decompress.argtypes = [ctypes.c_char_p, size, ctypes.c_char_p, size]
    lib.ZSTD_isError.argtypes = [size]
    for f in todo:
        n = lib.ZSTD_getFrameContentSize(f, len(f))
        for room in [n] if n < 1 << 31 else [len(f) * k + 1024 for k in (16, 256, 4096)]:     # 没写明多大的，就从小往大试
            box = ctypes.create_string_buffer(max(room, 1)); got = lib.ZSTD_decompress(box, room, f, len(f))
            if not lib.ZSTD_isError(got): break
        else: raise ValueError('这份 zstd 数据是坏的')
        out.append(box.raw[:got])
    return out


def by_node(todo):
    js = ("const z=require('zlib');let s='';process.stdin.on('data',d=>s+=d).on('end',()=>process.stdout.write("
          "JSON.stringify(JSON.parse(s).map(x=>z.zstdDecompressSync(Buffer.from(x,'base64')).toString('base64')))))")
    out = subprocess.run(['node', '-e', js], input=json.dumps([base64.b64encode(f).decode() for f in todo]), capture_output=True, text=True)
    if out.returncode: raise OSError('Node 太旧')
    return [base64.b64decode(x) for x in json.loads(out.stdout)]


class Thrift:
    """parquet 的文件头用 thrift 紧凑格式写，这里只管读成 {编号: 值}"""
    def __init__(self, b, i=0): self.b, self.i = b, i
    def uvar(self):
        n = s = 0
        while True:
            c = self.b[self.i]; self.i += 1; n |= (c & 127) << s; s += 7
            if c < 128: return n
    def zig(self): n = self.uvar(); return (n >> 1) ^ -(n & 1)
    def value(self, t):
        if t in (1, 2): return t == 1
        if t == 3: self.i += 1; return self.b[self.i - 1]
        if t in (4, 5, 6): return self.zig()
        if t == 7: self.i += 8; return struct.unpack('<d', self.b[self.i - 8:self.i])[0]
        if t == 8: n = self.uvar(); self.i += n; return self.b[self.i - n:self.i]
        if t in (9, 10):
            h = self.b[self.i]; self.i += 1; n = h >> 4
            if n == 15: n = self.uvar()
            return [self.value(h & 15) for _ in range(n)] if h & 15 not in (1, 2) else [self.value(3) == 1 for _ in range(n)]
        if t == 12: return self.struct()
        raise ValueError(t)
    def struct(self):
        out = {}; last = 0
        while True:
            h = self.b[self.i]; self.i += 1
            if h == 0: return out
            last = last + (h >> 4) if h >> 4 else self.zig()
            out[last] = self.value(h & 15)


def pages(blob, want):
    n = int.from_bytes(blob[-8:-4], 'little'); meta = Thrift(blob[-8 - n:-8]).struct()
    optional = {s[4].decode(): s.get(3) == 1 for s in meta[2][1:]}
    cols = {c: {'frames': [], 'heads': [], 'type': None, 'optional': optional[c]} for c in want}
    for group in meta[4]:
        for chunk in group[1]:
            m = chunk[3]; name = m[3][0].decode()
            if name not in cols: continue
            col = cols[name]; col['type'] = m[1]; at = m.get(11) or m[9]; end = at + m[7]
            while at < end:
                t = Thrift(blob, at); h = t.struct(); body = blob[t.i:t.i + h[3]]; at = t.i + h[3]; lev = b''
                if h[1] == 3:   # 第二版数据页：前面的层级信息不压缩
                    k = h[8].get(5, 0) + h[8].get(6, 0); lev, body = body[:k], body[k:]; codec = m[4] if h[8].get(7, True) else 0
                else: codec = m[4]
                col['frames'].append((body, codec)); col['heads'].append((h, lev))
    return cols


def runs(b, width, count):   # 位压缩和重复值混着写的整数
    out = []; t = Thrift(b); size = (width + 7) // 8
    while len(out) < count:
        h = t.uvar()
        if h & 1:
            n = (h >> 1) * 8; x = int.from_bytes(t.b[t.i:t.i + n * width // 8], 'little'); t.i += n * width // 8
            out += [(x >> (i * width)) & ((1 << width) - 1) for i in range(n)]
        else: out += [int.from_bytes(t.b[t.i:t.i + size], 'little')] * (h >> 1); t.i += size
    return out[:count]


def decode(col, raws):
    fmt = {1: 'i', 2: 'q', 4: 'f', 5: 'd'}[col['type']]; size = struct.calcsize(fmt); book = None; out = []
    plain = lambda b, n: list(struct.unpack(f'<{n}{fmt}', b[:n * size]))
    for (h, lev), b in zip(col['heads'], raws):
        if h[1] == 2: book = plain(b, h[7][1]); continue
        two = h[1] == 3; p = h[8] if two else h[5]; n = p[1]; enc = p[4] if two else p[2]; here = [1] * n
        if col['optional']:
            if two: here = runs(lev[p.get(6, 0):], 1, n)
            else: k = int.from_bytes(b[:4], 'little'); here = runs(b[4:4 + k], 1, n); b = b[4 + k:]
        k = sum(here); v = iter(plain(b, k) if enc == 0 else [book[i] for i in runs(b[1:], b[0], k)] if enc in (2, 8) else 1 / 0)
        out += [next(v) if x else None for x in here]
    return out
