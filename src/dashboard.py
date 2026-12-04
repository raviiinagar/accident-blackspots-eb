"""Single-page interactive results dashboard (outputs/index.html); every number is read from outputs/. Implements R6.4."""
from __future__ import annotations

import html
import json
import os
from pathlib import Path
from typing import Any

import pandas as pd

from src.deck import fmt, load_numbers
from src.report import TILES, TILES_ATTR

EB_LIST = "EB weighted excess"
RAW_LIST = "Raw count 2016-19"
LAST_LIST = "Raw count 2019"
POST_HOC_EB = "EB weighted excess, 2019 only (post-hoc)"
MAIN_LISTS = [EB_LIST, RAW_LIST, LAST_LIST, "EB expected (N_EB)"]
# Categorical slots from a colour-blind-checked palette (validated: adjacent CVD ΔE ≥ 11.8, normal ΔE ≥ 20.5).
# Post-hoc lists reuse their parent's hue and are drawn hatched / dashed.
LIST_COLOURS = {EB_LIST: "#257de0", RAW_LIST: "#00b894", LAST_LIST: "#f2a600", "EB expected (N_EB)": "#ee7fac",
                POST_HOC_EB: "#257de0", "EB expected, 2019 only (post-hoc)": "#ee7fac"}
TYPE_COLOURS = {"segment": "#6a4ce2", "intersection": "#f47230"}  # validated all-pairs: CVD ΔE 32, normal ΔE 37

CSS = """
:root { --ink:#191919; --ink2:#5b6170; --line:#e6e8ec; --grid:#eceef1; --bg:#f5f6f8; --card:#fff;
        --accent:#257de0; --fit:#257de0; --after:#84b9f3; color-scheme:light; }
* { box-sizing:border-box; }
html { scroll-behavior:smooth; scroll-padding-top:56px; }
body { margin:0; font:15px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; color:var(--ink); background:var(--bg); }
header { background:#1f2433; color:#fff; padding:30px 40px 24px; }
header h1 { margin:0 0 6px; font-size:28px; letter-spacing:-.01em; }
header p { margin:0; color:#c9cedb; }
nav { position:sticky; top:0; z-index:1000; background:rgba(255,255,255,.96); backdrop-filter:blur(6px);
      border-bottom:1px solid var(--line); padding:0 40px; display:flex; gap:4px; overflow-x:auto; }
nav a { padding:12px 10px; color:var(--ink2); text-decoration:none; font-size:14px; white-space:nowrap; border-bottom:2px solid transparent; }
nav a:hover, nav a.on { color:var(--ink); border-bottom-color:var(--accent); }
main { max-width:1320px; margin:0 auto; padding:24px 40px 40px; }
section { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:24px 28px; margin-bottom:22px; }
h2 { margin:0 0 4px; font-size:21px; letter-spacing:-.01em; }
h3 { margin:0 0 4px; font-size:17px; }
.lead { margin:0 0 16px; color:var(--ink2); }
.small { font-size:13px; color:var(--ink2); }
.kpis { display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:14px; margin-bottom:22px; }
.kpi { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:16px 18px; }
.kpi .l { color:var(--ink2); font-size:13px; }
.kpi .v { font-size:28px; font-weight:600; font-variant-numeric:tabular-nums; line-height:1.25; }
.kpi .d { font-size:13px; color:var(--ink2); }
.takeaways { display:grid; grid-template-columns:repeat(3,1fr); gap:14px; margin:0; padding:0; list-style:none; counter-reset:t; }
.takeaways li { border:1px solid var(--line); border-radius:10px; padding:16px 18px 16px 52px; position:relative; background:#fafbfc; }
.takeaways li::before { counter-increment:t; content:counter(t); position:absolute; left:16px; top:15px; width:24px; height:24px;
  border-radius:50%; background:var(--ink); color:#fff; font-size:13px; font-weight:600; display:grid; place-items:center; }
.takeaways b.h { display:block; margin-bottom:4px; }
.chips { display:flex; flex-wrap:wrap; gap:8px; margin:0 0 14px; align-items:center; }
.chips .lbl { font-size:13px; color:var(--ink2); margin-right:4px; }
.chip { border:1px solid var(--line); background:#fff; color:var(--ink); padding:5px 12px; border-radius:16px; font:inherit; font-size:13.5px; cursor:pointer; }
.chip:hover { border-color:#b9bfca; }
.chip[aria-pressed="true"] { background:var(--ink); border-color:var(--ink); color:#fff; }
.note { border-left:3px solid var(--accent); background:#f3f7fd; padding:10px 14px; margin:12px 0 0; border-radius:0 6px 6px 0; font-size:14.5px; }
.legend { display:flex; flex-wrap:wrap; gap:6px 18px; font-size:13px; color:var(--ink2); margin:0 0 6px; }
.legend span { display:inline-flex; align-items:center; gap:6px; }
.sw { width:12px; height:12px; border-radius:3px; display:inline-block; }
.swl { width:18px; height:0; border-top:2px solid; display:inline-block; }
.swl.dash { border-top-style:dashed; }
.dot { width:10px; height:10px; border-radius:50%; display:inline-block; vertical-align:middle; }
svg text { font-family:inherit; }
svg .grid { stroke:var(--grid); stroke-width:1; }
svg .axis { stroke:#c9cdd4; stroke-width:1; }
svg .tick { fill:var(--ink2); font-size:11.5px; }
svg .cat { fill:var(--ink); font-size:13px; }
svg .cat.ph { fill:var(--ink2); font-style:italic; }
svg .val { fill:var(--ink); font-size:12.5px; font-variant-numeric:tabular-nums; }
svg .ref { stroke:var(--ink); stroke-width:1; }
svg .reflabel { fill:var(--ink2); font-size:12px; }
svg .ci { stroke:var(--ink); stroke-width:1.5; }
svg .shade { fill:#f1f3f6; }
svg .shadelabel { fill:var(--ink2); font-size:11.5px; }
svg .hit { fill:transparent; }
svg g.bar:hover .cat { font-weight:600; }
#tip { position:fixed; z-index:2000; pointer-events:none; display:none; background:#fff; color:var(--ink);
       border:1px solid var(--line); box-shadow:0 6px 24px rgba(20,25,40,.14); border-radius:8px; padding:9px 12px; font-size:13px; max-width:340px; }
#tip .t { font-weight:600; margin-bottom:4px; }
#tip table { border-collapse:collapse; width:auto; font-size:13px; } #tip td { padding:1px 0; border:0; background:none; }
#tip td.n { padding-left:14px; text-align:right; }
.explorer { display:grid; grid-template-columns:minmax(0,3fr) minmax(320px,2fr); gap:20px; align-items:stretch; }
#mapbox { height:540px; border:1px solid var(--line); border-radius:8px; z-index:0; }
.detail { border:1px solid var(--line); border-radius:8px; padding:18px 20px; display:flex; flex-direction:column; gap:10px; }
.detail h3 { font-size:19px; }
.detail .meta { color:var(--ink2); font-size:13.5px; }
.stats { display:grid; grid-template-columns:repeat(3,1fr); gap:8px; }
.stat { background:#f7f8fa; border-radius:8px; padding:8px 10px; }
.stat .l { font-size:12px; color:var(--ink2); } .stat .v { font-size:18px; font-weight:600; font-variant-numeric:tabular-nums; }
.btn { display:inline-block; padding:7px 14px; border-radius:6px; background:var(--ink); color:#fff; text-decoration:none; font-size:13.5px; align-self:flex-start; }
.tools { display:flex; flex-wrap:wrap; gap:10px; align-items:center; justify-content:space-between; margin:18px 0 10px; }
.tools input { font:inherit; font-size:14px; padding:6px 10px; border:1px solid var(--line); border-radius:6px; min-width:260px; }
table { border-collapse:collapse; width:100%; font-size:13.5px; font-variant-numeric:tabular-nums; }
th, td { padding:7px 8px; border-bottom:1px solid var(--line); text-align:left; vertical-align:middle; }
th { background:#f3f4f7; position:sticky; top:0; font-weight:600; font-size:12.5px; color:#3a3f4b; z-index:1; }
th.sort { cursor:pointer; user-select:none; } th.sort:hover { color:var(--ink); }
th .ar { color:var(--accent); }
td.n, th.n { text-align:right; white-space:nowrap; }
tr.posthoc td { color:var(--ink2); font-style:italic; }
tr.row { cursor:pointer; } tr.row:hover td { background:#f6f9fe; } tr.row.sel td { background:#e8f1fc; }
tr.row:focus { outline:2px solid var(--accent); outline-offset:-2px; }
.scroll { max-height:540px; overflow:auto; border:1px solid var(--line); border-radius:8px; }
.street { font-weight:500; } .sid { color:var(--ink2); font-size:12px; }
.grid2 { display:grid; grid-template-columns:1fr 1fr; gap:28px; align-items:start; }
details { margin-top:14px; } summary { cursor:pointer; color:var(--ink2); font-size:13.5px; }
details table { margin-top:8px; }
details h4 { margin:14px 0 4px; font-size:14px; }
img { max-width:100%; border:1px solid var(--line); border-radius:8px; }
.sheets { display:grid; grid-template-columns:repeat(auto-fit,minmax(260px,1fr)); gap:16px; }
.sheets a { color:var(--ink); text-decoration:none; font-size:14px; }
.sheets a:hover img { border-color:var(--accent); }
ul.limits li { margin-bottom:4px; }
.files { columns:2; } .files a { color:#1b64be; }
footer { color:var(--ink2); font-size:13px; text-align:center; padding:6px 0 30px; }
@media (max-width:1000px) { .explorer, .grid2, .takeaways { grid-template-columns:1fr; } main, header { padding-left:16px; padding-right:16px; } nav { padding:0 10px; } .files { columns:1; } }
@media print { nav, .chips, .tools { display:none; } section { break-inside:avoid; } }
"""

