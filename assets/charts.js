// Draws the three graphs from graphs/graphs.json. Plain SVG, no libraries.
(async () => {
  const g = await (await fetch('graphs.json')).json();
  const NS = 'http://www.w3.org/2000/svg';
  const FAMS = Object.keys(g.families);
  const SHAPES = ['circle', 'square', 'triangle', 'diamond', 'tri-down', 'hex'];
  const shapeOf = f => SHAPES[FAMS.indexOf(f) % SHAPES.length];
  const el = (tag, attrs = {}, parent) => {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    if (parent) parent.appendChild(e);
    return e;
  };
  const txt = (p, x, y, s, a = {}) => { const t = el('text', { x, y, 'font-size': 12, ...a }, p); t.textContent = s; return t; };

  // tooltip
  const tip = document.createElement('div');
  tip.style.cssText = 'position:fixed;pointer-events:none;background:#0b0b0f;color:#fff;font:13px/1.4 Inter,system-ui,sans-serif;padding:8px 10px;border-radius:8px;opacity:0;transition:opacity .1s;z-index:50;max-width:280px';
  document.body.appendChild(tip);
  const hover = (node, html) => {
    node.addEventListener('mousemove', e => { tip.innerHTML = html; tip.style.opacity = 1; tip.style.left = (e.clientX + 14) + 'px'; tip.style.top = (e.clientY + 14) + 'px'; });
    node.addEventListener('mouseleave', () => { tip.style.opacity = 0; });
  };

  function marker(p, fam, x, y, r, hollow) {
    const c = g.families[fam] || '#888';
    const a = { fill: hollow ? '#fff' : c, stroke: hollow ? c : '#fff', 'stroke-width': 2 };
    const s = shapeOf(fam);
    if (s === 'circle') return el('circle', { cx: x, cy: y, r, ...a }, p);
    if (s === 'square') return el('rect', { x: x - r, y: y - r, width: 2 * r, height: 2 * r, rx: 1.5, ...a }, p);
    const pts = { triangle: [[0, -1.2], [1.1, .8], [-1.1, .8]], 'tri-down': [[0, 1.2], [1.1, -.8], [-1.1, -.8]],
      diamond: [[0, -1.3], [1.1, 0], [0, 1.3], [-1.1, 0]],
      hex: [[1, 0], [.5, .87], [-.5, .87], [-1, 0], [-.5, -.87], [.5, -.87]] }[s];
    return el('polygon', { points: pts.map(([u, v]) => `${x + u * r},${y + v * r}`).join(' '), ...a }, p);
  }

  function axes(svg, m, W, H) {
    el('line', { x1: m.l, x2: W - m.r, y1: H - m.b, y2: H - m.b, stroke: '#d4d7df' }, svg);
  }
  const grid = (svg, m, W, y) => el('line', { x1: m.l, x2: W - m.r, y1: y, y2: y, stroke: '#eef0f4' }, svg);
  const empty = (svg, msg) => txt(svg, 480, 200, msg, { 'text-anchor': 'middle', 'font-size': 15 });

  // ---------- 1. price vs shared-benchmark average ----------
  (() => {
    const svg = document.getElementById('scatter'); if (!svg) return;
    const pts = g.scatter.points; if (!pts.length) return empty(svg, 'No matched models yet');
    const W = 960, H = 520, m = { l: 60, r: 24, t: 16, b: 52 };
    const xs = pts.map(p => Math.log10(p.x)), ys = pts.map(p => p.y);
    let x0 = Math.floor(Math.min(...xs)), x1 = Math.ceil(Math.max(...xs)); if (x0 === x1) x1++;
    const y0 = Math.max(0, Math.floor(Math.min(...ys) / 10) * 10 - 10), y1 = Math.min(100, Math.ceil(Math.max(...ys) / 10) * 10 + 5);
    const X = v => m.l + (Math.log10(v) - x0) / (x1 - x0) * (W - m.l - m.r);
    const Y = v => H - m.b - (v - y0) / (y1 - y0) * (H - m.t - m.b);
    for (let v = y0; v <= y1; v += 10) { grid(svg, m, W, Y(v)); txt(svg, m.l - 10, Y(v) + 4, v, { 'text-anchor': 'end' }); }
    for (let e = x0; e <= x1; e++) for (const k of [1, 2, 5]) {
      const v = k * 10 ** e; if (Math.log10(v) > x1) continue;
      el('line', { x1: X(v), x2: X(v), y1: m.t, y2: H - m.b, stroke: k === 1 ? '#eef0f4' : '#f6f7f9' }, svg);
      if (k === 1 || (x1 - x0) <= 2) txt(svg, X(v), H - m.b + 18, '$' + (v < 1 ? v.toFixed(2) : v), { 'text-anchor': 'middle' });
    }
    axes(svg, m, W, H);
    txt(svg, (W + m.l) / 2, H - 10, 'Blended price, USD per 1M tokens (log scale)', { 'text-anchor': 'middle', fill: '#6b7080' });
    txt(svg, 16, (H - m.b + m.t) / 2, 'Shared-benchmark average (%)', { transform: `rotate(-90 16 ${(H - m.b + m.t) / 2})`, 'text-anchor': 'middle', fill: '#6b7080' });
    const best = {};
    pts.forEach(p => { if (!best[p.family] || p.y > best[p.family].y) best[p.family] = p; });
    pts.forEach(p => {
      const gx = el('g', {}, svg);
      el('circle', { cx: X(p.x), cy: Y(p.y), r: 14, fill: 'transparent' }, gx);
      marker(gx, p.family, X(p.x), Y(p.y), 6);
      hover(gx, `<b>${p.model}</b><br>${p.family} · avg ${p.y.toFixed(1)}<br>$${p.input.toFixed(2)} in / $${p.output.toFixed(2)} out per 1M<br>blended $${p.x.toFixed(2)}`);
    });
    const boxes = [];
    Object.values(best).sort((a, b) => b.y - a.y).forEach(p => {
      const w = p.model.length * 6, x = Math.min(X(p.x) + 10, W - m.r - w), y = Y(p.y) - 8;
      const hit = boxes.some(b => x < b.x + b.w && x + w > b.x && y - 11 < b.y && y > b.y - 11);
      if (!hit) { boxes.push({ x, y, w }); txt(svg, x, y, p.model, { 'font-size': 11, fill: '#3f4350' }); }
    });
  })();

  // ---------- 2. best per family, per benchmark ----------
  (() => {
    const svg = document.getElementById('bars'); if (!svg) return;
    const ms = g.bars.models, bs = g.bars.benchmarks; if (!ms.length) return empty(svg, 'No data yet');
    const W = 960, H = 420, m = { l: 48, r: 16, t: 16, b: 64 };
    const Y = v => H - m.b - v / 100 * (H - m.t - m.b);
    for (let v = 0; v <= 100; v += 20) { grid(svg, m, W, Y(v)); txt(svg, m.l - 10, Y(v) + 4, v, { 'text-anchor': 'end' }); }
    const gw = (W - m.l - m.r) / bs.length, bw = Math.min(26, (gw - 24) / ms.length - 2);
    bs.forEach((b, i) => {
      const gx = m.l + i * gw + (gw - ms.length * (bw + 2)) / 2;
      ms.forEach((p, j) => {
        const v = p.scores[b], x = gx + j * (bw + 2), y = Y(v);
        const r = el('path', { d: `M${x},${Y(0)} V${y + 4} q0,-4 4,-4 h${bw - 8} q4,0 4,4 V${Y(0)} Z`, fill: g.families[p.family] }, svg);
        hover(r, `<b>${p.model}</b><br>${(g.bench_names || {})[b] || b}: ${v.toFixed(1)}%`);
      });
      txt(svg, m.l + i * gw + gw / 2, H - m.b + 20, (g.bench_names || {})[b] || b, { 'text-anchor': 'middle' });
    });
    axes(svg, m, W, H);
      })();

  // ---------- 3. joke: version number vs release date ----------
  (() => {
    const svg = document.getElementById('joke'); if (!svg) return;
    const js = g.joke; if (!js.length) return empty(svg, 'No dated models yet');
    const W = 960, H = 460, m = { l: 28, r: 16, t: 12, b: 40 };
    const ts = js.map(j => Date.parse(j.date)), vs = js.map(j => j.v);
    const t0 = Math.min(...ts), t1 = Math.max(...ts) || t0 + 1, v1 = Math.ceil(Math.max(...vs)) + 0.5;
    const X = t => m.l + (t - t0) / ((t1 - t0) || 1) * (W - m.l - m.r);
    const Y = v => H - m.b - v / v1 * (H - m.t - m.b);
    for (let v = 0; v <= v1; v += 0.5) {
      el('line', { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), stroke: v % 1 ? '#f6f7f9' : '#eef0f4' }, svg);
      txt(svg, m.l - 4, Y(v) + 1.6, v.toFixed(1), { 'text-anchor': 'end', 'font-size': 5, class: 'vtick' });
    }
    for (let y = new Date(t0).getUTCFullYear(); y <= new Date(t1).getUTCFullYear() + 1; y++) {
      const t = Date.UTC(y, 0, 1); if (t < t0 || t > t1) continue;
      el('line', { x1: X(t), x2: X(t), y1: m.t, y2: H - m.b, stroke: '#eef0f4' }, svg);
      txt(svg, X(t), H - m.b + 16, y, { 'text-anchor': 'middle' });
    }
    axes(svg, m, W, H);
    txt(svg, (W + m.l) / 2, H - 6, 'Release date', { 'text-anchor': 'middle', fill: '#6b7080', 'font-size': 11 });
    js.forEach(j => {
      const gx = el('g', {}, svg);
      el('circle', { cx: X(Date.parse(j.date)), cy: Y(j.v), r: 10, fill: 'transparent' }, gx);
      marker(gx, j.family, X(Date.parse(j.date)), Y(j.v), 4.5, j.src !== 'Epoch AI release date');
      hover(gx, `<b>${j.model}</b><br>version ${j.v} · ${j.date}<br>${j.src}`);
    });
  })();

  // shape key in legends
  document.querySelectorAll('.legend span').forEach(s => {
    const f = s.textContent.trim(), sv = el('svg', { width: 14, height: 14, viewBox: '0 0 14 14', style: 'display:inline-block;vertical-align:-2px;margin-right:6px' });
    marker(sv, f, 7, 7, 5); s.querySelector('i')?.replaceWith(sv);
  });
})();
