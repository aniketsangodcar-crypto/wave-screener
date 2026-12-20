/* Wave Screener front-end: renders data.json + series.json. No build step. */
(() => {
'use strict';
let D = null, S = {};
const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const isNum = x => typeof x === 'number' && isFinite(x);
const num = (x, d = 1) => isNum(x) ? x.toLocaleString('en-IN', {minimumFractionDigits: d, maximumFractionDigits: d}) : '–';
const pct = (x, d = 1, signed = true) => isNum(x) ? `<span class="${x >= 0 ? 'pos' : 'neg'}">${signed && x > 0 ? '+' : ''}${num(x, d)}%</span>` : '<span class="dim">–</span>';
const frac = (x, d = 0) => isNum(x) ? `${num(x * 100, d)}%` : '–';
const inr = x => isNum(x) ? `₹${Math.round(x).toLocaleString('en-IN')}` : '–';
const sinr = x => isNum(x) ? (Math.round(x) === 0 ? '₹0' : `<span class="${x > 0 ? 'pos' : 'neg'}">${x > 0 ? '+' : '-'}₹${Math.abs(Math.round(x)).toLocaleString('en-IN')}</span>`) : '–';
const cr = x => isNum(x) ? (x >= 1e12 ? `₹${num(x / 1e12, 2)}L Cr` : `₹${Math.round(x / 1e7).toLocaleString('en-IN')} Cr`) : '–';
const crs = x => isNum(x) ? `${Math.round(x / 1e7).toLocaleString('en-IN')}` : '–';
const tagCls = sig => {const s = (sig || '').split(' ')[0].toLowerCase(); return {buy: 't-buy', watch: 't-watch', avoid: 't-avoid', extended: 't-hold'}[s] || 't-core';};
const shortSig = sig => { const s = (sig || '').split(' - ')[0]; return !s || s.startsWith('PASS') ? 'CORE' : s; };
const allStocks = () => D.stocks || [];
const bySym = sym => allStocks().find(s => s.symbol === sym) || [...D.momentum, ...D.core, ...D.watch].find(s => s.symbol === sym);

/* ---------- charts ---------- */
const LC = () => window.LightweightCharts;
const chartOpts = (h) => ({height: h, layout: {background: {type: 'solid', color: 'transparent'}, textColor: '#8a9099', fontFamily: 'JetBrains Mono', attributionLogo: false},
  localization: {priceFormatter: p => p.toLocaleString('en-IN', {maximumFractionDigits: Math.abs(p) >= 1000 ? 0 : 2})},
  grid: {vertLines: {color: '#eeece7'}, horzLines: {color: '#1b1e23'}}, rightPriceScale: {borderColor: '#e7e4de'},
  timeScale: {borderColor: '#262a30'}, crosshair: {mode: 0}, autoSize: true, handleScroll: false, handleScale: false});
const sma = (c, n) => c.map((_, i) => i < n - 1 ? null : c.slice(i - n + 1, i + 1).reduce((a, b) => a + b, 0) / n);
const charts = [];
function killCharts() { while (charts.length) { try { charts.pop().remove(); } catch (e) {} } }

function spark(sym, w = 120, h = 32) {
  const s = S[sym]; if (!s || !s.c || s.c.length < 5) return '';
  const c = s.c.slice(-60), lo = Math.min(...c), hi = Math.max(...c), r = hi - lo || 1;
  const pts = c.map((v, i) => `${(i / (c.length - 1) * w).toFixed(1)},${(h - 2 - (v - lo) / r * (h - 4)).toFixed(1)}`).join(' ');
  const col = c[c.length - 1] >= c[0] ? '#3ccf91' : '#ff5d5d';
  return `<svg class="spark" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}"><polyline fill="none" stroke="${col}" stroke-width="1.5" points="${pts}"/></svg>`;
}

function lineChart(el, seriesList, h = 220) {
  if (!LC()) { el.innerHTML = '<div class="empty">Chart library failed to load.</div>'; return; }
  const ch = LC().createChart(el, chartOpts(h)); charts.push(ch);
  seriesList.forEach(sl => { const s = ch.addLineSeries({color: sl.color, lineWidth: sl.w || 2, priceLineVisible: false, lastValueVisible: !!sl.last});
    s.setData(sl.data); });
  ch.timeScale().fitContent();
  return ch;
}

/* ---------- data freshness banner (shown on every tab when prices are not from the latest session) ---------- */
function staleBanner(fr) {
  if (!fr || fr.status === 'fresh') return;
  const b = document.createElement('div');
  b.id = 'stale-banner';
  b.setAttribute('role', 'alert');
  b.style.cssText = 'background:#fff4e5;border:1px solid #f0b35a;color:#6b3d00;padding:10px 14px;margin:8px 0;border-radius:8px;font-size:14px';
  b.textContent = `⚠ ${fr.message} Expected session: ${fr.expected_session}. Checked ${fr.checked_at}.`;
  const host = document.querySelector('#updated');
  (host && host.parentNode ? host.parentNode : document.body).insertAdjacentElement('afterend', b);
}

/* ---------- boot / routing ---------- */
async function boot() {
  const getJson = u => fetch(u + '?' + Date.now()).then(r => r.text()).then(t => JSON.parse(t.replace(/\bNaN\b|-?Infinity\b/g, 'null')));
  try { D = await getJson('data.json'); }
  catch (e) { $('#p-overview').innerHTML = '<div class="empty">No data yet. Run the workflow once.</div>'; $('#p-overview').classList.add('on'); return; }
  try { S = await getJson('series.json'); } catch (e) { S = {}; }
  $('#updated').textContent = `₹5L momentum rotation + ₹5L long-term book · paper · updated ${D.run_at}`;
  if (window.WSV) WSV.strip(); else staleBanner(D.freshness);
  $('#mood').textContent = D.market_mood || '';
  $('#foot').innerHTML = `Free data: NSE constituents, Yahoo Finance, Google News · Two ₹5L paper books: monthly momentum rotation and long-term quality-at-a-fair-price · fills at next open with all charges · Rules-based, not investment advice.`;
  document.querySelectorAll('#tabs a').forEach(a => a.onclick = () => go(a.dataset.t));
  document.addEventListener('keydown', e => { if (e.key === 'Escape') closeDetail(); });
  $('#drawer').addEventListener('click', e => { if (e.target.dataset.close !== undefined) closeDetail(); });
  window.addEventListener('hashchange', route);
  route();
}
const rendered = {};
function go(t) { location.hash = t; }
function route() {
  const h = (location.hash || '#overview').slice(1);
  const [tab, arg] = h.split('/');
  const t = ['overview', 'rot', 'lt', 'stocks', 'cmp', 'cal', 'lab', 'risk', 'method', 'private'].includes(tab) ? tab : (tab === 'stock' ? (rendered.last || 'overview') : 'overview');
  if (tab !== 'stock') rendered.last = t;
  document.querySelectorAll('#tabs a').forEach(a => a.classList.toggle('on', a.dataset.t === t));
  document.querySelectorAll('.pane').forEach(p => p.classList.toggle('on', p.id === 'p-' + t));
  if (!rendered[t]) { ({overview, signals, paper, stocks, private: priv, method: () => window.WSV && WSV.method(), ...(window.WSX || {})})[t](); rendered[t] = true; }
  if (tab === 'stock' && arg) openDetail(decodeURIComponent(arg)); else closeDetail(true);
}
function showStock(sym) { location.hash = 'stock/' + encodeURIComponent(sym); }
window.WS = {showStock, bySym: s => bySym(s), loadHist: s => loadHist(s), merged: (s, h) => mergedSeries(s, h), D: () => D, S: () => S, h: {esc, num, pct, inr, sinr, isNum, frac, cr}, lineChart, makeSortable, spark};

/* ---------- overview ---------- */
function overview() {
  const m = D.market || {}, n = m.nifty || {}, b = m.breadth || {}, st = D.stats, ps = D.v2?.book?.summary || {};
  const heatCol = v => { const a = Math.min(Math.abs(v) / 12, 1); return v >= 0 ? `rgba(60,207,145,${0.12 + a * 0.55})` : `rgba(255,93,93,${0.12 + a * 0.55})`; };
  const shortlist = [...D.momentum, ...D.core, ...D.watch.filter(w => (w.signal || '').startsWith('WATCH'))];
  const seen = new Set(), sl = shortlist.filter(r => !seen.has(r.symbol) && seen.add(r.symbol)).slice(0, 12);
  const advPct = b.n ? b.adv / (b.adv + b.dec || 1) * 100 : 0;
  $('#p-overview').innerHTML = `<div id="pins-ov"></div>${window.WSX ? WSX.kitty() : ''}
  <h2>Market <span class="hint">what the Nifty is doing · the rotation goes 50% cash when the Nifty is below its 200-day average</span></h2>
  <div class="split">
    <div class="card">
      <div class="c-top"><div><span class="sym">NIFTY 50</span> <span class="tag ${n.trend === 'Uptrend' ? 't-buy' : n.trend === 'Downtrend' ? 't-avoid' : 't-watch'}">${esc(n.trend || '–')}</span></div>
        <div><span class="d-price" style="font-size:20px">${num(n.close, 2)}</span> ${pct(n.chg, 2)}</div></div>
      <div class="row">1M <b>${pct(n.m1)}</b> 1Y <b>${pct(n.y1)}</b> 50 DMA <b>${num(n.s50, 0)}</b> 200 DMA <b>${num(n.s200, 0)}</b></div>
      <div class="chart" id="nifty-chart"></div>
      <div class="legend"><span><i style="background:#f5a524"></i>Nifty</span><span><i style="background:#5aa9ff"></i>50 DMA</span><span><i style="background:#8a9099"></i>200 DMA</span></div>
    </div>
    <div class="grid" style="grid-template-rows:repeat(3,auto)">
      <div class="card kpi"><div class="l">Market breadth · ${b.n || 0} stocks</div>
        <div class="row" style="margin-top:4px">Above 50 DMA <b>${b.above50 ?? '–'}%</b></div><div class="bar"><span style="width:${b.above50 || 0}%;background:var(--blu)"></span></div>
        <div class="row">Above 200 DMA <b>${b.above200 ?? '–'}%</b></div><div class="bar"><span style="width:${b.above200 || 0}%;background:var(--amb)"></span></div></div>
      <div class="card kpi"><div class="l">Advance / decline</div><div class="v"><span class="pos">${b.adv ?? 0}</span> <span class="dim">/</span> <span class="neg">${b.dec ?? 0}</span></div>
        <div class="split-bar"><span style="width:${advPct}%;background:var(--grn)"></span><span style="flex:1;background:var(--red)"></span></div></div>
      <div class="card kpi"><div class="l">Near 52-week high / at 52-week low</div><div class="v"><span class="pos">${b.highs ?? 0}</span> <span class="dim">/</span> <span class="neg">${b.lows ?? 0}</span></div></div>
    </div>
  </div>
  <div class="split" style="margin-top:0">
    <div>${window.WSX ? WSX.rankTable(12) : ''}</div>
    <div><h2>FII / DII flows <span class="hint">headlines</span></h2>
      <div class="card"><ul class="news">${(m.flows || []).map(x => `<li><span class="d">${esc(x.date)}</span><a href="${esc(x.link || '#')}" target="_blank" rel="noopener">${esc(x.title)}</a></li>`).join('') || '<li>No fresh flow headlines.</li>'}</ul></div></div>
  </div>
  <h2>Sector heatmap <span class="hint">colour = 1-month return · ${(m.sectors || []).length} sectors</span></h2>
  <div class="heat">${(m.sectors || []).map(s => `<div class="tile" style="background:${heatCol(s.m1)}"><b title="${esc(s.name)}">${esc(s.name)}</b>
    <div class="big">${s.m1 > 0 ? '+' : ''}${num(s.m1)}%</div><div class="sm">1D ${s.d1 > 0 ? '+' : ''}${num(s.d1, 2)}% · 3M ${s.m3 > 0 ? '+' : ''}${num(s.m3)}% · ${s.up200}% &gt;200D · ${s.n}</div></div>`).join('')}</div>`;
  if (window.WSX) WSX.kittyChart();
  if (window.WSV) WSV.portfolio('pins-ov');
  const ns = S.NIFTY;
  if (ns && LC()) {
    const t = ns.t, c = ns.c, s50 = sma(c, 50), s200 = sma(c, 200);
    const mk = arr => arr.map((v, i) => v == null ? null : {time: t[i], value: +v.toFixed(2)}).filter(Boolean);
    lineChart($('#nifty-chart'), [{data: mk(c), color: '#f5a524', last: true}, {data: mk(s50), color: '#5aa9ff', w: 1}, {data: mk(s200), color: '#8a9099', w: 1}]);
  } else $('#nifty-chart').innerHTML = '<div class="empty">No index history.</div>';
}

/* ---------- signals ---------- */
function card(r) {
  const t = r.t, p = r.plan, f = r.f;
  const plan = p ? `<div class="row">Entry <b>${num(p.entry, 2)}</b> Stop <b>${num(p.stop, 2)}</b> <span class="neg">-${num(p.stop_pct)}%</span> 2R <b>${num(p.target_2r, 2)}</b></div>` : '';
  const ai = r.ai ? `<div class="ai">${r.ai.red_flag ? '<span class="neg">⚠ ' + esc(r.ai.flag_reason) + '</span><br>' : ''}${esc(r.ai.one_line || '')}${r.ai.catalyst ? `<div class="dim">Catalyst: ${esc(r.ai.catalyst)}</div>` : ''}</div>` : '';
  return `<div class="card click" onclick="WS.showStock('${esc(r.symbol)}')">
    <div class="c-top"><span class="sym" style="font-size:15px">${esc(r.symbol)}</span><span class="tag ${tagCls(r.signal)}">${esc(shortSig(r.signal) || 'CORE')}</span></div>
    <div class="c-name">${esc(r.name)} · ${esc(r.industry)}</div>
    <div style="display:flex;justify-content:space-between;align-items:center;margin-top:6px"><div><span style="font-size:17px;font-weight:700">${num(t.close, 2)}</span> ${pct(t.chg_1d, 2)}</div>${spark(r.symbol)}</div>
    <div class="row">RS <b>${t.rs ?? '–'}</b> 1M <b>${pct(t.ret_1m)}</b> 3M <b>${pct(t.ret_3m)}</b> 52wH <b>${num(t.from_high)}%</b> Vol <b>${num(t.vol_x, 1)}x</b></div>
    <div class="row">PE <b>${num(f.pe, 0)}</b> <span class="dim">sector ${num(f.sector_pe, 0)}</span> ROE <b>${frac(f.roe)}</b> D/E <b>${isNum(f.de) ? num(f.de / 100, 2) : '–'}</b></div>
    ${plan}${ai}</div>`;
}
function signals() {
  const sec = (title, hint, arr, empty) => `<h2>${title} <span class="hint">${hint}</span></h2>${arr.length ? `<div class="cards">${arr.map(card).join('')}</div>` : `<div class="empty">${empty}</div>`}`;
  $('#p-signals').innerHTML =
    sec('Ride the wave · breakouts today', 'quality gate + uptrend + breakout on volume', D.momentum, 'No clean breakouts this run. Patience is a position.') +
    sec('Buffett core · quality in a healthy trend', 'ROE ≥ 20%, low debt, above 200 DMA', D.core, 'No core candidates.') +
    sec('On deck · waiting for a trigger', 'in an uptrend, not yet broken out (or too extended)', D.watch, 'Nothing on deck.');
}

/* ---------- track record ---------- */
function paper() {
  const P = D.paper || {}, s = P.summary || {}, A = P.analytics || {};
  if (!s.open && !s.closed) { $('#p-paper').innerHTML = '<div class="empty">No paper trades yet. Every new signal gets a notional ₹10,000 ticket on the after-close run.</div>'; return; }
  const k = (v, l, sub = '') => `<div class="card kpi"><div class="v">${v}</div><div class="l">${l}</div>${sub ? `<div class="s">${sub}</div>` : ''}</div>`;
  const posTable = (rows, closed) => `<div class="tbl"><table class="sortable"><thead><tr><th>Stock</th><th>Type</th><th>Entry date</th><th>Qty</th><th>Entry</th><th>Invested</th><th>${closed ? 'Exit' : 'Now'}</th><th>Days</th><th>P&amp;L</th><th>P&amp;L %</th><th>Nifty %</th><th>Edge</th>${closed ? '<th>Exit date</th><th class="l">Why</th>' : '<th>Target</th><th>Stop</th><th>To target</th>'}</tr></thead><tbody>
    ${rows.map(p => { const px = closed ? p.exit_price : p.last_price; const toT = isNum(p.target) && isNum(px) ? (p.target / px - 1) * 100 : null;
      return `<tr class="click" onclick="WS.showStock('${esc(p.symbol)}')"><td class="sym">${esc(p.symbol)}</td><td>${esc(p.strategy)}</td><td>${esc(p.entry_date)}</td><td>${num(p.qty, 0)}</td>
      <td>${num(p.entry_price, 2)}</td><td>${inr(p.invested)}</td><td>${num(px, 2)}</td><td>${p.days ?? 0}</td><td data-v="${p.pnl || 0}">${sinr(p.pnl)}</td>
      <td data-v="${p.pnl_pct || 0}">${pct(p.pnl_pct, 2)}</td><td>${pct(p.nifty_pct, 2)}</td><td data-v="${p.alpha || 0}">${pct(p.alpha, 2)}</td>
      ${closed ? `<td>${esc(p.exit_date)}</td><td class="l">${esc(p.reason)}</td>` : `<td>${num(p.target, 2)}</td><td>${num(p.stop, 2)}</td><td>${pct(toT, 1, false)}</td>`}</tr>`; }).join('')}
    </tbody></table></div>`;
  const grp = (rows, label) => `<div class="tbl"><table><thead><tr><th>${label}</th><th>Trades</th><th>Closed</th><th>Win rate</th><th>P&amp;L</th><th>Return</th></tr></thead><tbody>
    ${(rows || []).map(g => `<tr><td>${esc(g.name)}</td><td>${g.n}</td><td>${g.closed}</td><td>${g.win_rate == null ? '–' : g.win_rate + '%'}</td><td>${sinr(g.pnl)}</td><td>${pct(g.ret, 2)}</td></tr>`).join('')}</tbody></table></div>`;
  const list = (rows) => `<div class="card"><table><tbody>${(rows || []).map(p => `<tr class="click" onclick="WS.showStock('${esc(p.symbol)}')"><td class="sym">${esc(p.symbol)}</td><td class="dim">${esc(p.strategy)} · ${esc(p.status)}</td><td>${pct(p.pnl_pct, 2)}</td><td>${sinr(p.pnl)}</td></tr>`).join('')}</tbody></table></div>`;
  const open = [...(P.open || [])].sort((a, b) => (b.pnl_pct || 0) - (a.pnl_pct || 0));
  const closed = [...(P.closed || [])].sort((a, b) => (b.exit_date || '').localeCompare(a.exit_date || ''));
  $('#p-paper').innerHTML = `
  <div class="note">Archived legacy book: these tickets were filled at the signal-day close (not executable) without costs, so they are kept for reference only. Live tracking moved to Paper trading.</div>
  <h2>Legacy paper record <span class="hint">₹${(D.config?.ticket || 10000).toLocaleString('en-IN')} per stock · +${D.config?.target_pct || 5}% target · since ${esc(s.since || '')}</span></h2>
  <div class="grid g6">
    ${k(sinr(s.total_pnl), 'Total P&amp;L', `${s.total_ret >= 0 ? '+' : ''}${num(s.total_ret, 2)}% on ${inr(s.total_invested)}`)}
    ${k(sinr(s.unrealized), 'Open P&amp;L', `${s.open} positions · ${inr(s.invested_open)} deployed`)}
    ${k(sinr(s.realized), 'Booked P&amp;L', `${s.closed} closed trades`)}
    ${k(s.win_rate == null ? '–' : s.win_rate + '%', 'Win rate', `avg win ${s.avg_win ?? '–'}% · avg loss ${s.avg_loss ?? '–'}%`)}
    ${k(pct(s.avg_alpha, 2), 'Edge vs Nifty', 'average, same holding days')}
    ${k(A.avg_hold == null ? '–' : A.avg_hold + 'd', 'Avg holding period', 'closed trades')}
  </div>
  <div class="split" style="margin-top:10px">
    <div class="card"><div class="c-top"><span class="mut">Equity curve · paper book vs Nifty (%)</span></div><div class="chart" id="eq-chart"></div>
      <div class="legend"><span><i style="background:#f5a524"></i>Paper book</span><span><i style="background:#8a9099"></i>Nifty 50</span></div></div>
    <div class="card"><div class="mut">Monthly booked returns</div>
      <table style="margin-top:6px"><thead><tr><th>Month</th><th>Trades</th><th>Wins</th><th>P&amp;L</th><th>Return</th></tr></thead><tbody>
      ${(A.monthly || []).map(m => `<tr><td>${esc(m.month)}</td><td>${m.trades}</td><td>${m.wins}</td><td>${sinr(m.pnl)}</td><td>${pct(m.ret, 2)}</td></tr>`).join('') || '<tr><td colspan="5" class="empty">No closed trades yet.</td></tr>'}
      </tbody></table></div>
  </div>
  <div class="grid g2" style="margin-top:0">
    <div><h2>By strategy</h2>${grp(A.by_strategy, 'Strategy')}</div>
    <div><h2>By sector</h2>${grp(A.by_sector, 'Sector')}</div>
  </div>
  <div class="grid g2" style="margin-top:0">
    <div><h2>Best trades</h2>${list(A.best)}</div>
    <div><h2>Worst trades</h2>${list(A.worst)}</div>
  </div>
  <h2>Open positions <span class="hint">${open.length} · exits at target, stop or trend break</span></h2>${open.length ? posTable(open, false) : '<div class="empty">No open positions.</div>'}
  <h2>Closed trades <span class="hint">booked ${sinr(closed.reduce((a, p) => a + (p.pnl || 0), 0))} on ${closed.length} trades</span></h2>${closed.length ? posTable(closed, true) : '<div class="empty">None yet.</div>'}`;
  const curve = A.curve || [];
  if (curve.length >= 2 && LC()) {
    const toT = d => Math.floor(new Date(d + 'T00:00:00Z').getTime() / 1000);
    lineChart($('#eq-chart'), [{data: curve.map(c => ({time: toT(c.date), value: c.book})), color: '#f5a524', last: true},
      {data: curve.map(c => ({time: toT(c.date), value: c.nifty})), color: '#8a9099', w: 1, last: true}]);
  } else $('#eq-chart').innerHTML = '<div class="empty">The curve appears after 2+ trading days of history.</div>';
  makeSortable($('#p-paper'));
}

/* ---------- all stocks explorer ---------- */
const COLS = [
  ['Stock', r => r.symbol, r => `<span class="sym">${esc(r.symbol)}</span>`, 'l'],
  ['Verdict', r => -(window.WSV ? WSV.rank(r.verdict?.verdict) * 100 - (r.verdict?.total || 0) : 0), r => window.WSV ? WSV.cell(r) : '', 'l vcol'],
  ['Score', r => r.m?.score, r => window.WSV ? WSV.scoreBar(r) : num(r.m?.score, 0)],
  ['RSI', r => r.m?.rsi, r => num(r.m?.rsi, 0)],
  ['ADX', r => r.m?.adx, r => num(r.m?.adx, 0)],
  ['Sector', r => r.industry, r => `<span class="mut">${esc((r.industry || '').slice(0, 22))}</span>`, 'l'],
  ['Price', r => r.t.close, r => num(r.t.close, 2)],
  ['1D', r => r.t.chg_1d, r => pct(r.t.chg_1d, 2)],
  ['1W', r => r.t.ret_1w, r => pct(r.t.ret_1w)],
  ['1M', r => r.t.ret_1m, r => pct(r.t.ret_1m)],
  ['3M', r => r.t.ret_3m, r => pct(r.t.ret_3m)],
  ['RS', r => r.t.rs, r => r.t.rs ?? '–'],
  ['52wH %', r => r.t.from_high, r => num(r.t.from_high)],
  ['Mcap ₹Cr', r => r.f.mcap, r => crs(r.f.mcap)],
  ['PE', r => r.f.pe, r => num(r.f.pe, 0)],
  ['Sec PE', r => r.f.sector_pe, r => `<span class="dim">${num(r.f.sector_pe, 0)}</span>`],
  ['ROE', r => r.f.roe, r => frac(r.f.roe)],
  ['D/E', r => r.f.de, r => isNum(r.f.de) ? num(r.f.de / 100, 2) : '–'],
  ['Rev g', r => r.f.rev_g, r => frac(r.f.rev_g)],
  ['Profit g', r => r.f.eps_g, r => frac(r.f.eps_g)],
  ['Div %', r => r.f.div_yield, r => isNum(r.f.div_yield) ? num(r.f.div_yield, 1) : '–'],
  ['Gate', r => r.gate ? 1 : 0, r => r.gate ? '<span class="pos">✓</span>' : '<span class="dim">✗</span>'],
  ['Trend', r => r.t.trend_ok ? 1 : 0, r => r.t.trend_ok ? '<span class="pos">✓</span>' : '<span class="dim">·</span>'],
  ['Data', r => r.dq?.status, r => !r.dq ? '<span class="dim">–</span>' : r.dq.status === 'ok' ? `<span class="dim" title="last candle ${esc(r.dq.last_bar)}">✓</span>` : `<span class="neg" title="${esc(r.dq.note)}">${esc(r.dq.status)}</span>`],
];
const ST = {q: '', chip: 'act', sector: '', sort: 1, dir: -1, f: {}};
/* advanced filters: [key, label, unit, test(row, value)] — value is what the user typed */
const FILT = [
  ['pe_max', 'P/E at most', '', (r, v) => isNum(r.f.pe) && r.f.pe > 0 && r.f.pe <= v],
  ['pe_sec', 'P/E ≤ sector', 'tick', r => isNum(r.f.pe) && isNum(r.f.sector_pe) && r.f.pe > 0 && r.f.pe <= r.f.sector_pe],
  ['roe_min', 'ROE at least', '%', (r, v) => isNum(r.f.roe) && r.f.roe * 100 >= v],
  ['de_max', 'Debt/equity at most', 'x', (r, v) => !isNum(r.f.de) || r.f.de / 100 <= v],
  ['epsg_min', 'Profit growth at least', '%', (r, v) => isNum(r.f.eps_g) && r.f.eps_g * 100 >= v],
  ['revg_min', 'Sales growth at least', '%', (r, v) => isNum(r.f.rev_g) && r.f.rev_g * 100 >= v],
  ['npm_min', 'Net margin at least', '%', (r, v) => isNum(r.f.npm) && r.f.npm * 100 >= v],
  ['mcap_min', 'Company value at least', '₹Cr', (r, v) => isNum(r.f.mcap) && r.f.mcap / 1e7 >= v],
  ['mcap_max', 'Company value at most', '₹Cr', (r, v) => isNum(r.f.mcap) && r.f.mcap / 1e7 <= v],
  ['dy_min', 'Dividend yield at least', '%', (r, v) => isNum(r.f.div_yield) && r.f.div_yield >= v],
  ['prom_min', 'Promoter holding at least', '%', (r, v) => isNum(r.f.promoter) && r.f.promoter * 100 >= v],
  ['rs_min', 'Relative strength at least', '/99', (r, v) => isNum(r.t.rs) && r.t.rs >= v],
  ['hi_within', 'Within % of 52w high', '%', (r, v) => isNum(r.t.from_high) && r.t.from_high >= -v],
  ['up200', 'Above 200-day average', 'tick', r => isNum(r.t.s200) && r.t.close > r.t.s200],
];
const PRESETS = {
  'Buffett-style': {roe_min: 15, de_max: 0.5, epsg_min: 10, npm_min: 10, pe_sec: true},
  'Cheap & growing': {pe_max: 20, epsg_min: 20, revg_min: 15},
  'High dividend': {dy_min: 3, roe_min: 12, de_max: 1},
  'Breakouts': {hi_within: 3, up200: true, rs_min: 80},
  'Momentum leaders': {rs_min: 85, up200: true},
  'Small-cap quality': {mcap_min: 500, mcap_max: 5000, roe_min: 18, de_max: 0.5},
};
const SV = 'ws_views';
const views = () => { try { return JSON.parse(localStorage.getItem(SV) || '{}'); } catch (e) { return {}; } };
function stocks() {
  const sectors = [...new Set(allStocks().map(r => r.industry).filter(Boolean))].sort();
  $('#p-stocks').innerHTML = `<div id="pins-st"></div><div class="controls">
    <input class="search" id="st-q" placeholder="Search symbol or name…">
    ${[['act', 'Actionable'], ['all', 'Show all'], ['gate', 'Pass gate'], ['trend', 'Uptrend'], ['breakout', 'Breakout'], ['near', 'Near 52w high']].map(([k, l]) => `<span class="chip${k === 'act' ? ' on' : ''}" data-chip="${k}">${l}</span>`).join('')}
    <select id="st-sec"><option value="">All sectors</option>${sectors.map(s => `<option>${esc(s)}</option>`).join('')}</select>
    <span class="chip" id="st-adv">⚙ Filters</span><span class="chip" id="st-csv">⤓ CSV</span>
    <span class="dim" id="st-n"></span></div>
    <div class="card" id="st-panel" hidden style="margin-bottom:10px">
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center"><b>Presets:</b>${Object.keys(PRESETS).map(k => `<span class="chip st-pre" data-k="${esc(k)}">${esc(k)}</span>`).join('')}
        <span style="flex:1"></span><select id="st-views"><option value="">My saved views…</option></select>
        <button class="rpt" id="st-save">Save view</button><button class="rpt" id="st-del">Delete view</button><button class="rpt" id="st-clear">Clear filters</button></div>
      <div class="filtgrid">${FILT.map(([k, l, u]) => u === 'tick'
        ? `<label class="fl"><input type="checkbox" data-k="${k}"> ${l}</label>`
        : `<label class="fl">${l} <input type="number" step="any" data-k="${k}" style="width:76px"> <span class="dim">${u}</span></label>`).join('')}</div>
      <div class="dim" style="font-size:11px;margin-top:6px">Company data comes from Yahoo Finance and can be missing for small stocks; a missing value fails the filter (except debt, which passes).</div></div>
    <div class="tbl" id="st-tbl"></div>`;
  $('#st-q').oninput = e => { ST.q = e.target.value.toLowerCase(); drawStocks(); };
  $('#st-sec').onchange = e => { ST.sector = e.target.value; drawStocks(); };
  document.querySelectorAll('#p-stocks .chip[data-chip]').forEach(c => c.onclick = () => {
    document.querySelectorAll('#p-stocks .chip[data-chip]').forEach(x => x.classList.remove('on')); c.classList.add('on'); ST.chip = c.dataset.chip; drawStocks(); });
  $('#st-adv').onclick = () => { $('#st-panel').hidden = !$('#st-panel').hidden; $('#st-adv').classList.toggle('on', !$('#st-panel').hidden); };
  const fillViews = () => { const v = views(); $('#st-views').innerHTML = '<option value="">My saved views…</option>' + Object.keys(v).map(k => `<option>${esc(k)}</option>`).join(''); };
  const setF = f => { ST.f = {...f}; document.querySelectorAll('#st-panel [data-k]').forEach(i => { const v = ST.f[i.dataset.k]; if (i.type === 'checkbox') i.checked = !!v; else i.value = v ?? ''; }); drawStocks(); };
  document.querySelectorAll('#st-panel [data-k]').forEach(i => i.oninput = i.onchange = () => {
    const k = i.dataset.k; if (i.type === 'checkbox') { if (i.checked) ST.f[k] = true; else delete ST.f[k]; }
    else { if (i.value === '') delete ST.f[k]; else ST.f[k] = +i.value; }
    document.querySelectorAll('.st-pre').forEach(x => x.classList.remove('on')); drawStocks(); });
  document.querySelectorAll('.st-pre').forEach(c => c.onclick = () => { document.querySelectorAll('.st-pre').forEach(x => x.classList.remove('on')); c.classList.add('on'); setF(PRESETS[c.dataset.k]); });
  $('#st-clear').onclick = () => { document.querySelectorAll('.st-pre').forEach(x => x.classList.remove('on')); setF({}); };
  $('#st-save').onclick = () => { const n = prompt('Name this view'); if (!n) return; const v = views(); v[n] = {f: ST.f, sector: ST.sector, chip: ST.chip}; try { localStorage.setItem(SV, JSON.stringify(v)); } catch (e) {} fillViews(); $('#st-views').value = n; };
  $('#st-del').onclick = () => { const n = $('#st-views').value; if (!n) return; const v = views(); delete v[n]; try { localStorage.setItem(SV, JSON.stringify(v)); } catch (e) {} fillViews(); };
  $('#st-views').onchange = e => { const v = views()[e.target.value]; if (!v) return; ST.sector = v.sector || ''; $('#st-sec').value = ST.sector; setF(v.f || {}); };
  $('#st-csv').onclick = () => {
    const rows = filtered(), cols = ['symbol', 'name', 'industry', 'close', 'pe', 'sector_pe', 'roe', 'de', 'eps_g', 'rev_g', 'npm', 'mcap_cr', 'div_yield', 'promoter', 'rs', 'from_high'];
    const val = (r, c) => ({symbol: r.symbol, name: r.name, industry: r.industry, close: r.t.close, pe: r.f.pe, sector_pe: r.f.sector_pe, roe: r.f.roe, de: isNum(r.f.de) ? r.f.de / 100 : '',
      eps_g: r.f.eps_g, rev_g: r.f.rev_g, npm: r.f.npm, mcap_cr: isNum(r.f.mcap) ? Math.round(r.f.mcap / 1e7) : '', div_yield: r.f.div_yield, promoter: r.f.promoter, rs: r.t.rs, from_high: r.t.from_high})[c];
    const csv = [cols.join(',')].concat(rows.map(r => cols.map(c => { const v = val(r, c); return v == null ? '' : /[",]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : v; }).join(','))).join('\n');
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([csv], {type: 'text/csv'})); a.download = `stocks-${new Date().toISOString().slice(0, 10)}.csv`; a.click(); };
  fillViews();
  drawStocks();
  if (window.WSV) WSV.portfolio('pins-st');
}
function filtered() {
  const act = FILT.filter(([k]) => ST.f[k] !== undefined);
  return allStocks().filter(r => (!ST.q || r.symbol.toLowerCase().includes(ST.q) || (r.name || '').toLowerCase().includes(ST.q)) &&
    (!ST.sector || r.industry === ST.sector) &&
    (ST.chip === 'all' || (ST.chip === 'act' && window.WSV && WSV.actionable(r)) || (ST.chip === 'gate' && r.gate) || (ST.chip === 'trend' && r.t.trend_ok) || (ST.chip === 'breakout' && r.t.breakout) || (ST.chip === 'near' && r.t.from_high >= -5)) &&
    act.every(([k, , , fn]) => fn(r, ST.f[k])));
}
function drawStocks() {
  let rows = filtered();
  const key = COLS[ST.sort][1];
  rows.sort((a, b) => { const x = key(a), y = key(b); if (x == null) return 1; if (y == null) return -1; return (typeof x === 'string' ? x.localeCompare(y) : x - y) * ST.dir; });
  $('#st-n').textContent = `${rows.length} stocks${Object.keys(ST.f).length ? ` · ${Object.keys(ST.f).length} filter${Object.keys(ST.f).length > 1 ? 's' : ''}` : ''}`;
  if (window.WSV && window.matchMedia('(max-width: 700px)').matches) {   // phones: cards, no horizontal scrolling
    $('#st-tbl').innerHTML = WSV.cards(rows.slice(0, 200)) + (rows.length > 200 ? `<div class="dim" style="padding:8px">First 200 of ${rows.length}.</div>` : '') +
      (!rows.length && ST.chip === 'act' ? '<div class="empty">Nothing actionable today. Tap “Show all”.</div>' : '');
    return;
  }
  $('#st-tbl').innerHTML = `<table><thead><tr>${COLS.map((c, i) => `<th class="${c[3] || ''}${i === ST.sort ? ' sorted' : ''}" data-i="${i}">${c[0]}${i === ST.sort ? (ST.dir > 0 ? ' ▲' : ' ▼') : ''}</th>`).join('')}</tr></thead>
    <tbody>${!rows.length && ST.chip === 'act' ? `<tr><td colspan="${COLS.length}" class="empty">Nothing actionable today (gate pass + BUY / ACCUMULATE / CORE-HOLD). Choose “Show all”.</td></tr>` : ''}${rows.slice(0, 600).map(r => `<tr class="click" onclick="WS.showStock('${esc(r.symbol)}')">${COLS.map(c => `<td class="${c[3] || ''}">${c[2](r)}</td>`).join('')}</tr>`).join('')}</tbody></table>${rows.length > 600 ? `<div class="dim" style="padding:8px">Showing the first 600 of ${rows.length}; narrow with filters or use ⤓ CSV for all.</div>` : ''}`;
  document.querySelectorAll('#st-tbl th').forEach(th => th.onclick = () => { const i = +th.dataset.i; ST.dir = ST.sort === i ? -ST.dir : -1; ST.sort = i; drawStocks(); });
}
function makeSortable(root) {
  root.querySelectorAll('table.sortable').forEach(tb => tb.querySelectorAll('th').forEach((th, i) => th.onclick = () => {
    const body = tb.tBodies[0], rows = [...body.rows], asc = th.dataset.asc !== '1'; th.dataset.asc = asc ? '1' : '0';
    rows.sort((a, b) => { const x = a.cells[i].dataset.v ?? a.cells[i].innerText, y = b.cells[i].dataset.v ?? b.cells[i].innerText;
      const nx = parseFloat(String(x).replace(/[₹,+%]/g, '')), ny = parseFloat(String(y).replace(/[₹,+%]/g, ''));
      return (isNaN(nx) || isNaN(ny) ? String(x).localeCompare(String(y)) : nx - ny) * (asc ? 1 : -1); });
    rows.forEach(r => body.appendChild(r)); }));
}

/* ---------- stock detail ---------- */
let detailChart = null;
function closeDetail(silent) {
  if ($('#drawer').hidden) return;
  $('#drawer').hidden = true; document.body.style.overflow = '';
  if (detailChart) { try { detailChart.remove(); } catch (e) {} detailChart = null; }
  if (!silent && location.hash.startsWith('#stock/')) history.replaceState(null, '', '#' + (rendered.last || 'overview'));
}
function bars(vals, labels, fmt) {
  const v = (vals || []).map(x => isNum(x) ? x : null); if (!v.some(x => x != null)) return '<div class="dim">No data</div>';
  const mx = Math.max(...v.filter(x => x != null).map(Math.abs)) || 1;
  return `<div class="minibars">${v.map(x => `<div class="${x < 0 ? 'neg' : ''}" style="height:${x == null ? 2 : Math.max(4, Math.abs(x) / mx * 100)}%" title="${x == null ? '–' : fmt(x)}"></div>`).join('')}</div>
    <div class="minibars-l">${(labels || []).map((l, i) => `<span>${esc(l)}<br>${v[i] == null ? '–' : fmt(v[i])}</span>`).join('')}</div>`;
}
function openDetail(sym) {
  const r = bySym(sym);
  const pos = [...(D.paper?.open || [])].find(p => p.symbol === sym);
  const closedTrades = (D.paper?.closed || []).filter(p => p.symbol === sym);
  $('#drawer').hidden = false; document.body.style.overflow = 'hidden';
  if (!r) { $('#drawer-panel').innerHTML = `<div class="d-head"><div class="sym" style="font-size:20px">${esc(sym)}</div><button class="close" data-close>✕ Close</button></div><div class="empty">This stock is not in today's data.</div>`; return; }
  const t = r.t, f = r.f, fin = r.fin || {}, plan = r.plan, pc = r.plan_core;
  const up = isNum(f.target) && isNum(t.close) ? (f.target / t.close - 1) * 100 : null;
  const gv = isNum(f.graham) && isNum(t.close) ? (t.close / f.graham - 1) * 100 : null;
  const r52 = isNum(t.hi52) && isNum(t.lo52) && t.hi52 > t.lo52 ? (t.close - t.lo52) / (t.hi52 - t.lo52) * 100 : null;
  const prom = isNum(f.promoter) ? f.promoter * 100 : null, inst = isNum(f.inst) ? f.inst * 100 : null;
  const pub = prom != null && inst != null ? Math.max(0, 100 - prom - inst) : null;
  const roceLast = (fin.roce || []).filter(isNum).slice(-1)[0];
  const checks = [['ROE ≥ 15%', isNum(f.roe) && f.roe >= 0.15], ['Debt/equity ≤ 1x (not for banks)', !isNum(f.de) || f.de <= 100 || /bank|financ/i.test(r.industry)],
    ['Profit or revenue growing', (isNum(f.eps_g) && f.eps_g > 0) || (isNum(f.rev_g) && f.rev_g >= 0.08)], ['Market cap ≥ ₹2,000 Cr', isNum(f.mcap) && f.mcap >= 2e10],
    ['Price > 50 > 150 > 200 DMA', !!t.trend_ok], ['RS rating ≥ 80', isNum(t.rs) && t.rs >= 80], ['Breakout on 1.5x volume', !!t.breakout], ['Not over-extended (≤25% above 50 DMA)', !t.extended]];
  const kv = rows => `<div class="kv">${rows.map(([a, b]) => `<span>${a}</span><span>${b}</span>`).join('')}</div>`;
  $('#drawer-panel').innerHTML = `
  <div class="d-head">
    <div><div><span class="sym" style="font-size:22px">${esc(r.symbol)}</span> ${window.WSX ? WSX.rotStatus(r.symbol) : ''}</div>
      <div class="mut">${esc(r.name)} · ${esc(r.industry)}</div></div>
    <div style="text-align:right"><div class="d-price">${num(t.close, 2)}</div><div>${pct(t.chg_1d, 2)} today</div></div>
    <button class="rpt cmpbtn" data-s="${esc(r.symbol)}" onclick="window.WSR && WSR.cmpToggle('${esc(r.symbol)}')">${window.WSR && WSR.cmpList().includes(r.symbol) ? '✓ In compare' : '+ Compare'}</button>
    <button class="rpt" onclick="window.WSR && WSR.print('${esc(r.symbol)}')" title="Plain-language report: why this stock, fundamentals, technicals, 5-year chart">⎙ PDF report</button>
    <button class="close" data-close>✕</button>
  </div>
  <div class="d-body">
    <div>
      <div class="card"><div class="range">${['3M', '6M', '1Y', '3Y', '5Y'].map(x => `<span class="chip${x === '1Y' ? ' on' : ''}" data-r="${x}">${x}</span>`).join('')}
        <span class="dim" style="margin-left:auto;font-size:11px"><i style="display:inline-block;width:10px;height:2px;background:#5aa9ff;vertical-align:middle"></i> 50 DMA &nbsp;<i style="display:inline-block;width:10px;height:2px;background:#8a9099;vertical-align:middle"></i> 200 DMA</span></div>
        <div class="chart-lg" id="d-chart"></div></div>
      <div class="grid g3" style="margin-top:10px" id="d-fin">${finCards(fin)}</div>
      ${r.ai ? `<div class="card" style="margin-top:10px"><div class="mut">AI read</div><div style="margin-top:4px">${r.ai.red_flag ? '<span class="neg">⚠ ' + esc(r.ai.flag_reason) + '</span><br>' : ''}${esc(r.ai.one_line || '')}</div>${r.ai.catalyst ? `<div class="dim" style="margin-top:4px">Catalyst: ${esc(r.ai.catalyst)}</div>` : ''}</div>` : ''}
      <div class="card" style="margin-top:10px" id="d-actions"><div class="mut">Dividends, splits &amp; events</div><div class="dim" style="margin-top:4px">Loading…</div></div>
      <div class="card" style="margin-top:10px" id="d-news"><div class="mut">News</div><ul class="news">${newsList(r.news)}</ul></div>
    </div>
    <div class="grid" style="align-content:start">
      ${window.WSV ? WSV.detail(r) : ''}
      <div class="card" id="d-ind"><div class="mut">Indicators</div><div class="dim" style="margin-top:4px">Calculating…</div></div>
      ${window.WSX ? WSX.detail(r.symbol) : ''}
      ${false ? `<div class="card" style="border-color:#3a3320"><div class="amb">${pos ? 'Legacy paper ticket (archived)' : 'Legacy trade plan'}</div>${kv([
        ...(pos ? [['Bought', `${num(pos.qty, 0)} @ ${num(pos.entry_price, 2)} on ${esc(pos.entry_date)}`], ['Invested', inr(pos.invested)], ['P&amp;L', `${sinr(pos.pnl)} ${pct(pos.pnl_pct, 2)}`], ['Target (+5%)', num(pos.target, 2)], ['Stop', num(pos.stop, 2)]] : []),
        ...(plan && !pos ? [['Entry', num(plan.entry, 2)], ['Stop', `${num(plan.stop, 2)} <span class="neg">-${num(plan.stop_pct)}%</span>`], ['2R target', num(plan.target_2r, 2)], ['Qty (1% risk)', `${plan.qty} · ${inr(plan.value)}`], ['Max loss', inr(plan.max_loss)]] : [])])}</div>` : ''}
      <div class="card"><div class="mut">Valuation <span class="dim">· fundamentals ${isNum(f.asof) ? 'fetched ' + new Date(f.asof * 1000).toISOString().slice(0, 10) : 'undated'}</span></div>${kv([['Market cap', cr(f.mcap)], ['PE (trailing)', num(f.pe, 1)], ['Sector median PE', num(f.sector_pe, 1)], ['Forward PE', num(f.fpe, 1)],
        ['Price / book', num(f.pb, 1)], ['EV / EBITDA', num(f.ev_ebitda, 1)], ['Graham value', `${num(f.graham, 0)} ${gv == null ? '' : `<span class="dim">(price ${gv >= 0 ? '+' : ''}${num(gv, 0)}%)</span>`}`],
        ['Analyst target', `${num(f.target, 0)} ${pct(up, 1)}`], ['Analysts · rating', `${f.analysts ?? '–'} · ${esc((f.rating || '–').replace('_', ' '))}`]])}</div>
      <div class="card"><div class="mut">Quality &amp; growth</div>${kv([['ROE', frac(f.roe, 1)], ['ROA', frac(f.roa, 1)], ['ROCE (latest FY)', isNum(roceLast) ? num(roceLast, 1) + '%' : '–'],
        ['Operating margin', frac(f.opm, 1)], ['Net margin', frac(f.npm, 1)], ['Revenue growth', frac(f.rev_g, 1)], ['EPS growth', frac(f.eps_g, 1)],
        ['Debt / equity', isNum(f.de) ? num(f.de / 100, 2) + 'x' : '–'], ['Current ratio', num(f.current_ratio, 2)], ['Dividend yield', isNum(f.div_yield) ? num(f.div_yield, 2) + '%' : '–'], ['Beta', num(f.beta, 2)]])}</div>
      <div class="card"><div class="mut">Technicals</div>${kv([['RS rating', t.rs ?? '–'], ['1W / 1M / 3M', `${pct(t.ret_1w)} ${pct(t.ret_1m)} ${pct(t.ret_3m)}`], ['vs 50 DMA', `${num(t.s50, 1)} ${pct(t.ext50)}`],
        ['200 DMA', `${num(t.s200, 1)} ${t.close > t.s200 ? '<span class="pos">above</span>' : '<span class="neg">below</span>'}`], ['Volume vs 50d avg', num(t.vol_x, 2) + 'x'], ['ATR (14)', num(t.atr, 2)]])}
        <div class="mut" style="margin-top:8px;font-size:11px">52-week range ${num(t.lo52, 0)} – ${num(t.hi52, 0)}</div><div class="r52">${r52 == null ? '' : `<i style="left:${r52}%"></i>`}</div></div>
      <div class="card"><div class="mut">Shareholding</div>
        <div class="split-bar" style="height:10px"><span style="width:${prom || 0}%;background:var(--amb)"></span><span style="width:${inst || 0}%;background:var(--blu)"></span><span style="flex:1;background:#3a3f47"></span></div>
        <div class="legend"><span><i style="background:var(--amb)"></i>Promoter/insider ${prom == null ? '–' : num(prom, 1) + '%'}</span><span><i style="background:var(--blu)"></i>Institutions ${inst == null ? '–' : num(inst, 1) + '%'}</span><span><i style="background:#3a3f47"></i>Public ${pub == null ? '–' : num(pub, 1) + '%'}</span></div></div>
      ${closedTrades.length ? `<div class="card"><div class="mut">Past paper trades</div>${kv(closedTrades.map(p => [esc(p.exit_date), `${pct(p.pnl_pct, 2)} · ${esc(p.reason)}`]))}</div>` : ''}
    </div>
  </div>`;
  drawDetailChart(sym, r, pos, '1Y');
  /* wave chart is drawn once verdict_detail.json arrives (WSV.detail upgrades the card) */
  fillActions(sym, r);
  if (window.WSL) WSL.stockExtra(sym, r);
  document.querySelectorAll('#drawer-panel .range .chip').forEach(c => c.onclick = () => {
    document.querySelectorAll('#drawer-panel .range .chip').forEach(x => x.classList.remove('on')); c.classList.add('on'); drawDetailChart(sym, r, pos, c.dataset.r); });
  $('#drawer-panel').scrollTop = 0;
}
/* 5-year daily history, dividends, splits and news per stock: served from the repo's `history` branch */
const HIST_BASE = (() => { const h = location.hostname, r = location.pathname.split('/').filter(Boolean)[0];
  return h.endsWith('github.io') && r ? `https://raw.githubusercontent.com/${h.split('.')[0]}/${r}/history/h/` : 'h/'; })();
const HIST = {};
function loadHist(sym) {
  if (!HIST[sym]) HIST[sym] = fetch(HIST_BASE + encodeURIComponent(sym) + '.json?d=' + new Date().toISOString().slice(0, 10))
    .then(r => r.ok ? r.json() : null).catch(() => null);
  return HIST[sym];
}
const dayOf = t => Math.floor((t + 19800) / 86400);            // works for UTC- or IST-midnight timestamps
function mergedSeries(sym, h) {
  const s = S[sym], out = {t: [], o: [], h: [], l: [], c: [], v: []};
  const push = (d, o, hi, lo, c, v) => { out.t.push(d * 86400); out.o.push(o); out.h.push(hi); out.l.push(lo); out.c.push(c); out.v.push(v); };
  if (h) h.t.forEach((d, i) => push(d, h.o[i], h.h[i], h.l[i], h.c[i], h.v[i]));
  const last = h && h.t.length ? h.t[h.t.length - 1] : -1;
  if (s) s.t.forEach((t, i) => { const d = dayOf(t); if (d > last) push(d, s.o[i], s.h[i], s.l[i], s.c[i], s.v[i]); });
  return out.t.length ? out : null;
}
function weekly(s) {                                        // daily -> weekly candles for the 3Y / 5Y views
  const w = {t: [], o: [], h: [], l: [], c: [], v: [], idx: []};
  s.t.forEach((t, i) => { const wk = Math.floor((t / 86400 + 3) / 7);
    if (w.idx.length && w.idx[w.idx.length - 1] === wk) { const j = w.t.length - 1; w.h[j] = Math.max(w.h[j], s.h[i]); w.l[j] = Math.min(w.l[j], s.l[i]); w.c[j] = s.c[i]; w.v[j] += s.v[i]; w.last[j] = i; }
    else { w.idx.push(wk); w.t.push(t); w.o.push(s.o[i]); w.h.push(s.h[i]); w.l.push(s.l[i]); w.c.push(s.c[i]); w.v.push(s.v[i]); (w.last = w.last || []).push(i); } });
  return w;
}
const finCards = fin => `<div class="card"><div class="mut">Revenue (₹ Cr)</div>${bars((fin.revenue || []).map(x => isNum(x) ? x / 1e7 : null), fin.years, x => Math.round(x).toLocaleString('en-IN'))}</div>
        <div class="card"><div class="mut">Net profit (₹ Cr)</div>${bars((fin.profit || []).map(x => isNum(x) ? x / 1e7 : null), fin.years, x => Math.round(x).toLocaleString('en-IN'))}</div>
        <div class="card"><div class="mut">ROCE (%)</div>${bars(fin.roce, fin.years, x => num(x, 1))}</div>`;
const newsList = arr => (arr || []).map(x => `<li><span class="d">${esc(x.date)}</span>${x.tag ? `<span class="tag t-watch" style="margin-right:6px">${esc(x.tag)}</span>` : ''}<a href="${esc(x.link || '#')}" target="_blank" rel="noopener">${esc(x.title)}</a></li>`).join('') || '<li>No recent headlines.</li>';
async function fillActions(sym, r) {
  const h = await loadHist(sym), el = $('#d-actions'), ne = $('#d-news');
  if (!el || bySym(sym) !== r) return;
  if (!h) { el.innerHTML = '<div class="mut">Dividends, splits &amp; events</div><div class="dim" style="margin-top:4px">History for this stock appears after the next market-close run.</div>'; return; }
  if (!(r.fin && (r.fin.years || []).length) && h.fin && (h.fin.years || []).length && $('#d-fin')) $('#d-fin').innerHTML = finCards(h.fin);
  const div = h.div || [], spl = h.spl || [], ev = h.ev || {}, today = new Date().toISOString().slice(0, 10);
  const yr = {}; div.forEach(([d, a]) => { const y = d.slice(0, 4); yr[y] = (yr[y] || 0) + a; });
  const years = Object.keys(yr).sort().slice(-6), last = r.t?.close || (h.c || []).slice(-1)[0];
  const ago = new Date(Date.now() - 365 * 864e5).toISOString().slice(0, 10), ttm = div.filter(([d]) => d >= ago).reduce((a, [, x]) => a + x, 0);
  const up = [ev.ex_div && ev.ex_div >= today ? `Ex-dividend <b>${esc(ev.ex_div)}</b>` : '', ev.results && ev.results >= today ? `Results <b>${esc(ev.results)}</b>` : ''].filter(Boolean);
  el.innerHTML = `<div class="mut">Dividends, splits &amp; events <span class="dim">· 5 years</span></div>
    ${up.length ? `<div class="amb" style="margin-top:6px">Coming up: ${up.join(' · ')}</div>` : ''}
    <div class="kv" style="margin-top:6px"><span>Dividend, last 12 months</span><span>${ttm ? `₹${num(ttm, 2)} / share · ${num(ttm / last * 100, 2)}% yield` : 'none'}</span>
      <span>Payouts in 5 years</span><span>${div.length}</span>
      <span>Splits / bonus</span><span>${spl.length ? spl.map(([d, x]) => `${esc(d)} (×${+x.toFixed(2)})`).join(', ') : 'none'}</span></div>
    ${years.length ? `<div class="mut" style="margin-top:8px;font-size:11px">Dividend per share by calendar year (₹)</div>${bars(years.map(y => yr[y]), years, x => num(x, 2))}` : ''}
    ${div.length ? `<div class="tbl" style="margin-top:6px"><table><thead><tr><th class="l">Ex-date</th><th>₹ / share</th></tr></thead><tbody>${div.slice(-8).reverse().map(([d, a]) => `<tr><td class="l">${esc(d)}</td><td>${num(a, 2)}</td></tr>`).join('')}</tbody></table></div>` : ''}
    <div class="dim" style="font-size:11px;margin-top:6px">Chart prices are split-adjusted, not dividend-adjusted. Markers: D = dividend, ×N = split or bonus.</div>`;
  if (ne && (h.news || []).length) ne.innerHTML = `<div class="mut">News <span class="dim">· last 45 days · tagged: results, dividends, bonus/split, buybacks, orders, M&amp;A, regulator…</span></div><ul class="news">${newsList(h.news)}</ul>`;
}
async function drawDetailChart(sym, r, pos, range) {
  const el = $('#d-chart'); if (detailChart) { try { detailChart.remove(); } catch (e) {} detailChart = null; }
  if (!LC()) return;
  if (!S[sym]) el.innerHTML = '<div class="empty">Loading 5-year history…</div>';
  const hist = await loadHist(sym);
  if ($('#d-chart') !== el) return;                          // drawer moved on to another stock
  const d = mergedSeries(sym, hist);
  if (!d) { el.innerHTML = '<div class="empty">No price history available for this stock yet (history refreshes after each market close).</div>'; return; }
  el.innerHTML = ''; if (detailChart) { try { detailChart.remove(); } catch (e) {} detailChart = null; }
  const n = {['3M']: 63, ['6M']: 126, ['1Y']: 250, ['3Y']: 750, ['5Y']: 1e9}[range] || 250;
  const wk = n > 300, d50 = sma(d.c, 50), d200 = sma(d.c, 200);
  let s = d, s50 = d50, s200 = d200;
  if (wk) { const w = weekly(d); s = w; s50 = w.last.map(i => d50[i]); s200 = w.last.map(i => d200[i]); }
  const start = Math.max(0, s.t.length - (wk ? Math.ceil(n / 5) : n));
  const ch = LC().createChart(el, Object.assign(chartOpts(400), {handleScroll: true, handleScale: true})); detailChart = ch;
  const cs = ch.addCandlestickSeries({upColor: '#3ccf91', downColor: '#ff5d5d', borderVisible: false, wickUpColor: '#3ccf91', wickDownColor: '#ff5d5d'});
  cs.setData(s.t.slice(start).map((t, i) => ({time: t, open: s.o[start + i], high: s.h[start + i], low: s.l[start + i], close: s.c[start + i]})));
  const vs = ch.addHistogramSeries({priceScaleId: 'vol', priceFormat: {type: 'volume'}, lastValueVisible: false, priceLineVisible: false});
  ch.priceScale('vol').applyOptions({scaleMargins: {top: 0.82, bottom: 0}});
  vs.setData(s.t.slice(start).map((t, i) => ({time: t, value: s.v[start + i], color: s.c[start + i] >= s.o[start + i] ? 'rgba(60,207,145,.35)' : 'rgba(255,93,93,.35)'})));
  [[s50, '#5aa9ff'], [s200, '#8a9099']].forEach(([arr, col]) => { const ls = ch.addLineSeries({color: col, lineWidth: 1, priceLineVisible: false, lastValueVisible: false});
    ls.setData(s.t.slice(start).map((t, i) => arr[start + i] == null ? null : {time: t, value: +arr[start + i].toFixed(2)}).filter(Boolean)); });
  if (hist) {                                                // dividend and split markers on the bar they happened
    const t0 = s.t[start], snap = iso => { const x = Date.parse(iso + 'T00:00:00Z') / 1000; let k = s.t.length - 1; while (k > 0 && s.t[k] > x) k--; return s.t[k]; };
    const mk = [...(hist.div || []).map(([dt, a]) => ({time: snap(dt), position: 'aboveBar', color: '#f5a524', shape: 'circle', text: 'D ₹' + a})),
      ...(hist.spl || []).map(([dt, x]) => ({time: snap(dt), position: 'belowBar', color: '#5aa9ff', shape: 'arrowUp', text: 'Split/bonus ×' + +x.toFixed(2)}))]
      .filter(m => m.time >= t0).sort((a, b) => a.time - b.time);
    cs.setMarkers(mk);
  }
  const line = (price, color, title) => isNum(price) && cs.createPriceLine({price, color, lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title});
  const v2p = window.WSX && WSX.plan(sym);
  if (v2p) { line(v2p.entry, '#f5a524', 'Entry'); line(v2p.target, '#3ccf91', 'Target'); line(v2p.stop, '#ff5d5d', 'Stop'); }
  ch.timeScale().fitContent();
}

/* ---------- private ---------- */
function priv() {
  const el = $('#p-private'), st = D.private_state;
  if (st === 'no_holdings') { el.innerHTML = '<div class="empty">No holdings yet. Add them to the <b>PORTFOLIO_CSV</b> secret (symbol,qty,buy_price,buy_date) and run the workflow.</div>'; return; }
  if (st !== 'ok' || !D.private_enc) { el.innerHTML = '<div class="empty">The private tab is locked until the <b>PRIVATE_PASSWORD</b> secret is set.</div>'; return; }
  el.innerHTML = `<div class="lock" id="priv-lock"><div style="font-size:28px">🔒</div><div>Private portfolio</div>
    <form id="priv-form"><input id="priv-pw" type="password" placeholder="Password" autocomplete="current-password"><button>Unlock</button></form>
    <div class="err" id="priv-err"></div><div class="sub">AES-256 encrypted. Decrypts only in your browser.</div></div><div id="priv-body"></div>`;
  const unlock = async pw => { const P = D.private_enc, b = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
    try { const km = await crypto.subtle.importKey('raw', new TextEncoder().encode(pw), 'PBKDF2', false, ['deriveKey']);
      const key = await crypto.subtle.deriveKey({name: 'PBKDF2', salt: b(P.s), iterations: P.n, hash: 'SHA-256'}, km, {name: 'AES-GCM', length: 256}, false, ['decrypt']);
      const pt = await crypto.subtle.decrypt({name: 'AES-GCM', iv: b(P.i)}, key, b(P.c));
      $('#priv-body').innerHTML = new TextDecoder().decode(pt); $('#priv-lock').style.display = 'none';
      try { sessionStorage.setItem('wpw', pw); } catch (e) {} return true; } catch (e) { return false; } };
  $('#priv-form').onsubmit = async e => { e.preventDefault(); $('#priv-err').textContent = (await unlock($('#priv-pw').value)) ? '' : 'Wrong password'; };
  try { const s = sessionStorage.getItem('wpw'); if (s) unlock(s); } catch (e) {}
}

boot();
})();