JS = r"""
const D = JSON.parse(document.getElementById('dash-data').textContent);
const NS = 'http://www.w3.org/2000/svg';
const $ = (s, root = document) => root.querySelector(s);
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = (x, d = 0) => (x === null || x === undefined || Number.isNaN(x)) ? '—'
  : Number(x).toLocaleString('en-US', {minimumFractionDigits: d, maximumFractionDigits: d});
const pct = x => (x === null || x === undefined) ? '—' : Math.round(x * 100) + '%';
function svgEl(tag, attrs, parent) {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (parent) parent.appendChild(e);
  return e;
}
function text(parent, x, y, s, cls, anchor) {
  const t = svgEl('text', {x, y, class: cls || '', 'text-anchor': anchor || 'start'}, parent);
  t.textContent = s; return t;
}
// smallest 1/2/2.5/5 step that covers v in at most n intervals
function niceStep(v, n) { const p = Math.pow(10, Math.floor(Math.log10(v / n)));
  for (const m of [1, 2, 2.5, 5, 10]) if (v / (m * p) <= n) return m * p; return 10 * p; }
function niceMax(v, n = 5) { const s = niceStep(v, n); return Math.ceil(v / s - 1e-9) * s; }
function ticksTo(max, n = 5) { const s = niceStep(max, n); const out = []; for (let t = 0; t <= max + 1e-9; t += s) out.push(t); return out; }

// ---------- tooltip ----------
const tip = document.getElementById('tip');
function showTip(h, ev) { tip.innerHTML = h; tip.style.display = 'block'; moveTip(ev); }
function moveTip(ev) {
  const pad = 14, r = tip.getBoundingClientRect();
  let x = ev.clientX + pad, y = ev.clientY + pad;
  if (x + r.width > innerWidth - 8) x = ev.clientX - r.width - pad;
  if (y + r.height > innerHeight - 8) y = ev.clientY - r.height - pad;
  tip.style.left = x + 'px'; tip.style.top = y + 'px';
}
function hideTip() { tip.style.display = 'none'; }
const trow = (sw, k, v) => `<tr><td>${sw}${esc(k)}</td><td class="n">${v}</td></tr>`;

// ---------- validation bar chart ----------
function hatchDefs(svg) {
  const defs = svgEl('defs', {}, svg);
  D.lists.forEach((l, i) => {
    const p = svgEl('pattern', {id: 'h' + i, width: 7, height: 7, patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(45)'}, defs);
    svgEl('rect', {width: 7, height: 7, fill: l.color, opacity: 0.25}, p);
    svgEl('line', {x1: 0, y1: 0, x2: 0, y2: 7, stroke: l.color, 'stroke-width': 3}, p);
  });
}
function barPath(x0, x1, y, h) {
  const r = Math.max(0, Math.min(4, x1 - x0, h / 2));
  return `M${x0},${y}H${x1 - r}Q${x1},${y} ${x1},${y + r}V${y + h - r}Q${x1},${y + h} ${x1 - r},${y + h}H${x0}Z`;
}
let curScn = null;
function drawValidation(scn) {
  curScn = scn;
  const host = $('#valchart'); host.innerHTML = '';
  const rows = D.validation[scn].rows, oracle = D.validation[scn].oracle;
  const W = Math.max(host.clientWidth, 560), labelW = Math.min(310, W * 0.36), right = 64, top = 34, bh = 22, gap = 16;
  const H = top + rows.length * (bh + gap) + 30;
  const svg = svgEl('svg', {viewBox: `0 0 ${W} ${H}`, width: '100%', height: H, role: 'img',
    'aria-label': 'Later-year accidents caught by each top-50 list, with 95% confidence intervals'}, host);
  hatchDefs(svg);
  const maxV = niceMax(Math.max(oracle || 0, ...rows.map(r => r.hi || r.v)) * 1.04, 7);
  const x = v => labelW + (W - labelW - right) * v / maxV;
  ticksTo(maxV, 7).forEach(t => { svgEl('line', {x1: x(t), x2: x(t), y1: top - 8, y2: H - 26, class: 'grid'}, svg);
    text(svg, x(t), H - 8, fmt(t), 'tick', 'middle'); });
  svgEl('line', {x1: x(0), x2: x(0), y1: top - 8, y2: H - 26, class: 'axis'}, svg);
  if (oracle) { svgEl('line', {x1: x(oracle), x2: x(oracle), y1: top - 20, y2: H - 26, class: 'ref'}, svg);
    text(svg, x(oracle) - 6, top - 22, `best possible for any 50 sites: ${fmt(oracle)}`, 'reflabel', 'end'); }
  rows.forEach((r, i) => {
    const y = top + i * (bh + gap), li = D.lists.findIndex(l => l.name === r.list), col = D.lists[li].color;
    const g = svgEl('g', {class: 'bar'}, svg);
    text(g, labelW - 10, y + bh / 2 + 4.5, r.list, 'cat' + (r.posthoc ? ' ph' : ''), 'end');
    svgEl('path', {d: barPath(x(0), x(r.v), y, bh), fill: r.posthoc ? `url(#h${li})` : col}, g);
    if (r.lo !== null) {
      const cy = y + bh / 2;
      svgEl('line', {x1: x(r.lo), x2: x(r.hi), y1: cy, y2: cy, class: 'ci'}, g);
      svgEl('line', {x1: x(r.lo), x2: x(r.lo), y1: cy - 5, y2: cy + 5, class: 'ci'}, g);
      svgEl('line', {x1: x(r.hi), x2: x(r.hi), y1: cy - 5, y2: cy + 5, class: 'ci'}, g);
    }
    text(g, Math.max(x(r.v), r.hi !== null ? x(r.hi) : 0) + 7, y + bh / 2 + 4.5, fmt(r.v), 'val');
    const hit = svgEl('rect', {x: 0, y: y - gap / 2, width: W, height: bh + gap, class: 'hit'}, g);
    hit.addEventListener('mousemove', ev => showTip(`<div class="t">${esc(r.list)}</div><table>`
      + trow('', `Accidents ${D.vLabel}`, fmt(r.v)) + trow('', '95% CI', r.lo === null ? '—' : `${fmt(r.lo)}–${fmt(r.hi)}`)
      + trow('', 'Severity-weighted', fmt(r.w)) + trow('', 'Excess vs expected', fmt(r.excess))
      + trow('', 'Share of best possible', r.pct === null ? '—' : Math.round(r.pct) + '%') + '</table>'
      + (r.posthoc ? '<div class="small">Post-hoc: added after the first validation run.</div>' : ''), ev));
    hit.addEventListener('mouseleave', hideTip);
  });
  const b = D.validation[scn].boot;
  $('#valnote').innerHTML = b ? `<b>${esc(scn)}:</b> EB weighted excess minus raw ${esc(D.fitShort)} count = `
    + `<b>${b.d > 0 ? '+' : ''}${fmt(b.d)}</b> accidents (95% CI ${fmt(b.lo)} to ${fmt(b.hi)}): `
    + (b.lo <= 0 && b.hi >= 0 ? 'a statistical tie.' : (b.lo > 0 ? 'EB clearly better.' : 'raw count clearly better.')) : '';
  document.querySelectorAll('[data-scn-table]').forEach(t => t.hidden = t.dataset.scnTable !== scn);
}
function initValidation() {
  const box = $('#scn'), names = Object.keys(D.validation);
  names.forEach((s, i) => {
    const b = document.createElement('button'); b.className = 'chip'; b.textContent = s; b.setAttribute('aria-pressed', i === 0);
    b.onclick = () => { box.querySelectorAll('.chip').forEach(c => c.setAttribute('aria-pressed', c === b)); drawValidation(s); };
    box.appendChild(b);
  });
  drawValidation(names[0]);
}

// ---------- line chart with crosshair ----------
function lineChart(host, years, series, opt) {
  host.innerHTML = '';
  const W = Math.max(host.clientWidth, 320), H = opt.height || 300, L = 58, R = 18, T = 26, B = 30;
  const svg = svgEl('svg', {viewBox: `0 0 ${W} ${H}`, width: '100%', height: H, role: 'img', 'aria-label': opt.label}, host);
  const all = series.flatMap(s => s.values).filter(v => v !== null);
  const maxV = opt.max || niceMax(Math.max(...all) * 1.05, 4);
  const step = (W - L - R) / (years.length - 1);
  const x = i => L + step * i, y = v => T + (H - T - B) * (1 - v / maxV);
  if (opt.shadeFrom !== undefined) {
    const i0 = years.indexOf(opt.shadeFrom);
    if (i0 > 0) { const xs = x(i0) - step / 2;
      svgEl('rect', {x: xs, y: T - 18, width: W - xs, height: H - B - T + 18, class: 'shade'}, svg);
      text(svg, xs + 6, T - 6, 'after ranking (test years)', 'shadelabel'); }
  }
  ticksTo(maxV, 4).forEach(t => { svgEl('line', {x1: L, x2: W - R, y1: y(t), y2: y(t), class: 'grid'}, svg);
    text(svg, L - 8, y(t) + 4, opt.pct ? Math.round(t * 100) + '%' : fmt(t), 'tick', 'end'); });
  svgEl('line', {x1: L, x2: W - R, y1: y(0), y2: y(0), class: 'axis'}, svg);
  years.forEach((yr, i) => text(svg, x(i), H - 10, yr, 'tick', 'middle'));
  series.forEach(s => {
    const d = s.values.map((v, i) => `${i ? 'L' : 'M'}${x(i)},${y(v)}`).join('');
    svgEl('path', {d, fill: 'none', stroke: s.color, 'stroke-width': 2, 'stroke-linejoin': 'round', 'stroke-linecap': 'round',
      'stroke-dasharray': s.dash ? '6 4' : 'none'}, svg);
  });
  const dots = series.map(s => s.values.map((v, i) => svgEl('circle', {cx: x(i), cy: y(v), r: 4, fill: s.color, stroke: '#fff', 'stroke-width': 2}, svg)));
  const cross = svgEl('line', {x1: 0, x2: 0, y1: T, y2: H - B, stroke: '#9aa1ad', 'stroke-width': 1, visibility: 'hidden'}, svg);
  const hit = svgEl('rect', {x: L - step / 2, y: 0, width: W - L - R + step, height: H - B, class: 'hit'}, svg);
  hit.addEventListener('mousemove', ev => {
    const pt = svg.createSVGPoint(); pt.x = ev.clientX; pt.y = ev.clientY;
    const p = pt.matrixTransform(svg.getScreenCTM().inverse());
    const i = Math.max(0, Math.min(years.length - 1, Math.round((p.x - L) / step)));
    cross.setAttribute('x1', x(i)); cross.setAttribute('x2', x(i)); cross.setAttribute('visibility', 'visible');
    dots.forEach(ds => ds.forEach((c, j) => c.setAttribute('r', j === i ? 5.5 : 4)));
    const ordered = series.map(s => [s, s.values[i]]).sort((a, b) => b[1] - a[1]);
    const after = opt.shadeFrom !== undefined && years[i] >= opt.shadeFrom;
    showTip(`<div class="t">${years[i]}${after ? ' · after ranking' : ''}</div><table>`
      + ordered.map(([s, v]) => trow(`<span class="dot" style="background:${s.color};margin-right:6px"></span>`, s.name,
        opt.pct ? pct(v) : fmt(v))).join('') + '</table>', ev);
  });
  hit.addEventListener('mouseleave', () => { hideTip(); cross.setAttribute('visibility', 'hidden'); dots.forEach(ds => ds.forEach(c => c.setAttribute('r', 4))); });
}
function legend(host, series, line) {
  host.innerHTML = series.map(s => line
    ? `<span><i class="swl${s.dash ? ' dash' : ''}" style="border-color:${s.color}"></i>${esc(s.name)}</span>`
    : `<span><i class="sw" style="background:${s.color}"></i>${esc(s.name)}</span>`).join('');
}
function drawTrends() {
  legend($('#trendlegend'), D.trend.series, true);
  lineChart($('#trendchart'), D.trend.years, D.trend.series, {shadeFrom: D.vYears[0], label: 'Accidents per year at each list top-50 sites'});
  if (D.drift) { legend($('#driftlegend'), D.drift.series, true);
    lineChart($('#driftchart'), D.drift.years, D.drift.series, {pct: true, max: 1, label: 'Source2 location drift'}); }
}

// ---------- explorer: map + table + detail ----------
let map = null, selected = null, sortKey = 'rank', sortDir = 1, typeFilter = 'all', query = '';
function initMap() {
  const box = $('#mapbox');
  if (typeof L === 'undefined') { box.innerHTML = '<p class="lead" style="padding:16px">The map library could not load (no internet?). '
    + 'The full-screen map is listed under Files.</p>'; return; }
  map = L.map(box, {scrollWheelZoom: false, zoomSnap: 0.5});
  L.tileLayer(D.tiles.url, {attribution: D.tiles.attr, maxZoom: 18}).addTo(map);
  const order = [...D.sites].sort((a, b) => (a.type === 'intersection') - (b.type === 'intersection') || b.rank - a.rank);
  order.forEach(s => {
    s.marker = L.circleMarker([s.lat, s.lon], {radius: 5 + Math.sqrt(Math.max(s.wexcess, 0)) / 2.2, color: '#fff', weight: 2,
      fillColor: D.typeColours[s.type], fillOpacity: 0.92});
    s.marker.bindTooltip(`#${s.rank} ${esc(s.street)}`, {direction: 'top'});
    s.marker.on('click', () => select(s, false));
    s.marker.addTo(map);
  });
  map.fitBounds(L.latLngBounds(D.sites.map(s => [s.lat, s.lon])), {padding: [24, 24]});
}
function sparkline(vals) {
  const w = 6, g = 2, h = 22, max = Math.max(...vals, 1);
  const bars = vals.map((v, i) => { const bh = Math.max(1, Math.round(h * v / max));
    return `<rect x="${i * (w + g)}" y="${h - bh}" width="${w}" height="${bh}" rx="1" fill="${i >= D.fitYears.length ? 'var(--after)' : 'var(--fit)'}"/>`; }).join('');
  return `<svg width="${vals.length * (w + g)}" height="${h}" aria-hidden="true">${bars}</svg>`;
}
function renderTable() {
  const body = $('#sitebody');
  const rows = D.sites.filter(s => (typeFilter === 'all' || s.type === typeFilter)
    && (!query || (s.street + ' ' + s.county + ' ' + s.id).toLowerCase().includes(query)))
    .sort((a, b) => (a[sortKey] > b[sortKey] ? 1 : a[sortKey] < b[sortKey] ? -1 : 0) * sortDir);
  body.innerHTML = rows.map(s => `<tr class="row${selected === s ? ' sel' : ''}" tabindex="0" data-rank="${s.rank}">
    <td class="n">${s.rank}</td><td><div class="street">${esc(s.street)}</div><div class="sid">${esc(s.id)}</div></td>
    <td><span class="dot" style="background:${D.typeColours[s.type]}"></span> ${esc(s.type)}</td><td>${esc(s.county)}</td>
    <td class="n">${fmt(s.obs)}</td><td class="n">${fmt(s.pred, 1)}</td><td class="n">${fmt(s.neb, 1)}</td>
    <td class="n"><b>${fmt(s.wexcess, 1)}</b></td><td class="n">${s.rank_raw}</td><td>${sparkline(s.years)}</td></tr>`).join('');
  $('#rowcount').textContent = `${rows.length} of ${D.sites.length} sites`;
  body.querySelectorAll('tr.row').forEach(tr => {
    const s = D.sites.find(z => z.rank === +tr.dataset.rank);
    tr.onclick = () => select(s, true);
    tr.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); select(s, true); } };
  });
  document.querySelectorAll('th.sort').forEach(th => {
    th.querySelector('.ar').textContent = th.dataset.k === sortKey ? (sortDir > 0 ? ' ▲' : ' ▼') : '';
  });
}
function columnChart(host, years, vals) {
  host.innerHTML = '';
  const W = Math.max(host.clientWidth, 280), H = 170, L = 34, R = 6, T = 22, B = 24;
  const svg = svgEl('svg', {viewBox: `0 0 ${W} ${H}`, width: '100%', height: H, role: 'img', 'aria-label': 'Accidents per year at this site'}, host);
  const maxV = niceMax(Math.max(...vals, 1) * 1.12, 4), band = (W - L - R) / years.length, bw = Math.min(24, band * 0.6);
  const y = v => T + (H - T - B) * (1 - v / maxV);
  const nFit = D.fitYears.length, xs = L + band * nFit;
  svgEl('rect', {x: xs, y: T - 18, width: W - R - xs, height: H - B - T + 18, class: 'shade'}, svg);
  text(svg, xs + 4, T - 6, 'after ranking', 'shadelabel');
  ticksTo(maxV, 4).forEach(t => { svgEl('line', {x1: L, x2: W - R, y1: y(t), y2: y(t), class: 'grid'}, svg);
    text(svg, L - 6, y(t) + 4, fmt(t), 'tick', 'end'); });
  const peak = vals.indexOf(Math.max(...vals));
  vals.forEach((v, i) => {
    const cx = L + band * i + band / 2, x0 = cx - bw / 2, top = y(v), base = y(0), r = Math.min(4, (base - top) / 2, bw / 2);
    if (base - top >= 1) svgEl('path', {d: `M${x0},${base}V${top + r}Q${x0},${top} ${x0 + r},${top}H${x0 + bw - r}Q${x0 + bw},${top} ${x0 + bw},${top + r}V${base}Z`,
      fill: i >= nFit ? 'var(--after)' : 'var(--fit)'}, svg);
    text(svg, cx, H - 8, years[i], 'tick', 'middle');
    if (i === peak) text(svg, cx, top - 5, fmt(v), 'val', 'middle');
    const hit = svgEl('rect', {x: L + band * i, y: T, width: band, height: H - T - B, class: 'hit'}, svg);
    hit.addEventListener('mousemove', ev => showTip(`<div class="t">${years[i]}${i >= nFit ? ' · after ranking' : ''}</div>${fmt(v)} accidents`, ev));
    hit.addEventListener('mouseleave', hideTip);
  });
  svgEl('line', {x1: L, x2: W - R, y1: y(0), y2: y(0), class: 'axis'}, svg);
}
function select(s, fly) {
  if (selected && selected.marker) selected.marker.setStyle({color: '#fff', weight: 2});
  selected = s;
  if (s.marker) { s.marker.setStyle({color: '#191919', weight: 3}); s.marker.bringToFront();
    if (fly && map) map.flyTo([s.lat, s.lon], 13, {duration: 0.8}); }
  const feats = [s.signal && 'traffic signal', s.stop && 'stop sign', s.crossing && 'crossing'].filter(Boolean);
  const d = $('#detail');
  d.innerHTML = `<div class="small">Rank ${s.rank} of ${D.sites.length} · raw-count rank ${s.rank_raw} · ${esc(s.id)}</div>
    <h3>${esc(s.street)}</h3>
    <div class="meta"><span class="dot" style="background:${D.typeColours[s.type]}"></span> ${esc(s.type)} · ${esc(s.road_class)} road · ${esc(s.county)}${feats.length ? ' · ' + feats.join(', ') : ''}</div>
    <div class="stats">
      <div class="stat"><div class="l">Observed ${esc(D.fitLabel)}</div><div class="v">${fmt(s.obs)}</div></div>
      <div class="stat"><div class="l">Expected, similar sites</div><div class="v">${fmt(s.pred, 1)}</div></div>
      <div class="stat"><div class="l">EB estimate</div><div class="v">${fmt(s.neb, 1)}</div></div>
      <div class="stat"><div class="l">Weighted excess</div><div class="v">${fmt(s.wexcess, 1)}</div></div>
      <div class="stat"><div class="l">EB weight w</div><div class="v">${fmt(s.w, 3)}</div></div>
      <div class="stat"><div class="l">Severe (Severity ${D.severeLevel})</div><div class="v">${fmt(s.obs_severe)}</div></div>
    </div>
    <div class="small">The EB estimate is ${Math.round((1 - s.w) * 100)}% this site's own record and ${Math.round(s.w * 100)}% the model for similar sites.</div>
    <div id="sitecol"></div>
    <div class="small">Accidents per year at this site; the shaded years were not used for ranking.</div>`;
  columnChart($('#sitecol'), D.allYears, s.years);
  if (s.sheet) { const a = document.createElement('a'); a.className = 'btn'; a.href = s.sheet; a.textContent = 'Open the one-page site sheet (PDF)'; d.appendChild(a); }
  document.querySelectorAll('#sitebody tr.row').forEach(tr => tr.classList.toggle('sel', +tr.dataset.rank === s.rank));
}
function initExplorer() {
  legend($('#typelegend'), Object.entries(D.typeColours).map(([k, c]) => ({name: `${k} (${D.sites.filter(s => s.type === k).length})`, color: c})));
  $('#typelegend').querySelectorAll('.sw').forEach(e => e.style.borderRadius = '50%');
  $('#typelegend').insertAdjacentHTML('beforeend', '<span>circle size = weighted excess · click a circle or a table row</span>');
  const chips = $('#typechips');
  [['all', 'All'], ['segment', 'Segments'], ['intersection', 'Intersections']].forEach(([k, lab], i) => {
    const b = document.createElement('button'); b.className = 'chip'; b.textContent = lab; b.setAttribute('aria-pressed', i === 0);
    b.onclick = () => { chips.querySelectorAll('.chip').forEach(c => c.setAttribute('aria-pressed', c === b)); typeFilter = k;
      D.sites.forEach(s => { if (s.marker && map) { if (k === 'all' || s.type === k) s.marker.addTo(map); else s.marker.remove(); } });
      renderTable(); };
    chips.appendChild(b);
  });
  $('#search').addEventListener('input', e => { query = e.target.value.trim().toLowerCase(); renderTable(); });
  document.querySelectorAll('th.sort').forEach(th => th.addEventListener('click', () => {
    const k = th.dataset.k;
    if (sortKey === k) sortDir = -sortDir; else { sortKey = k; sortDir = ['rank', 'rank_raw', 'street', 'county'].includes(k) ? 1 : -1; }
    renderTable(); }));
  initMap(); renderTable(); select(D.sites[0], false);
}

// ---------- nav highlight ----------
function initNav() {
  const links = [...document.querySelectorAll('nav a')];
  const obs = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting)
    links.forEach(a => a.classList.toggle('on', a.getAttribute('href') === '#' + e.target.id)); }), {rootMargin: '-45% 0px -50% 0px'});
  document.querySelectorAll('main section[id]').forEach(s => obs.observe(s));
}

initValidation(); initExplorer(); drawTrends(); initNav();
let rt; addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(() => {
  drawTrends(); drawValidation(curScn); if (selected) columnChart($('#sitecol'), D.allYears, selected.years); }, 150); });
"""


