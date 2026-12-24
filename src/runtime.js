// 页面原来跑在 Claude 上，要用它提供的几个接口：dash.data 取数据，dash.calc 登记一张算出来的表，dash.draw 登记一处画什么。
// 离开 Claude 以后，这几行顶替它们。
(() => {
  const read = (id) => JSON.parse(document.getElementById('data-' + id).textContent);
  const raw = {weeks: () => read('old').rows, recent: () => read('weeks')}, table = {}, made = {}, art = {};
  const data = (id) => { if (!(id in made)) made[id] = table[id] ? table[id].fn(...table[id].inputs.map((x) => data(x).data)) : raw[id] ? raw[id]() : null; return made[id] ? {status: 'ok', data: made[id]} : {status: 'missing', data: []}; };
  const draw = (name, fn) => { if (fn) art[name] = fn; else document.querySelectorAll(`[data-draw="${name}"]`).forEach((e) => art[name](e)); };
  window.dash = {data, draw, calc: (id, t) => { table[id] = t; }, colors: [], onData: (f) => f()};
  const all = () => { for (const n in art) draw(n); }; let wide = 0;
  addEventListener('DOMContentLoaded', () => document.fonts.ready.then(() => { wide = innerWidth; all(); document.body.dataset.ok = 1; }));
  addEventListener('resize', () => { if (innerWidth !== wide) { wide = innerWidth; all(); } });
})();
