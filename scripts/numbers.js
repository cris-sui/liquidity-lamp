// 不开浏览器，直接跑页面里的算法，把页面上会显示的数字打印成 JSON。给 check.py 用。
const fs = require('fs'), path = require('path'), root = path.join(__dirname, '..');
const page = fs.readFileSync(path.join(root, 'src/page.html'), 'utf8'), code = page.slice(page.indexOf('<script>') + 8, page.lastIndexOf('</script>'));
const json = (f) => JSON.parse(fs.readFileSync(path.join(root, f), 'utf8')), raw = {weeks: json('data/old.json').rows, recent: json('data/weeks.json')}, table = {}, made = {};
const data = (id) => { if (!(id in made)) made[id] = table[id] ? table[id].fn(...table[id].inputs.map((x) => data(x).data)) : raw[id]; return {status: made[id] ? 'ok' : 'missing', data: made[id] || []}; };
const dash = {data, calc: (id, t) => { table[id] = t; }, draw: () => {}, colors: [], onData: (f) => f()};
const {real, lit1, hits} = new Function('dash', 'document', 'window', code + '\n;return {real, lit1, hits};')(dash, {}, {});
console.log(JSON.stringify({now: data('now').data, score: data('score').data, tally: data('tally').data, stir: data('stir').data, corner: data('corner').data, shown: real(lit1), hits: [0, 1, 2, 3, 4].map((k) => hits(k).map((r) => r.market)), flips: data('lights').data.filter((r) => r.flip).map((r) => [r.market, r.end, r.light]), stirs: data('lights').data.filter((r) => r.act_flip).map((r) => [r.market, r.end, r.act])}));