def _rel(target: Path, base: Path) -> str:
    """Relative URL from the dashboard folder to an output file. Implements R6.4 AC2."""
    return Path(os.path.relpath(target, base)).as_posix()


def _span(years: list[int]) -> str:
    """Label such as '2016–2019' for a list of years. Implements R6.4."""
    return f"{min(years)}–{max(years)}" if len(years) > 1 else str(years[0])


def _num(x: Any) -> float | None:
    """JSON-safe number (NaN → None). Implements R6.4."""
    return None if x is None or pd.isna(x) else float(x)


def _ci_sentence(row: pd.Series, a: str, b: str) -> str:
    """Plain-language reading of a bootstrap difference between two lists. Implements R6.4, R4.7."""
    lo, hi, d = row["diff_ci_low"], row["diff_ci_high"], row["diff_point"]
    diff = f"difference {d:+,.0f} accidents, 95% CI {lo:+,.0f} to {hi:+,.0f}"
    if lo <= 0 <= hi:
        return f"<b>{a}</b> and <b>{b}</b> are statistically tied ({diff})."
    better = a if lo > 0 else b
    return f"<b>{better}</b> caught clearly more accidents ({diff})."


def _validation_table(df: pd.DataFrame) -> str:
    """HTML table of every list's later-year result with CIs (the chart's table view). Implements R6.4 AC1, R6.2."""
    rows = []
    for name, r in df.iterrows():
        cls = "posthoc" if "post-hoc" in name else ""
        ci = "—" if pd.isna(r["v_total_ci_low"]) else f"{fmt(r['v_total_ci_low'])}–{fmt(r['v_total_ci_high'])}"
        wtd = "—" if pd.isna(r["v_weighted"]) else fmt(r["v_weighted"])
        rows.append(f"<tr class='{cls}'><td>{html.escape(str(name))}</td><td class='n'>{fmt(r['v_total'])}</td>"
                    f"<td class='n'>{ci}</td><td class='n'>{wtd}</td><td class='n'>{r['pct_of_oracle']:.0f}%</td></tr>")
    return ("<table><thead><tr><th>Top-50 list</th><th class='n'>Later-year accidents</th><th class='n'>95% CI</th>"
            "<th class='n'>Severity-weighted</th><th class='n'>% of best possible</th></tr></thead><tbody>"
            + "".join(rows) + "</tbody></table>")


