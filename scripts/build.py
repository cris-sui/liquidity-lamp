#!/usr/bin/env python3
"""把 src/ 里的页面、字体和 data/ 里的数据合成一个 index.html。数据全在里面，断网也能打开。"""
import base64, json, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
read = lambda p: open(os.path.join(ROOT, p), encoding='utf-8').read()
font = lambda p: 'data:font/woff;base64,' + base64.b64encode(open(os.path.join(ROOT, p), 'rb').read()).decode()
data = lambda p: json.dumps(json.loads(read(p)), ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')

page = read('src/page.html').replace('%%NUM%%', font('src/num.woff')).replace('%%HEAD%%', font('src/head.woff')); assert '%%' not in page
cut = page.index('<script>'); body, code = page[:cut], page[cut:]
html = f'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>流动性提示器</title>
<style>html,body{{margin:0;background:#fff}}</style>
</head>
<body>
<div id="dash-root">
{body}</div>
<script type="application/json" id="data-old">{data('data/old.json')}</script>
<script type="application/json" id="data-weeks">{data('data/weeks.json')}</script>
<script>{read('src/runtime.js')}</script>
{code}</body>
</html>
'''
open(os.path.join(ROOT, 'index.html'), 'w', encoding='utf-8').write(html); print('index.html', len(html.encode()) // 1024, 'KB')
