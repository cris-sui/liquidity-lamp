#!/usr/bin/env python3
"""在自己的服务器上跑。install.sh 会设好定时和网页，平时不用管它。

  python3 vps/lamp.py run      更新一次：取数、重做网页、推简报。不满两周什么都不做
  python3 vps/lamp.py serve    开网页，只给看 index.html 这一个文件
  python3 vps/lamp.py push     试推一条
"""
import functools, gzip, http.server, json, os, shutil, subprocess, sys, tempfile, time, urllib.request as ur

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
with open(os.path.join(HERE, 'settings'), encoding='utf-8') as f: CONF = dict(s.strip().split('=', 1) for s in f if '=' in s and s[0] != '#')


def post(url, body): ur.urlopen(ur.Request(url, json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=30).read()


def push(text):
    """填了 Telegram 就发 Telegram，填了 ntfy 就发 ntfy，都填就都发"""
    ways = {}
    if CONF.get('TG_TOKEN') and CONF.get('TG_CHAT'): ways['Telegram'] = ('https://api.telegram.org/bot' + CONF['TG_TOKEN'] + '/sendMessage', {'chat_id': CONF['TG_CHAT'], 'text': text})
    if CONF.get('NTFY'): ways['ntfy'] = ('https://ntfy.sh/', {'topic': CONF['NTFY'], 'message': text, 'click': CONF.get('URL', '')})
    print(text)
    for name, (url, body) in ways.items():
        for k in range(4):
            try: post(url, body); print(f'{name} 推出去了'); break
            except Exception as e: print(f'{name} 没推成：{type(e).__name__} {getattr(e, "code", "")}', flush=True); time.sleep(5 * k + 5)


def script(name, env):
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', name)], cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8'); print(r.stdout, flush=True)
    return r.returncode, '\n'.join(r.stdout.strip().split('\n')[-3:])


def run(wait=3600):
    with tempfile.TemporaryDirectory() as t:
        note = os.path.join(t, 'note'); env = {**os.environ, 'PYTHONUTF8': '1', 'PAGE_URL': CONF.get('URL', ''), 'GITHUB_OUTPUT': note}
        for k in range(3):                             # 没取成就隔一小时再试，一共三次
            if k: time.sleep(wait)
            open(note, 'w').close(); bad, said = script('update.py', env)
            if not bad: break
        else: return push('流动性提示器这次没更新成，试了三次。\n' + said)
        if 'updated=true' not in open(note).read(): return
    for name in ['build.py', *(['check.py'] if shutil.which('node') else [])]:      # 没装 Node 就不做页面核对
        bad, said = script(name, env)
        if bad: return push('流动性提示器：数据取到了，网页没做成。\n' + said)
    with open(os.path.join(ROOT, 'brief.txt'), encoding='utf-8') as f: push(f.read().strip())


@functools.lru_cache(2)
def page(stamp, small):
    with open(os.path.join(ROOT, 'index.html'), 'rb') as f: body = f.read()
    return gzip.compress(body) if small else body


class Page(http.server.BaseHTTPRequestHandler):
    timeout = 15; server_version = 'lamp'; sys_version = ''
    def do_GET(self):
        if self.path.split('?')[0].strip('/') != CONF['KEY']: return self.send_error(404)
        small = 'gzip' in self.headers.get('Accept-Encoding', ''); body = page(os.path.getmtime(os.path.join(ROOT, 'index.html')), small); self.send_response(200)
        for k, v in {'Content-Type': 'text/html; charset=utf-8', 'Content-Length': len(body), 'Cache-Control': 'no-cache', 'X-Robots-Tag': 'noindex', **({'Content-Encoding': 'gzip'} if small else {})}.items(): self.send_header(k, str(v))
        self.end_headers()
        if self.command == 'GET': self.wfile.write(body)
    do_HEAD = do_GET
    def log_message(self, *a): pass


def serve(): http.server.ThreadingHTTPServer(('', int(CONF['PORT'])), Page).serve_forever()


if __name__ == '__main__':
    what = sys.argv[1] if len(sys.argv) > 1 else ''
    if what == 'run': run()
    elif what == 'serve': serve()
    elif what == 'push': push('流动性提示器装好了，以后的简报就推到这里。\n' + CONF.get('URL', ''))
    else: print(__doc__)