def _simple_table(df: pd.DataFrame, pct: bool = False) -> str:
    """Plain HTML table for a chart's table view. Implements R6.4."""
    head = "".join(f"<th{' class=n' if i else ''}>{html.escape(str(c))}</th>" for i, c in enumerate(df.columns))
    body = "".join("<tr>" + "".join(
        f"<td class='n'>{(f'{v:.0%}' if pct else fmt(v))}</td>" if i and isinstance(v, (int, float))
        else f"<td>{html.escape(str(v))}</td>" for i, v in enumerate(r)) + "</tr>" for r in df.itertuples(index=False))
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _yearly_counts(cfg: dict[str, Any], site_ids: list[str], years: list[int]) -> dict[str, list[int]]:
    """Accidents per site and year (ranking years from the panel, later years from the frozen assignment). Implements R6.4."""
    proc = Path(cfg["paths"]["processed_dir"])
    parts = [pd.read_parquet(proc / name, columns=["site_id", "year", "n_all"])
             for name in ["panel_fit.parquet", "v_counts.parquet"] if (proc / name).exists()]
    counts = pd.concat(parts) if parts else pd.DataFrame(columns=["site_id", "year", "n_all"])
    counts = counts[counts["site_id"].isin(site_ids)].groupby(["site_id", "year"])["n_all"].sum()
    return {s: [int(counts.get((s, y), 0)) for y in years] for s in site_ids}


def build_data(cfg: dict[str, Any], v_years: list[int], n: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    """Collect everything the page's charts need from outputs/ into one JSON-ready dict. Implements R6.4 AC1."""
    fit_years = list(range(cfg["years"]["fit"][0], cfg["years"]["fit"][1] + 1))
    all_years = fit_years + list(v_years)
    top = n["rank"].head(cfg["validation"]["top_n"])
    boot = n["boot"].set_index(["scenario", "comparison"])
    validation = {}
    for scn, grp in n["val"].groupby("scenario", sort=False):
        g = grp.set_index("list")
        oracle = g.loc[[i for i in g.index if i.startswith("Oracle")], "v_total"]
        rows = [{"list": k, "v": _num(r["v_total"]), "lo": _num(r["v_total_ci_low"]), "hi": _num(r["v_total_ci_high"]),
                 "w": _num(r["v_weighted"]), "excess": _num(r["v_excess"]), "pct": _num(r["pct_of_oracle"]),
                 "posthoc": "post-hoc" in k} for k, r in g.iterrows() if k in LIST_COLOURS]
        key = (scn, f"{EB_LIST} minus {RAW_LIST}")
        b = boot.loc[key] if key in boot.index else None
        validation[scn] = {"rows": rows, "oracle": _num(oracle.iloc[0]) if len(oracle) else None,
                           "boot": None if b is None else {"d": _num(b["diff_point"]), "lo": _num(b["diff_ci_low"]),
                                                          "hi": _num(b["diff_ci_high"])}}
    trend_df = pd.read_csv(Path(cfg["paths"]["tables_dir"]) / "top50_yearly_trend.csv").set_index("list")
    t_lists = [k for k in [EB_LIST, RAW_LIST, LAST_LIST, POST_HOC_EB] if k in trend_df.index]
    ycols = [str(y) for y in all_years if str(y) in trend_df.columns]
    trend = {"years": [int(y) for y in ycols],
             "series": [{"name": k, "color": LIST_COLOURS[k], "dash": "post-hoc" in k,
                         "values": [float(trend_df.loc[k, c]) for c in ycols]} for k in t_lists]}
    d2 = n["drift"][n["drift"]["Source"] == "Source2"].sort_values("year")
    early = f"{fit_years[0]}–{str(fit_years[1])[-2:]}"
    drift = None if d2.empty else {"years": d2["year"].astype(int).tolist(), "series": [
        {"name": "On its 50 most-used points", "color": "#257de0", "dash": False,
         "values": d2["share_on_top50_points"].astype(float).tolist()},
        {"name": f"On points it used in {early}", "color": "#f2a600", "dash": False,
         "values": d2["share_at_early_points"].astype(float).tolist()}]}
    sheets = {p.stem.split("_", 2)[-1]: _rel(p, out_dir) for p in Path(cfg["paths"]["site_sheets_dir"]).glob("site_*.pdf")}
    yearly = _yearly_counts(cfg, top["site_id"].astype(str).tolist(), all_years)
    sites = [{"rank": int(r["rank"]), "id": str(r["site_id"]), "type": str(r["site_type"]), "road_class": str(r["road_class"]),
              "street": str(r["street"]), "county": str(r["county"]), "lat": float(r["lat"]), "lon": float(r["lon"]),
              "signal": bool(r["signal"]), "stop": bool(r["stop"]), "crossing": bool(r["crossing"]),
              "obs": int(r["N_obs"]), "obs_severe": int(r["N_obs_severe"]), "pred": float(r["predicted"]),
              "w": float(r["w"]), "neb": float(r["N_EB"]), "wexcess": float(r["weighted_excess"]),
              "rank_raw": int(r["rank_raw"]), "years": yearly[str(r["site_id"])], "sheet": sheets.get(str(r["site_id"]))}
             for _, r in top.iterrows()]
    return {"fitYears": fit_years, "vYears": list(v_years), "allYears": all_years, "fitLabel": _span(fit_years),
            "fitShort": f"{fit_years[0]}–{str(fit_years[-1])[-2:]}", "vLabel": _span(list(v_years)),
            "severeLevel": cfg["severity"]["severe_level"], "typeColours": TYPE_COLOURS,
            "lists": [{"name": k, "color": c} for k, c in LIST_COLOURS.items()],
            "validation": validation, "trend": trend, "drift": drift, "sites": sites,
            "tiles": {"url": TILES, "attr": TILES_ATTR}}


def build(cfg: dict[str, Any], v_years: list[int]) -> Path:
    """Write outputs/index.html from the output tables, figures, maps and site sheets. Implements R6.4."""
    n = load_numbers(cfg)
    out_dir = Path(cfg["paths"]["maps_dir"]).parent
    path = out_dir / "index.html"
    fig, maps, sheets_dir = Path(cfg["paths"]["figures_dir"]), Path(cfg["paths"]["maps_dir"]), Path(cfg["paths"]["site_sheets_dir"])
    tables = Path(cfg["paths"]["tables_dir"])
    data = build_data(cfg, v_years, n, out_dir)
    fit_years, fit_label, v_label = data["fitYears"], data["fitLabel"], data["vLabel"]
    top_n = cfg["validation"]["top_n"]

    main, val = n["main"], n["val"]
    boot = n["boot"].set_index(["scenario", "comparison"])
    ss = n["sites"].set_index(["metric", "group"])["value"]
    fits = n["fits"].set_index(["site_type", "outcome"])
    top = n["rank"].head(top_n)
    oracle = main.loc[[i for i in main.index if i.startswith("Oracle")][0], "v_total"]
    eb = main.loc[EB_LIST]
    best_pre = main.loc[[k for k in MAIN_LISTS if k in main.index], "v_total"].idxmax()
    seg, inter = fits.loc[("segment", "all")], fits.loc[("intersection", "all")]

    tie = _ci_sentence(boot.loc[("All sources", f"{EB_LIST} minus {RAW_LIST}")], EB_LIST, RAW_LIST)
    verdict = [tie, f"Among the pre-specified lists, <b>{html.escape(best_pre)}</b> caught the most later-year accidents "
                    f"({fmt(main.loc[best_pre, 'v_total'])} of a best possible {fmt(oracle)})."]
    ph_key = ("All sources", f"{POST_HOC_EB} minus {LAST_LIST}")
    if ph_key in boot.index:
        verdict.append("Post-hoc, same window (last ranking year only): "
                       + _ci_sentence(boot.loc[ph_key], "EB on the last year", "the raw last-year count"))

    d2 = n["drift"][n["drift"]["Source"] == "Source2"].set_index("year")
    has_drift = bool(len(d2)) and fit_years[0] in d2.index and fit_years[-1] in d2.index
    drift_txt, drift_short = "", "Coverage changed between the ranking and test years."
    if has_drift:
        a, b = d2.loc[fit_years[0], "share_on_top50_points"], d2.loc[fit_years[-1], "share_on_top50_points"]
        early = d2.loc[fit_years[-1], "share_at_early_points"]
        drift_txt = (f"The main {fit_label} data provider (Source2) changed how it places accidents. In {fit_years[0]} it put "
                     f"<b>{a:.0%}</b> of its records on its 50 most-used points; in {fit_years[-1]}, <b>{b:.0%}</b>. Only "
                     f"<b>{early:.0%}</b> of its {fit_years[-1]} records fall on points it used in the first two years.")
        drift_short = (f"The main data provider changed how it places accidents ({a:.0%} of its records on 50 points in "
                       f"{fit_years[0]}, {b:.0%} in {fit_years[-1]}). Early hotspots faded for recording reasons, "
                       "which favours the last-year list.")

    take = [("Sites really differ in risk",
             f"Accident counts vary {seg['pearson_chi2_df']:.1f}× (segments) and {inter['pearson_chi2_df']:.1f}× "
             "(intersections) more than chance allows, so a negative binomial model and Empirical Bayes are needed."),
            ("EB and the multi-year raw count tie", tie),
            ("The data changed underneath", drift_short)]
    take_html = "".join(f"<li><b class='h'>{t}</b>{d}</li>" for t, d in take)

    n_inter_sites = sum(v for (m, g), v in ss.items() if m == "sites" and str(g).startswith("intersection"))
    kpis = [(f"Accident records ({cfg['state_name']}, cleaned)", fmt(n["drop"]["rows_kept"]), f"ranking uses {fit_label} only"),
            ("Road sites", fmt(ss[("sites_total", "all")]), f"{fmt(n_inter_sites)} intersections, the rest road stretches"),
            (f"{v_label} accidents at the EB top {top_n}", fmt(eb["v_total"]), f"{eb['pct_of_oracle']:.0f}% of the best possible"),
            (f"Best possible for any {top_n} sites", fmt(oracle), f"the {top_n} sites with most {v_label} accidents")]
    kpi_html = "".join(f"<div class='kpi'><div class='l'>{l}</div><div class='v'>{v}</div><div class='d'>{d}</div></div>"
                       for l, v, d in kpis)

    scn_tables = "".join(f"<div data-scn-table='{html.escape(s)}'><h4>{html.escape(s)}</h4>"
                         f"{_validation_table(g.set_index('list'))}</div>" for s, g in val.groupby("scenario", sort=False))
    trend_tbl = pd.read_csv(tables / "top50_yearly_trend.csv")
    drift_tbl = n["drift"][n["drift"]["Source"] == "Source2"][["year", "share_on_top50_points", "share_at_early_points"]]
    drift_tbl = drift_tbl.rename(columns={"year": "Year", "share_on_top50_points": "On its 50 most-used points",
                                          "share_at_early_points": "On points used in the first two years"})
    drift_tbl["Year"] = drift_tbl["Year"].astype(str)

    sheets = sorted(sheets_dir.glob("site_*.png"))[: cfg["report"]["site_sheets_top_k"]]
    sheet_html = "".join(
        f"<a href='{_rel(p.with_suffix('.pdf'), out_dir)}'><img src='{_rel(p, out_dir)}' alt='Site sheet {p.stem}' loading='lazy'>"
        f"<div>{html.escape(p.stem.replace('_', ' '))} · PDF</div></a>" for p in sheets)

    sens_txt = ", ".join(f"W = {int(r.severe_weight)}: {int(r.overlap_with_base)}/{int(r.top_n)}" for r in n["sens"].itertuples())
    n_free = int((top["road_class"] == "freeway").sum())
    n_int = int((top["site_type"] == "intersection").sum())

    files = [("Slide deck (PPTX)", Path(cfg["paths"]["deck_path"])), ("Validation verdict", tables / "validation_summary.md"),
             ("Full ranking of all sites (CSV)", tables / "eb_ranking.csv"), ("Validation table (CSV)", tables / "validation.csv"),
             ("Bootstrap differences (CSV)", tables / "validation_bootstrap.csv"),
             ("Consistency tests (CSV)", tables / "validation_tests.csv"), ("Model choice", tables / "model_choice.md"),
             ("Model fit (CSV)", tables / "model_fit.csv"), ("Full-screen top-50 map", maps / "top50.html"),
             ("All sites map", maps / "sites.html"), ("Data quality (CSV)", tables / "data_quality.csv"),
             ("Location drift (CSV)", tables / "location_drift.csv")]
    files_html = "".join(f"<li><a href='{_rel(p, out_dir)}'>{label}</a></li>" for label, p in files if p.exists())
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    verdict_html = "".join(f"<li>{v}</li>" for v in verdict)

    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Which accident blackspots should {cfg["state_name"]} fix first?</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<style>{CSS}</style></head>
<body>
<header><h1>Which accident blackspots should {cfg["state_name"]} fix first?</h1>
<p>Empirical Bayes ranking of road sites · US Accidents (Kaggle), {cfg["state_name"]} · ranked on {fit_label} only · tested on {v_label}</p></header>
<nav><a href="#summary">Summary</a><a href="#result">Validation</a><a href="#explore">Top-{top_n} sites</a>
<a href="#why">Why the last-year list won</a><a href="#sheets">Site sheets</a><a href="#method">Method</a>
<a href="#limits">Limitations</a><a href="#files">Files</a></nav>
<main>
<div class="kpis">{kpi_html}</div>

<section id="summary"><h2>Three things to know</h2><p class="lead">The short version of the case study.</p>
<ol class="takeaways">{take_html}</ol></section>

<section id="result"><h2>Does the EB ranking pick better sites than raw counts?</h2>
<p class="lead">Each list picked {top_n} sites using {fit_label} only. We then counted the {v_label} accidents at those sites:
a longer bar is a better list. Whiskers are 95% bootstrap intervals; hatched bars were added after the first validation run (post-hoc).
Hover a bar for details.</p>
<div class="chips" id="scn"><span class="lbl">Scenario</span></div>
<div id="valchart"></div>
<div class="note" id="valnote"></div>
<div class="note"><ul style="margin:0;padding-left:18px">{verdict_html}</ul></div>
<details><summary>Table view</summary>{scn_tables}</details>
</section>

<section id="explore"><h2>The top {top_n} sites</h2>
<p class="lead">{n_free} of the top {top_n} are freeway stretches and {n_int} are intersections. Select a site on the map or in the table.</p>
<div class="legend" id="typelegend"></div>
<div class="explorer"><div id="mapbox"></div><aside class="detail" id="detail" aria-live="polite"></aside></div>
<div class="tools"><div class="chips" id="typechips" style="margin:0"><span class="lbl">Show</span></div>
<div><input id="search" type="search" placeholder="Search street, county or site ID" aria-label="Search sites"> <span class="small" id="rowcount"></span></div></div>
<div class="scroll"><table><thead><tr>
<th class="n sort" data-k="rank">Rank<span class="ar"></span></th><th class="sort" data-k="street">Site<span class="ar"></span></th><th>Type</th>
<th class="sort" data-k="county">County<span class="ar"></span></th><th class="n sort" data-k="obs">Observed {fit_label}<span class="ar"></span></th>
<th class="n sort" data-k="pred">Expected (similar sites)<span class="ar"></span></th><th class="n sort" data-k="neb">EB estimate<span class="ar"></span></th>
<th class="n sort" data-k="wexcess">Weighted excess<span class="ar"></span></th><th class="n sort" data-k="rank_raw">Raw-count rank<span class="ar"></span></th>
<th>Per year {data['allYears'][0]}–{data['allYears'][-1]}</th></tr></thead><tbody id="sitebody"></tbody></table></div>
<p class="small">Ranked by severity-weighted excess: accidents above what similar sites would have (EB estimate minus model
prediction), with Severity {cfg['severity']['severe_level']} counted {cfg['severity']['severe_weight']}×. Click a column
header to sort. In the per-year bars, light bars are the test years ({v_label}).</p>
</section>

<section id="why"><h2>Why did the raw last-year list do best?</h2>
<p class="lead">{drift_txt} Early hotspots were partly piles of snapped records that faded later. That is a change in how the
data was generated, not regression to the mean, and it hurts every multi-year list.</p>
<div class="grid2">
<div><h3>Accidents per year at each list's top {top_n}</h3><div class="legend" id="trendlegend"></div><div id="trendchart"></div>
<p class="small">The {fit_label} lists peak in the early years and then fall; the last-year lists rise into the test years. Lines that pick almost the same sites lie on top of each other; hover for the values.</p></div>
<div><h3>Source2: where it places accidents</h3><div class="legend" id="driftlegend"></div><div id="driftchart"></div>
<p class="small">Share of Source2's records each year. After the change, almost none fall on the points it used early on.</p></div>
</div>
<details><summary>Table view</summary><h4>Accidents per year at each list's top {top_n}</h4>{_simple_table(trend_tbl)}
<h4>Source2 location drift</h4>{_simple_table(drift_tbl, pct=True)}</details>
</section>

<section id="sheets"><h2>Top-3 site sheets</h2>
<p class="lead">One page per site: location, yearly counts, severity, time and weather pattern, and countermeasure ideas
labelled as hypotheses for field inspection, not conclusions. Click to open the PDF.</p>
<div class="sheets">{sheet_html}</div></section>

<section id="method"><h2>Method in brief</h2>
<div class="grid2"><div><ul>
<li><b>Sites:</b> junction-flagged accidents clustered within {cfg['sites']['intersection']['eps_m']} m (DBSCAN);
other accidents grouped by road × {cfg['sites']['segment']['cell_m']} m grid cell.</li>
<li><b>Model:</b> negative binomial (NB2), separate for intersections and segments. Poisson variance is too small:
Pearson χ²/df = {seg['pearson_chi2_df']:.1f} (segments), {inter['pearson_chi2_df']:.1f} (intersections);
α = {seg['nb2_alpha']:.2f} and {inter['nb2_alpha']:.2f}.</li>
<li><b>Empirical Bayes:</b> w = 1/(1+α·Σμ); EB estimate = w·Σμ + (1−w)·observed; excess = EB estimate − Σμ.</li>
<li><b>No leakage:</b> sites, model and ranking use {fit_label} only (enforced by tests).</li>
<li><b>Severity weight sensitivity</b> (top-{top_n} overlap with W = {cfg['severity']['severe_weight']}): {sens_txt}.</li>
</ul></div>
<div><img src="{_rel(fig / 'mean_variance.png', out_dir)}" alt="Mean–variance plot: observed variance far above the Poisson line" loading="lazy"></div></div></section>

<section id="limits"><h2>Limitations</h2><ul class="limits">
<li><b>No traffic volume.</b> Busy sites may rank high partly because they are busy.</li>
<li><b>Severity is not injury.</b> It measures traffic delay, and its scale differs by data provider.</li>
<li><b>Data drift.</b> Provider mix and location conventions changed, so the later-year test is biased.</li>
<li><b>Sites exist only where accidents happened</b>, so zero-crash locations are missing from "similar sites".</li>
<li><b>Grid cells stand in for road stretches</b> and can split a hotspot in two.</li>
<li><b>{n['meta']['unassigned_share']:.0%} of {v_label} accidents</b> fell where no {fit_label} site existed and count for no list.</li>
</ul></section>

<section id="files"><h2>Files</h2><ul class="files">{files_html}</ul></section>
</main>
<footer>Generated by <code>python run_all.py</code> from outputs/. Map tiles © Esri.</footer>
<div id="tip" role="tooltip"></div>
<script id="dash-data" type="application/json">{payload}</script>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>{JS}</script>
</body></html>
"""
    path.write_text(page, encoding="utf-8")
    return path
