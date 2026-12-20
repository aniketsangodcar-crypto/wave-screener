/* Wave Screener v2 panes: momentum signals, paper trading v2, backtest. Uses helpers exposed by app.js. */
(() => {
'use strict';
const W = window.WS, H = W.h, {esc, num, pct, inr, sinr, isNum} = H;
const $ = (s, el = document) => el.querySelector(s);
const V = () => W.D().v2 || {};
const regCls = s => /Strong bull|Bullish/.test(s || '') ? 't-buy' : /bear/i.test(s || '') ? 't-avoid' : 't-watch';
const bandCls = b => ({'STRONG BUY': 't-buy', 'BUY': 't-buy', 'WATCH': 't-watch'}[b] || 't-core');
const k = (v, l, sub = '') => `<div class="card kpi"><div class="v">${v}</div><div class="l">${l}</div>${sub ? `<div class="s">${sub}</div>` : ''}</div>`;
const toT = d => Math.floor(new Date(d + 'T00:00:00Z').getTime() / 1000);
const fx = x => isNum(x) ? x : null;

function strip() {
  const v = V(), r = v.regime || {}, s = (v.book || {}).summary || {}, dq = v.data_quality || {};
  if (!v.regime) return '';
  return `<div class="grid g5 v2strip">
    <div class="card kpi"><div class="l">Market regime</div><div class="v"><span class="tag ${regCls(r.state)}" style="font-size:14px">${esc(r.state)}</span></div>
      <div class="s">score ${r.score ?? '–'}/10 · breadth ${num(r.breadth, 0)}% · ${r.allow_new ? `max ${r.max_positions} positions` : 'no new longs'}</div></div>
    ${k(`${(v.signals || []).length} <span class="dim">/ ${(v.watchlist || []).length}</span>`, 'BUY signals / watchlist', `session ${esc(v.session_date || '–')}`)}
    ${k(inr(s.equity), 'Momentum book', `${pct(s.return_pct, 2)} · core book ${pct(v.core?.book?.summary?.return_pct, 2)}`)}
    ${k(`${num(s.exposure_pct, 0)}%`, 'Exposure', `${s.open || 0} open · ${s.pending || 0} pending`)}
    ${k(`${s.win_rate == null ? '–' : s.win_rate + '%'} <span class="dim">·</span> ${s.profit_factor ?? '–'}`, 'Win rate · profit factor', `max drawdown ${num(s.max_dd, 1)}% · ${s.closed || 0} closed`)}
  </div>${dq.intraday_run ? '<div class="note">Market is open: signals below are from the last completed candle; they refresh after 15:40 IST.</div>' : ''}`;
}

function sigRow(it, i) {
  const p = it.plan || {}, zone = isNum(p.entry) ? `${num(p.entry, 2)}–${num(p.entry * (1 + (V().config?.MAX_GAP_UP || 0.02)), 2)}` : '–';
  return `<tr class="click" data-x="${i}"><td class="l"><span class="sym">${esc(it.symbol)}</span><div class="c-name">${esc((it.industry || '').slice(0, 24))}</div></td>
    <td><span class="tag ${it.setup === 'pullback' ? 't-watch' : 't-buy'}">${esc(it.setup || it.band)}</span></td><td data-v="${it.score}"><b>${num(it.score, 1)}</b></td><td>${num(it.close, 2)}</td><td>${zone}</td>
    <td>${num(p.stop, 2)} <span class="neg">-${num(p.stop_pct, 1)}%</span></td><td>${num(p.target, 2)} <span class="pos">+${num(p.target_pct, 1)}%</span></td>
    <td data-v="${p.stop_pct}">${num(p.stop_pct, 1)}%</td><td>${it.rs}</td><td>${num(it.vol_x, 1)}x</td><td>${num(it.rsi, 0)}</td><td>${num(it.adx, 0)}</td></tr>
    <tr class="xrow" id="x-${i}" hidden><td colspan="12">${explain(it)}</td></tr>`;
}
function explain(it) {
  const e = it.explain || {}, f = it.factors || {};
  const fac = Object.entries(f).map(([n, v]) => `<span class="fac">${esc(n.replace('_', '/'))} <b>${num(v, 1)}</b></span>`).join('');
  const rows = [['Why it qualifies', e.why], ['Technical setup', e.setup], ['Momentum', e.momentum], ['Volume', e.volume], ['Fundamentals', e.fundamentals],
    ['News', e.news], ['Key risks', e.risks], ['Invalidated if', e.invalidation]].filter(r => r[1]);
  return `<div class="xbox"><div class="facs">${fac}</div>${rows.length ? `<div class="kv">${rows.map(([a, b]) => `<span>${a}</span><span>${esc(b)}</span>`).join('')}</div>`
    : `<div class="dim">AI explanation unavailable this run (no key or call failed). Numbers above are the full basis of the signal.</div>`}
    ${(it.news || []).length ? `<ul class="news">${it.news.slice(0, 4).map(x => `<li><span class="d">${esc(x.date)}</span><a href="${esc(x.link || '#')}" target="_blank" rel="noopener">${esc(x.title)}</a></li>`).join('')}</ul>` : ''}
    <a class="lnk" onclick="WS.showStock('${esc(it.symbol)}')">Open stock page →</a></div>`;
}

function mom() {
  const v = V(), el = $('#p-mom');
  if (!v.regime) { el.innerHTML = '<div class="empty">The momentum engine has not run yet.</div>'; return; }
  const r = v.regime, dq = v.data_quality || {}, c = v.config || {}, sig = v.signals || [], wl = v.watchlist || [];
  const head = `<tr><th class="l">Stock</th><th>Setup</th><th>Score</th><th>CMP</th><th>Entry zone</th><th>Stop</th><th>Objective (2R)</th><th>Risk</th><th>RS</th><th>Vol</th><th>RSI</th><th>ADX</th></tr>`;
  el.innerHTML = strip() + `
  <h2>Live BUY signals <span class="hint">top ${c.MAX_SIGNALS} by score · breakout or pullback · enter next open within the zone · no fixed target: the trailing stop decides the exit · click a row for the AI note</span></h2>
  ${sig.length ? `<div class="tbl"><table class="sortable" id="sig-t"><thead>${head}</thead><tbody>${sig.map(sigRow).join('')}</tbody></table></div>`
    : `<div class="empty">No stock passed every rule today${r.allow_new ? '' : ` — the ${esc(r.state)} regime blocks new longs`}. Three good signals beat thirty weak ones.</div>`}
  <h2>Watchlist <span class="hint">score ≥ ${c.SCORE_WATCH} but a rule is not met yet — the reason is shown</span></h2>
  <div class="tbl"><table class="sortable"><thead><tr><th class="l">Stock</th><th>Score</th><th>CMP</th><th>R:R</th><th>RS</th><th>Vol</th><th>RSI</th><th>ADX</th><th class="l">Waiting for</th></tr></thead><tbody>
  ${wl.map(it => `<tr class="click" onclick="WS.showStock('${esc(it.symbol)}')"><td class="l"><span class="sym">${esc(it.symbol)}</span></td><td data-v="${it.score}">${num(it.score, 1)}</td>
    <td>${num(it.close, 2)}</td><td>${num(it.plan?.rr, 2)}</td><td>${it.rs}</td><td>${num(it.vol_x, 1)}x</td><td>${num(it.rsi, 0)}</td><td>${num(it.adx, 0)}</td><td class="l mut">${esc(it.reason)}</td></tr>`).join('') || '<tr><td colspan="9" class="empty">Empty.</td></tr>'}
  </tbody></table></div>
  <div class="grid g2" style="margin-top:0">
    <div><h2>Regime rules</h2><div class="card"><div class="kv">
      <span>Current</span><span><span class="tag ${regCls(r.state)}">${esc(r.state)}</span> as of ${esc(r.date)}</span>
      <span>Inputs</span><span>${esc(r.source)} + breadth (% above 50 DMA)</span>
      <span>New entries</span><span>${r.allow_new ? 'allowed' : '<span class="neg">disabled</span>'}</span>
      <span>Risk per trade</span><span>${num((c.PORT_RISK || 0) * 100 * (r.size_mult || 0), 2)}% of equity (×${r.size_mult})</span>
      <span>Max positions</span><span>${r.max_positions}</span>
      <span>Exits</span><span>${num(c.STOP_ATR_MIN, 1)}–${num(c.STOP_ATR_MAX, 1)} ATR stop · break-even at +${c.BREAKEVEN_R}R · trail highest close − ${c.TRAIL_ATR} ATR from +${c.TRAIL_START_R}R · out if no +1R in ${c.STALE_SESSIONS} sessions · winners run up to ${c.MAX_HOLD} sessions</span>
    </div><div class="chart" id="reg-chart" style="height:120px"></div></div></div>
    <div><h2>Data quality <span class="hint">${esc(dq.checked_at || '')}</span></h2><div class="card"><div class="kv">
      <span>Last completed session</span><span>${esc(dq.session_date || '–')}</span>
      <span>Source</span><span>${esc(dq.source || '')}</span>
      <span>Universe</span><span class="${/FALLBACK|cached/.test(dq.universe?.source || '') ? 'neg' : ''}">${esc(dq.universe?.source || '–')}</span>
      <span>Price fetch</span><span>${dq.fetch?.received ?? '–'} of ${dq.fetch?.requested ?? '–'} received${dq.fetch?.failed_chunks ? ` · <span class="neg">${dq.fetch.failed_chunks} failed chunks</span>` : ''}</span>
      <span>Stock status</span><span>${Object.entries(dq.counts || {}).map(([a, b]) => `${esc(a)} ${b}`).join(' · ')}</span>
    </div>${(dq.flagged || []).length ? `<details><summary class="mut">${dq.flagged.length} stocks excluded from signals</summary><div class="kv">${dq.flagged.map(x => `<span>${esc(x.symbol)}</span><span class="dim">${esc(x.status)}: ${esc(x.note || '')}</span>`).join('')}</div></details>` : ''}</div></div>
  </div>`;
  el.querySelectorAll('#sig-t tr[data-x]').forEach(tr => tr.onclick = () => { const x = $('#x-' + tr.dataset.x); x.hidden = !x.hidden; });
  const h = (r.history || []);
  if (h.length > 2) W.lineChart($('#reg-chart'), [{data: h.map(p => ({time: toT(p.d), value: p.s})), color: '#f5a524', last: true}], 120);
}

function book() {
  const B = V().book || {}, s = B.summary || {}, el = $('#p-book');
  if (!B.summary) { el.innerHTML = '<div class="empty">Paper trading v2 starts with the first after-close run.</div>'; return; }
  const open = B.open || [], closed = [...(B.closed || [])].reverse(), pend = B.pending || [];
  const tbl = (rows, isClosed) => `<div class="tbl"><table class="sortable"><thead><tr><th class="l">Stock</th><th>Signal</th><th>Entry date</th><th>Entry</th><th>Qty</th><th>Capital</th><th>Max risk</th>
    <th>Stop</th><th>Setup</th><th>${isClosed ? 'Exit' : 'Now'}</th><th>Sessions</th><th>Realised</th><th>Unrealised</th><th>P&amp;L %</th>${isClosed ? '<th>Exit date</th><th class="l">Exit reason</th>' : '<th class="l">Stop type</th>'}</tr></thead><tbody>
    ${rows.map(p => `<tr class="click" onclick="WS.showStock('${esc(p.symbol)}')"><td class="l"><span class="sym">${esc(p.symbol)}</span><div class="c-name">${esc((p.name || '').slice(0, 26))}</div></td>
      <td>${esc(p.signal_date)}</td><td>${esc(p.entry_date)}</td><td>${num(p.entry_price, 2)}</td><td>${p.qty_open !== p.qty && !isClosed ? `${p.qty_open}/${p.qty}` : p.qty}</td><td>${inr(p.capital)}</td><td>${inr(p.max_risk)}</td>
      <td>${num(p.stop, 2)}</td><td>${esc(p.setup || '–')}</td><td>${num(isClosed ? p.exit_price : p.last_price, 2)}</td><td>${p.sessions}</td>
      <td data-v="${p.realised}">${sinr(p.realised)}</td><td data-v="${p.unrealised}">${sinr(p.unrealised)}</td><td data-v="${p.pnl_pct}">${pct(p.pnl_pct, 2)}</td>
      ${isClosed ? `<td>${esc(p.exit_date)}</td><td class="l">${esc(p.exit_reason)}</td>` : `<td class="l mut">${esc(p.stop_kind)}</td>`}</tr>`).join('')}</tbody></table></div>`;
  el.innerHTML = `<h2>Momentum book <span class="hint">₹${num(s.capital, 0)} notional · fills at next open + slippage · all charges included · winners run on a trailing stop · since ${esc(s.since || '–')}</span></h2>
  <div class="grid g6">${k(inr(s.equity), 'Portfolio value', pct(s.return_pct, 2))}${k(sinr(s.realised), 'Realised P&amp;L', `${s.closed} closed`)}${k(sinr(s.unrealised), 'Unrealised P&amp;L', `${s.open} open`)}
    ${k(`${num(s.exposure_pct, 0)}%`, 'Capital utilisation', `cash ${inr(s.cash)}`)}${k(inr(s.risk_open), 'Open risk to stops', `${num(s.risk_open / (s.equity || 1) * 100, 2)}% of equity`)}
    ${k(`${s.win_rate == null ? '–' : s.win_rate + '%'}`, 'Win rate', `PF ${s.profit_factor ?? '–'} · DD ${num(s.max_dd, 1)}% · hold ${s.avg_hold ?? '–'}`)}</div>
  <div class="card" style="margin-top:10px"><div class="mut">Equity (₹) and exposure</div><div class="chart" id="bk-chart"></div></div>
  ${pend.length ? `<h2>Orders for next open <span class="hint">filled only if the open stays inside the entry zone and above the stop</span></h2><div class="tbl"><table><thead><tr><th class="l">Stock</th><th>Signal date</th><th>Signal close</th><th>Stop</th><th>Planned qty</th><th>Score</th><th>Regime</th></tr></thead><tbody>
    ${pend.map(o => `<tr><td class="l sym">${esc(o.symbol)}</td><td>${esc(o.signal_date)}</td><td>${num(o.signal_close, 2)}</td><td>${num(o.stop, 2)}</td><td>${o.qty}</td><td>${num(o.score, 1)}</td><td>${esc(o.regime)}</td></tr>`).join('')}</tbody></table></div>` : ''}
  <h2>Open positions <span class="hint">${open.length}</span></h2>${open.length ? tbl(open, false) : '<div class="empty">No open positions.</div>'}
  <h2>Closed positions <span class="hint">${closed.length}</span></h2>${closed.length ? tbl(closed, true) : '<div class="empty">None yet.</div>'}
  ${(B.skipped || []).length ? `<details style="margin-top:14px"><summary class="mut">Signals not executed (${B.skipped.length}) — shows the simulation is not filling everything</summary><div class="kv">${[...B.skipped].reverse().map(x => `<span>${esc(x.date)} ${esc(x.symbol)}</span><span class="dim">${esc(x.why)}</span>`).join('')}</div></details>` : ''}`;
  const h = B.history || [];
  if (h.length >= 2) {
    const ch = W.lineChart($('#bk-chart'), [{data: h.map(p => ({time: toT(p.date), value: p.equity})), color: '#f5a524', last: true}]);
    const ex = ch.addHistogramSeries({priceScaleId: 'ex', color: 'rgba(90,169,255,.3)', lastValueVisible: false, priceLineVisible: false});
    ch.priceScale('ex').applyOptions({scaleMargins: {top: 0.75, bottom: 0}}); ex.setData(h.map(p => ({time: toT(p.date), value: p.exposure})));
  } else $('#bk-chart').innerHTML = '<div class="empty">The curve appears after 2+ sessions.</div>';
  W.makeSortable(el);
}

async function bt() {
  const el = $('#p-bt');
  let B;
  try { B = await fetch('backtest.json?' + Date.now()).then(r => { if (!r.ok) throw 0; return r.json(); }); }
  catch (e) { el.innerHTML = '<div class="empty">No backtest yet. It runs every Sunday, or start it from GitHub → Actions → Backtest → Run workflow.</div>'; return; }
  const f = B.full || {}, o = (B.walk_forward || {}).oos_summary || {}, w = B.windows || {};
  const M = [['Total trades', 'trades', x => x], ['Win rate', 'win_rate', x => x + '%'], ['Avg win', 'avg_win_pct', x => pct(x, 2)], ['Avg loss', 'avg_loss_pct', x => pct(x, 2)],
    ['Profit factor', 'profit_factor', x => x], ['Expectancy / trade', 'expectancy_pct', x => pct(x, 2)], ['Max drawdown', 'max_dd', x => pct(x, 1)], ['CAGR', 'cagr', x => pct(x, 2)],
    ['Sharpe', 'sharpe', x => x], ['Sortino', 'sortino', x => x], ['Avg hold (sessions)', 'avg_hold', x => x], ['Win / loss streak', 'max_win_streak', (x, m) => `${x} / ${m.max_loss_streak}`],
    ['Avg exposure', 'avg_exposure', x => x + '%'], ['Costs paid', 'costs_rs', x => inr(x)]];
  const col = m => M.map(([, key, fm]) => `<td>${m && m[key] != null ? fm(m[key], m) : '–'}</td>`).join('');
  const grp = (rows, label) => `<div class="tbl"><table><thead><tr><th class="l">${label}</th><th>Trades</th><th>Win rate</th><th>Expectancy</th><th>PF</th><th>P&amp;L</th></tr></thead><tbody>
    ${(rows || []).map(g => `<tr><td class="l">${esc(g.name)}</td><td>${g.trades}</td><td>${g.win_rate}%</td><td>${pct(g.expectancy_pct, 2)}</td><td>${g.profit_factor ?? '–'}</td><td>${sinr(g.pnl)}</td></tr>`).join('')}</tbody></table></div>`;
  const years = {}; (B.monthly || []).forEach(m => { const [y, mo] = m.month.split('-'); (years[y] = years[y] || {})[+mo] = m.ret; });
  const heat = v => { if (!isNum(v)) return ''; const a = Math.min(Math.abs(v) / 6, 1); return `background:${v >= 0 ? `rgba(60,207,145,${.1 + a * .5})` : `rgba(255,93,93,${.1 + a * .5})`}`; };
  const verdict = isNum(o.expectancy_pct) && o.trades >= 30 ? (o.expectancy_pct > 0 && (o.profit_factor || 0) > 1.1 ? '<span class="pos">positive out-of-sample edge so far</span>' : '<span class="neg">no reliable out-of-sample edge yet</span>') : 'not enough out-of-sample trades to judge';
  el.innerHTML = `<h2>Backtest <span class="hint">${esc(B.range?.[0])} → ${esc(B.range?.[1])} · ${B.universe} stocks · generated ${esc(B.generated_at)}</span></h2>
  <div class="card note-card"><b>Verdict:</b> ${verdict}. Out-of-sample = each year traded with parameters chosen only on the 2 years before it (walk-forward).
    <ul>${(B.caveats || []).map(c => `<li class="dim">${esc(c)}</li>`).join('')}</ul></div>
  <div class="tbl" style="margin-top:10px"><table><thead><tr><th class="l">Period</th>${M.map(m => `<th>${m[0]}</th>`).join('')}</tr></thead><tbody>
    <tr><td class="l">Full period</td>${col(f)}</tr>${w.last_5y ? `<tr><td class="l">Last 5 years</td>${col(w.last_5y)}</tr>` : ''}${w.last_3y ? `<tr><td class="l">Last 3 years</td>${col(w.last_3y)}</tr>` : ''}
    <tr><td class="l amb">Walk-forward out-of-sample</td>${col(o)}</tr></tbody></table></div>
  <div class="card" style="margin-top:10px"><div class="mut">Equity curve, % (strategy vs Nifty 50, weekly)</div><div class="chart" id="bt-chart"></div>
    <div class="legend"><span><i style="background:#f5a524"></i>Strategy (net)</span><span><i style="background:#8a9099"></i>Nifty 50</span></div></div>
  <h2>Monthly returns <span class="hint">% of portfolio, net of costs</span></h2>
  <div class="tbl"><table class="heatm"><thead><tr><th class="l">Year</th>${['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'].map(m => `<th>${m}</th>`).join('')}</tr></thead><tbody>
    ${Object.keys(years).sort().reverse().map(y => `<tr><td class="l">${y}</td>${Array.from({length: 12}, (_, i) => `<td style="${heat(years[y][i + 1])}">${isNum(years[y][i + 1]) ? num(years[y][i + 1], 1) : ''}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
  <div class="grid g2" style="margin-top:0"><div><h2>By market regime at entry</h2>${grp(B.by_regime, 'Regime')}</div><div><h2>Bull / sideways / bear</h2>${grp(B.by_market, 'Market')}</div></div>
  <div class="grid g2" style="margin-top:0"><div><h2>By setup</h2>${grp(B.by_setup, 'Setup')}<h2>By year</h2>${grp(B.by_year, 'Year')}</div><div><h2>By exit reason</h2>${grp(B.by_exit, 'Exit')}</div></div>
  <h2>Walk-forward folds <span class="hint">parameters picked on the prior 2 years, then traded blind</span></h2>
  <div class="tbl"><table><thead><tr><th>Year</th><th class="l">Chosen parameters</th><th>In-sample expectancy</th><th>OOS trades</th><th>OOS win rate</th><th>OOS expectancy</th><th>OOS PF</th></tr></thead><tbody>
    ${(B.walk_forward?.folds || []).map(x => `<tr><td>${x.year}</td><td class="l">${esc(x.chosen)}</td><td>${pct(x.is_expectancy, 2)}</td><td>${x.oos.trades}</td><td>${x.oos.win_rate ?? '–'}%</td><td>${pct(x.oos.expectancy_pct, 2)}</td><td>${x.oos.profit_factor ?? '–'}</td></tr>`).join('')}</tbody></table></div>
  <h2>Parameter sensitivity <span class="hint">full period — for robustness, not for picking the best</span></h2>
  <div class="tbl"><table><thead><tr><th class="l">Parameters</th><th>Trades</th><th>Win rate</th><th>Expectancy</th><th>PF</th><th>CAGR</th><th>Max DD</th><th>Sharpe</th></tr></thead><tbody>
    ${(B.grid || []).map(g => `<tr><td class="l">${esc(g.params)}</td><td>${g.trades}</td><td>${g.win_rate ?? '–'}%</td><td>${pct(g.expectancy_pct, 2)}</td><td>${g.profit_factor ?? '–'}</td><td>${pct(g.cagr, 2)}</td><td>${pct(g.max_dd, 1)}</td><td>${g.sharpe ?? '–'}</td></tr>`).join('')}</tbody></table></div>
  <h2>Recent backtest trades</h2>
  <div class="tbl"><table class="sortable"><thead><tr><th class="l">Stock</th><th>Signal</th><th>Entry</th><th>Exit date</th><th>Entry ₹</th><th>Exit ₹</th><th>Sessions</th><th>P&amp;L %</th><th>Regime</th><th class="l">Exit reason</th></tr></thead><tbody>
    ${[...(B.recent_trades || [])].reverse().map(t => `<tr><td class="l sym">${esc(t.symbol)}</td><td>${esc(t.signal_date)}</td><td>${esc(t.entry_date)}</td><td>${esc(t.exit_date || '')}</td><td>${num(t.entry_price, 2)}</td><td>${num(t.exit_price, 2)}</td><td>${t.sessions}</td><td data-v="${t.pnl_pct}">${pct(t.pnl_pct, 2)}</td><td>${esc(t.regime)}</td><td class="l">${esc(t.exit_reason)}</td></tr>`).join('')}</tbody></table></div>`;
  const c = B.curve || [];
  if (c.length > 2) W.lineChart($('#bt-chart'), [{data: c.map(p => ({time: toT(p.d), value: p.s})), color: '#f5a524', last: true}, {data: c.map(p => ({time: toT(p.d), value: p.n})), color: '#8a9099', w: 1, last: true}], 260);
  W.makeSortable(el);
}

function core() {
  const C = V().core || {}, B = C.book || {}, s = B.summary || {}, R = C.rules || {}, el = $('#p-core');
  if (!C.book) { el.innerHTML = '<div class="empty">The core book starts with the next run.</div>'; return; }
  const cands = C.candidates || [], open = B.open || [], closed = [...(B.closed || [])].reverse(), pend = B.pending || [];
  const posT = (rows, isClosed) => `<div class="tbl"><table class="sortable"><thead><tr><th class="l">Stock</th><th>Bought</th><th>Entry</th><th>Qty</th><th>Capital</th><th>${isClosed ? 'Exit' : 'Now'}</th><th>P&amp;L</th><th>P&amp;L %</th>${isClosed ? '<th>Exit date</th><th class="l">Exit reason</th>' : '<th>Days</th><th class="l">Quality</th>'}</tr></thead><tbody>
    ${rows.map(p => `<tr class="click" onclick="WS.showStock('${esc(p.symbol)}')"><td class="l"><span class="sym">${esc(p.symbol)}</span><div class="c-name">${esc((p.name || '').slice(0, 26))}</div></td>
      <td>${esc(p.entry_date)}</td><td>${num(p.entry_price, 2)}</td><td>${p.qty}</td><td>${inr(p.capital)}</td><td>${num(isClosed ? p.exit_price : p.last_price, 2)}</td>
      <td data-v="${p.pnl}">${sinr(p.pnl)}</td><td data-v="${p.pnl_pct}">${pct(p.pnl_pct, 2)}</td>
      ${isClosed ? `<td>${esc(p.exit_date)}</td><td class="l">${esc(p.exit_reason)}</td>` : `<td>${p.days ?? 0}</td><td class="l ${p.fails ? 'neg' : 'mut'}">${esc(p.quality_note || 'intact')}${p.fails ? ` (${p.fails}/${R.CORE_FAIL_SESSIONS})` : ''}</td>`}</tr>`).join('')}</tbody></table></div>`;
  el.innerHTML = `<h2>Core quality book <span class="hint">Buffett gate · hold while the quality lasts · ₹${num(s.capital, 0)} notional, ${R.CORE_POSITIONS} equal-weight slots · since ${esc(s.since || '–')}</span></h2>
  <div class="grid g6">${k(inr(s.equity), 'Value', pct(s.return_pct, 2))}${k(sinr(s.unrealised), 'Unrealised', `${s.open} holdings`)}${k(sinr(s.realised), 'Realised', `${s.closed} sold`)}
    ${k(`${num(s.invested_pct, 0)}%`, 'Invested', `cash ${inr(s.cash)}`)}${k(`${num(s.max_dd, 1)}%`, 'Max drawdown', '')}${k(s.win_rate == null ? '–' : s.win_rate + '%', 'Win rate (sold)', '')}</div>
  <div class="card" style="margin-top:10px"><div class="kv">
    <span>Buy</span><span>Passes the quality gate (ROE ≥ ${num((R.CORE_MIN_ROE || 0) * 100, 0)}%, low debt, growing, ₹2,000 Cr+), above the 200-day average and not stretched. Bought at the next open.</span>
    <span>Hold</span><span>No price target and no time limit. Held as long as the quality holds.</span>
    <span>Sell</span><span>Quality fails on ${R.CORE_FAIL_SESSIONS} sessions in a row (guards against one bad data read)${R.CORE_MAX_DD ? `, or the safety net: ${num(R.CORE_MAX_DD * 100, 0)}% below the highest close since buying` : ''}. Executed at the next open.</span>
    <span>Backtest</span><span class="dim">Not possible honestly with free data: there is no point-in-time history of fundamentals, so this book is tracked forward only.</span></div></div>
  <div class="card" style="margin-top:10px"><div class="mut">Core book value (₹)</div><div class="chart" id="core-chart"></div></div>
  ${pend.length ? `<h2>Buying at next open</h2><div class="tbl"><table><thead><tr><th class="l">Stock</th><th>Signal date</th><th>Last close</th><th>Quality score</th></tr></thead><tbody>${pend.map(o => `<tr><td class="l sym">${esc(o.symbol)}</td><td>${esc(o.signal_date)}</td><td>${num(o.signal_close, 2)}</td><td>${num(o.qscore, 0)}</td></tr>`).join('')}</tbody></table></div>` : ''}
  <h2>Holdings <span class="hint">${open.length}</span></h2>${open.length ? posT(open, false) : '<div class="empty">No holdings yet.</div>'}
  <h2>Today's quality candidates <span class="hint">ranked by quality score + relative strength</span></h2>
  <div class="tbl"><table class="sortable"><thead><tr><th class="l">Stock</th><th>Quality</th><th>ROE</th><th>D/E</th><th>EPS growth</th><th>P/E</th><th>RS</th><th>Close</th><th class="l">AI note</th></tr></thead><tbody>
    ${cands.map(c => `<tr class="click" onclick="WS.showStock('${esc(c.symbol)}')"><td class="l"><span class="sym">${esc(c.symbol)}</span><div class="c-name">${esc((c.industry || '').slice(0, 24))}</div></td><td data-v="${c.qscore}">${num(c.qscore, 0)}</td>
      <td>${H.frac(c.roe, 0)}</td><td>${isNum(c.de) ? num(c.de / 100, 2) + 'x' : '–'}</td><td>${H.frac(c.eps_g, 0)}</td><td>${num(c.pe, 1)}</td><td>${c.rs}</td><td>${num(c.close, 2)}</td><td class="l mut">${esc(c.ai || '')}</td></tr>`).join('') || '<tr><td colspan="9" class="empty">None today.</td></tr>'}</tbody></table></div>
  <h2>Sold <span class="hint">${closed.length}</span></h2>${closed.length ? posT(closed, true) : '<div class="empty">Nothing sold yet.</div>'}`;
  const h = B.history || [];
  if (h.length >= 2) W.lineChart($('#core-chart'), [{data: h.map(p => ({time: toT(p.date), value: p.equity})), color: '#3ccf91', last: true}]);
  else $('#core-chart').innerHTML = '<div class="empty">The curve appears after 2+ sessions.</div>';
  W.makeSortable(el);
}

async function rot() {
  const L = V().rotation || {}, s = L.summary || {}, Rr = L.rules || {}, el = $('#p-rot');
  let B = null;
  try { B = await fetch('rotation.json?' + Date.now()).then(r => { if (!r.ok) throw 0; return r.json(); }); } catch (e) {}
  const st = B?.strategy || {}, nf = B?.nifty || {}, pre = B?.strategy_pretax || {};
  const beat = B && st.cagr > nf.cagr;
  const row = (l, a, b, fm) => `<tr><td class="l">${l}</td><td>${fm(a)}</td><td>${fm(b)}</td></tr>`;
  const next = L.pending, M = B?.mom30 || {};
  const vsM = !B ? '' : M.source ? `<div class="card" style="margin-top:10px"><b>vs the off-the-shelf fund (Nifty200 Momentum 30, via ${esc(M.source)}, from ${esc(M.from)}):</b>
    rotation ${pct(M.rotation, 1)} a year · Momentum 30 ${pct(M.mom30, 1)} · Nifty 50 ${pct(M.nifty, 1)} · worst fall ${pct(M.rotation_dd, 1)} vs ${pct(M.mom30_dd, 1)}.
    ${M.rotation > M.mom30 ? '<span class="pos">Rotation ahead of the fund on this window.</span>' : '<span class="neg">The fund did better on this window: buying it would have been simpler.</span>'}
    <span class="dim">Momentum 30 is the price index (an index fund also earns dividends, minus about 0.3-1% a year in fees) and is not taxed here, so treat this as indicative.</span></div>`
    : `<div class="note">${esc(M.note || 'Nifty200 Momentum 30 data unavailable this week.')}</div>`;
  el.innerHTML = `<h2>Momentum rotation <span class="hint">top ${Rr.ROT_N} Nifty 500 stocks by 6- and 12-month risk-adjusted strength · rebalanced monthly · fully invested · half in cash when the Nifty is below its 200-day average</span></h2>
  ${B ? `<div class="card note-card"><b>Backtest verdict (${esc(B.range[0])} → ${esc(B.range[1])}):</b> ${beat ? `<span class="pos">beat the Nifty 50 by ${num(st.cagr - nf.cagr, 1)} points a year after costs and tax</span>` : `<span class="neg">did not beat the Nifty 50 after costs and tax</span>`} · ${esc(B.variants_beating_nifty)} parameter variants beat it.
    <ul>${(B.caveats || []).map(c => `<li class="dim">${esc(c)}</li>`).join('')}</ul></div>
  <div class="grid g2" style="margin-top:10px">
    <div class="tbl"><table><thead><tr><th class="l"></th><th>Rotation</th><th>Nifty 50</th></tr></thead><tbody>
      ${row('Yearly return (after tax)', st.cagr, nf.cagr, x => pct(x, 1))}${row('Yearly return (before tax)', pre.cagr, nf.cagr, x => pct(x, 1))}
      ${row('Total return', st.total, nf.total, x => pct(x, 0))}${row('Worst fall', st.max_dd, nf.max_dd, x => pct(x, 1))}
      ${row('Volatility', st.vol, nf.vol, x => num(x, 1) + '%')}${row('Sharpe', st.sharpe, nf.sharpe, x => num(x, 2))}
      ${row('Beat Nifty over rolling 12 months', st.beat_12m_pct, null, x => x == null ? '–' : num(x, 0) + '% of the time')}
      ${row('Turnover a year', st.turnover, null, x => x == null ? '–' : num(x, 1) + 'x')}</tbody></table></div>
    <div class="card"><div class="mut">Growth, % (rotation after tax vs Nifty 50, weekly)</div><div class="chart" id="rot-chart"></div>
      <div class="legend"><span><i style="background:#3ccf91"></i>Rotation</span><span><i style="background:#8a9099"></i>Nifty 50</span>${M.source ? '<span><i style="background:#f5a524"></i>Momentum 30</span>' : ''}</div></div></div>
  ${vsM}
  <div class="grid g2" style="margin-top:0">
    <div><h2>Year by year</h2><div class="tbl"><table><thead><tr><th>Year</th><th>Rotation</th><th>Nifty 50</th><th>Momentum 30</th><th>Edge vs Nifty</th></tr></thead><tbody>
      ${[...(B.yearly || [])].reverse().map(y => `<tr><td>${y.year}</td><td>${pct(y.strategy, 1)}</td><td>${pct(y.nifty, 1)}</td><td>${M.yearly && isNum(M.yearly[y.year]) ? pct(M.yearly[y.year], 1) : '–'}</td><td>${pct(y.edge, 1)}</td></tr>`).join('')}</tbody></table></div>
      <h2>Consistency</h2><div class="tbl"><table><thead><tr><th class="l">Half</th><th>Rotation</th><th>Nifty 50</th></tr></thead><tbody>
      ${(B.halves || []).map(h => `<tr><td class="l">${esc(h.from)} → ${esc(h.to)}</td><td>${pct(h.strategy, 1)}</td><td>${pct(h.nifty, 1)}</td></tr>`).join('')}</tbody></table></div></div>
    <div><h2>Parameter sensitivity <span class="hint">after tax</span></h2><div class="tbl"><table><thead><tr><th class="l">Variant</th><th>Yearly</th><th>Worst fall</th><th>Turnover</th><th>Beats Nifty</th></tr></thead><tbody>
      ${(B.variants || []).map(v => `<tr><td class="l">${esc(v.params)}</td><td>${pct(v.cagr, 1)}</td><td>${pct(v.max_dd, 1)}</td><td>${num(v.turnover, 1)}x</td><td>${v.beats_nifty ? '<span class="pos">yes</span>' : '<span class="neg">no</span>'}</td></tr>`).join('')}</tbody></table></div>
      <h2>Tax paid in the backtest</h2><div class="tbl"><table><thead><tr><th>FY</th><th>Short-term gains</th><th>Long-term gains</th><th>Tax</th></tr></thead><tbody>
      ${(B.taxes || []).map(t => `<tr><td>${esc(t.fy)}</td><td>${sinr(t.stcg)}</td><td>${sinr(t.ltcg)}</td><td>${inr(t.tax)}</td></tr>`).join('')}</tbody></table></div></div></div>`
  : '<div class="empty">The rotation backtest runs with the weekly Backtest workflow (or start it from GitHub → Actions → Backtest).</div>'}
  <h2>Live paper book <span class="hint">₹${num(s.capital, 0)} fixed kitty · no top-ups · gains reinvested · since ${esc(s.since || '–')}</span></h2>
  ${L.summary ? `<div class="grid g6">${k(inr(s.equity), 'Value', pct(s.return_pct, 2))}${k(pct(s.nifty_pct, 2), 'Nifty 50 same period', '')}${k(pct(s.mom30_pct, 2), 'Momentum 30 same period', esc((L.mom30_source || '').slice(0, 40)))}
    ${k(`${s.holdings}`, 'Holdings', `${num(s.invested_pct, 0)}% invested`)}${k(inr(s.cash), 'Cash (earns 6.5%)', `realised ${sinr(L.realised)}`)}${k(`${num(s.max_dd, 1)}%`, 'Max drawdown', `${(L.ledger || []).length} orders filled`)}</div>
  ${next ? (() => { const o = next.orders || {}; const li = (a, f) => (a || []).map(f).join('') || '<li class="dim">none</li>';
    return `<div class="card" style="margin-top:10px;border-color:#3a3320"><div class="amb">Orders for the next open · signal ${esc(next.signal_date)} · ${num(next.invest * 100, 0)}% invested${next.bear ? ' (Nifty below its 200-day average)' : ''} · about ${inr(o.slot)} per stock</div>
    <div class="grid g3" style="margin-top:6px"><div><b class="neg">SELL</b><ul class="ord">${li(o.sell, x => `<li>${esc(x.symbol)} × ${x.qty}</li>`)}</ul>${(o.trim || []).length ? `<b class="amb">TRIM</b><ul class="ord">${li(o.trim, x => `<li>${esc(x.symbol)} × ${x.qty}</li>`)}</ul>` : ''}</div>
    <div><b class="pos">BUY</b><ul class="ord">${li(o.buy, x => `<li>${esc(x.symbol)} × ${x.qty} <span class="dim">≈ ${inr(x.amount)}</span></li>`)}</ul></div>
    <div><b>KEEP</b><ul class="ord">${li(o.keep, x => `<li>${esc(x)}</li>`)}</ul></div></div>
    <div class="dim" style="font-size:11px">Quantities are estimated at the signal-day close; the paper book fills at the next open and records the actual prices below.</div></div>`; })() : ''}
  ${riskPanel(L)}
  <div class="grid g2" style="margin-top:0"><div><h2>Holdings</h2><div class="tbl"><table class="sortable"><thead><tr><th class="l">Stock</th><th>Bought</th><th>Entry</th><th>Now</th><th>Value</th><th>P&amp;L %</th><th>Rank</th></tr></thead><tbody>
    ${(L.holdings || []).map(h => `<tr class="click" onclick="WS.showStock('${esc(h.symbol)}')"><td class="l"><span class="sym">${esc(h.symbol)}</span><div class="c-name">${esc((h.industry || '').slice(0, 22))}</div></td><td>${esc(h.entry_date)}</td><td>${num(h.entry_price, 2)}</td><td>${num(h.last, 2)}</td><td>${inr(h.value)}</td><td data-v="${h.pnl_pct}">${pct(h.pnl_pct, 2)}</td><td>${h.rank ?? '–'}</td></tr>`).join('') || '<tr><td colspan="7" class="empty">Buys at the next open.</td></tr>'}</tbody></table></div></div>
    <div><h2>Current ranking <span class="hint">top 40 by momentum score</span></h2><div class="tbl"><table class="sortable"><thead><tr><th>#</th><th class="l">Stock</th><th>Score</th><th>Close</th><th>Held</th></tr></thead><tbody>
    ${(L.ranking || []).slice(0, 40).map((r, i) => `<tr class="click" onclick="WS.showStock('${esc(r.symbol)}')"><td>${i + 1}</td><td class="l"><span class="sym">${esc(r.symbol)}</span><div class="c-name">${esc((r.industry || '').slice(0, 22))}</div></td><td data-v="${r.score}">${num(r.score, 2)}</td><td>${num(r.close, 2)}</td><td>${r.held ? '✓' : ''}</td></tr>`).join('')}</tbody></table></div></div></div>`
  : '<div class="empty">The live book starts with the next run.</div>'}
  <h2>Rebalance history <span class="hint">every monthly decision, newest first</span></h2>
  <div class="tbl"><table><thead><tr><th>Signal</th><th>Executed</th><th>Market</th><th>Invested</th><th class="l">Sold</th><th class="l">Bought</th><th>Holdings</th><th>Traded</th></tr></thead><tbody>
    ${(L.rebalances || []).map(x => `<tr><td>${esc(x.signal_date)}</td><td>${esc(x.executed)}</td><td>${x.bear ? '<span class="neg">below 200-DMA</span>' : '<span class="pos">above 200-DMA</span>'}</td><td>${num((x.invest || 0) * 100, 0)}%</td><td class="l">${esc((x.sold || []).join(', ') || '–')}</td><td class="l">${esc((x.bought || []).join(', ') || '–')}</td><td>${x.held}</td><td>${inr(x.turnover)}</td></tr>`).join('') || '<tr><td colspan="8" class="empty">The first rebalance executes at the next open.</td></tr>'}</tbody></table></div>
  <h2>Trade history <span class="hint">every buy and sell, actual fill price after slippage, charges included · kept permanently</span></h2>
  <div class="tbl"><table class="sortable"><thead><tr><th>Date</th><th>Side</th><th class="l">Stock</th><th>Qty</th><th>Price</th><th>Value</th><th>Charges</th><th>P&amp;L</th><th class="l">Reason</th><th>Signal</th></tr></thead><tbody>
    ${(L.ledger || []).map(x => `<tr class="click" onclick="WS.showStock('${esc(x.symbol)}')"><td>${esc(x.date)}</td><td><span class="${x.side === 'BUY' ? 'pos' : 'neg'}">${x.side}</span></td><td class="l sym">${esc(x.symbol)}</td><td>${x.qty}</td><td>${num(x.price, 2)}</td><td>${inr(x.value)}</td><td>${inr(x.costs)}</td><td data-v="${x.pnl ?? 0}">${x.pnl == null ? '–' : sinr(x.pnl)}</td><td class="l mut">${esc(x.reason)}</td><td>${esc(x.signal_date || '')}</td></tr>`).join('') || '<tr><td colspan="10" class="empty">No trades yet.</td></tr>'}</tbody></table></div>`;
  const c = B?.curve || [];
  const ser = [{data: c.map(p => ({time: toT(p.d), value: p.s})), color: '#3ccf91', last: true}, {data: c.map(p => ({time: toT(p.d), value: p.n})), color: '#8a9099', w: 1, last: true}];
  if (c.some(p => isNum(p.m))) ser.push({data: c.filter(p => isNum(p.m)).map(p => ({time: toT(p.d), value: p.m})), color: '#f5a524', w: 1, last: true});
  if (c.length > 2) W.lineChart($('#rot-chart'), ser, 260);
  W.makeSortable(el);
}

const RL = () => V().rotation || {};
const mon = d => { const x = new Date(d + 'T00:00:00'); return x.toLocaleDateString('en-IN', {day: 'numeric', month: 'short', year: 'numeric'}); };
function nextMonthLabel() { const n = new Date(); const x = new Date(n.getFullYear(), n.getMonth() + 1, 1); return x.toLocaleDateString('en-IN', {month: 'long', year: 'numeric'}); }

function kitty() {
  const L = RL(), s = L.summary || {}, h = L.history || [], hold = L.holdings || [], led = L.ledger || [];
  if (!L.summary) return '<div class="empty">The ₹5L rotation book starts with the next run.</div>';
  const cap = s.capital, val = s.equity, pnl = val - cap;
  const nifV = isNum(s.nifty_pct) ? cap * (1 + s.nifty_pct / 100) : null, momV = isNum(s.mom30_pct) ? cap * (1 + s.mom30_pct / 100) : null;
  const unreal = hold.reduce((a, x) => a + (x.pnl || 0), 0);
  const nx = L.pending, last = (L.rebalances || [])[0], o = nx?.orders || {};
  const action = nx ? `<b class="amb">Next open:</b> sell ${(o.sell || []).length}${(o.trim || []).length ? `, trim ${o.trim.length}` : ''}, buy ${(o.buy || []).length} (signal ${esc(nx.signal_date)})`
    : `<b>Next rebalance:</b> first trading day of ${nextMonthLabel()}`;
  const big = (v, l, sub = '', cls = '') => `<div class="kpi"><div class="v ${cls}">${v}</div><div class="l">${l}</div>${sub ? `<div class="s">${sub}</div>` : ''}</div>`;
  const vsTxt = (x, name) => x == null ? `<span class="dim">${name}: tracking starts with the next session</span>` :
    `${name} would be <b>${inr(x)}</b> <span class="${val >= x ? 'pos' : 'neg'}">(${val >= x ? 'you are ahead by ' : 'you trail by '}${inr(Math.abs(val - x))})</span>`;
  return `<div class="card kitty">
    <div class="c-top"><div><span class="amb" style="font-size:15px;letter-spacing:.05em">₹5 LAKH MOMENTUM ROTATION</span>
      <div class="mut" style="font-size:12px">Live paper book · started ${esc(s.since ? mon(s.since) : '–')} with ${inr(cap)} · no top-ups · gains reinvested · top 20 Nifty 500 stocks by 6/12-month momentum, checked monthly</div></div>
      <div style="text-align:right"><a class="lnk" onclick="location.hash='rot'">Full details, backtest and trade history →</a><br>
      <a class="lnk" onclick="window.WSR && WSR.scorecard()">⎙ Monthly scorecard (PDF, both books)</a><br>
      <a class="lnk" onclick="window.WSE && WSE.taxReport()">⎙ Tax summary by year (PDF)</a></div></div>
    <div class="grid g6 kgrid">
      ${big(inr(val), 'Portfolio value today', pct(s.return_pct, 2) + ' since start')}
      ${big(sinr(pnl), 'Total profit / loss', `realised ${sinr(L.realised || 0)} · open ${sinr(unreal)}`, pnl >= 0 ? 'pos' : 'neg')}
      ${big(`${s.holdings}`, 'Stocks held', `${num(s.invested_pct, 0)}% invested`)}
      ${big(inr(s.cash), 'Cash', 'earning ~6.5% in a liquid fund')}
      ${big(inr(L.charges || 0), 'Charges paid', `${led.length} orders · tax paid ${inr(L.taxes_paid || 0)}`)}
      ${big(`${num(s.max_dd, 1)}%`, 'Worst fall so far', '')}
    </div>
    <div class="row" style="margin-top:8px">${vsTxt(nifV, '₹5L in the Nifty 50')} &nbsp;·&nbsp; ${vsTxt(momV, 'in the Momentum 30 fund')}</div>
    <div class="row">${action}${last ? ` &nbsp;·&nbsp; <span class="dim">last rebalance ${esc(last.executed)}: sold ${last.sold.length}, bought ${last.bought.length}</span>` : ''}
      &nbsp;·&nbsp; ${nx?.bear ? '<span class="neg">Market switch: Nifty below 200-day average → 50% invested</span>' : '<span class="pos">Market switch: Nifty above 200-day average → fully invested</span>'}</div>
    ${h.length >= 2 ? '<div class="chart" id="kitty-chart" style="height:180px"></div><div class="legend"><span><i style="background:#3ccf91"></i>Rotation ₹</span><span><i style="background:#8a9099"></i>₹5L in Nifty 50</span></div>' : ''}
    <div class="tbl" style="margin-top:8px"><table class="sortable"><thead><tr><th class="l">Holding</th><th>Qty</th><th>Bought</th><th>Buy price</th><th>Now</th><th>Value</th><th>P&amp;L ₹</th><th>P&amp;L %</th><th>Rank</th></tr></thead><tbody>
      ${hold.map(x => `<tr class="click" onclick="WS.showStock('${esc(x.symbol)}')"><td class="l"><span class="sym">${esc(x.symbol)}</span><div class="c-name">${esc((x.industry || '').slice(0, 24))}</div></td><td>${x.qty}</td><td>${esc(x.entry_date)}</td><td>${num(x.entry_price, 2)}</td><td>${num(x.last, 2)}</td><td>${inr(x.value)}</td><td data-v="${x.pnl}">${sinr(x.pnl)}</td><td data-v="${x.pnl_pct}">${pct(x.pnl_pct, 2)}</td><td>${x.rank ?? '–'}</td></tr>`).join('')
        || `<tr><td colspan="9" class="empty">Nothing held yet. ${nx ? `The first ${(o.buy || []).length} buys fill at the next market open; the order list is on the Rotation tab.` : ''}</td></tr>`}
    </tbody></table></div></div>`;
}

function riskPanel(L) {
  const hold = L.holdings || [], s = L.summary || {};
  if (!hold.length) return '';
  const tot = hold.reduce((a, x) => a + (x.value || 0), 0) || 1, mix = {};
  hold.forEach(x => { const k = x.industry || 'Other'; mix[k] = (mix[k] || 0) + (x.value || 0) / tot; });
  const rows = Object.entries(mix).sort((a, b) => b[1] - a[1]);
  const big = [...hold].sort((a, b) => b.value - a.value)[0];
  const st = W.D().stocks || [], beta = hold.reduce((a, x) => { const b = (st.find(z => z.symbol === x.symbol) || {}).f?.beta; return isNum(b) ? a + b * x.value / tot : a; }, 0);
  const warn = rows[0][1] > 0.3 ? `<div class="neg" style="margin-top:6px">⚠ ${esc(rows[0][0])} is ${num(rows[0][1] * 100, 0)}% of the book: one bad sector week would hurt.</div>` : '';
  return `<div class="card" style="margin-top:10px"><div class="mut">Risk view</div>
    <div class="grid g3" style="margin-top:6px">
      <div><div class="mut" style="font-size:11px">Biggest holding</div><b>${esc(big.symbol)}</b> ${num(big.value / tot * 100, 1)}% of stocks</div>
      <div><div class="mut" style="font-size:11px">Swings vs the market (beta)</div><b>${beta ? num(beta, 2) + 'x' : '–'}</b> ${beta > 1.2 ? '<span class="amb">more volatile than the Nifty</span>' : beta ? '<span class="dim">about market-like or calmer</span>' : ''}</div>
      <div><div class="mut" style="font-size:11px">Worst fall so far · cash</div><b>${num(s.max_dd, 1)}%</b> · ${inr(s.cash)}</div></div>
    <div style="margin-top:8px">${rows.map(([k, v]) => `<div style="display:flex;align-items:center;gap:8px;margin:2px 0"><span style="width:200px" class="mut">${esc(k.slice(0, 28))}</span><div style="flex:1;height:8px;background:var(--line);border-radius:4px;overflow:hidden"><i style="display:block;height:100%;width:${v * 100}%;background:${v > 0.3 ? '#ff5d5d' : '#5aa9ff'}"></i></div><span style="width:44px;text-align:right">${num(v * 100, 0)}%</span></div>`).join('')}</div>${warn}</div>`;
}

function kittyChart() {
  const L = RL(), h = (L.history || []).filter(x => isNum(x.equity));
  const el = document.getElementById('kitty-chart');
  if (!el || h.length < 2) return;
  const n0 = h.find(x => isNum(x.nifty))?.nifty, cap = L.summary?.capital || 500000;
  const ser = [{data: h.map(x => ({time: toT(x.date), value: x.equity})), color: '#3ccf91', last: true}];
  if (n0) ser.push({data: h.filter(x => isNum(x.nifty)).map(x => ({time: toT(x.date), value: Math.round(cap * x.nifty / n0)})), color: '#8a9099', w: 1, last: true});
  W.lineChart(el, ser, 180);
}

function rankTable(n) {
  const L = RL(), rk = (L.ranking || []).slice(0, n || 12);
  return `<h2>Strongest stocks right now <span class="hint">rotation ranking · ${L.eligible || '–'} eligible · held = in the ₹5L book</span></h2>
    <div class="tbl"><table><thead><tr><th>#</th><th class="l">Stock</th><th>Momentum score</th><th>Close</th><th>Held</th></tr></thead><tbody>
    ${rk.map((r, i) => `<tr class="click" onclick="WS.showStock('${esc(r.symbol)}')"><td>${i + 1}</td><td class="l"><span class="sym">${esc(r.symbol)}</span><div class="c-name">${esc((r.industry || '').slice(0, 26))}</div></td><td>${num(r.score, 2)}</td><td>${num(r.close, 2)}</td><td>${r.held ? '<span class="pos">✓</span>' : ''}</td></tr>`).join('') || '<tr><td colspan="5" class="empty">Ranking appears after the next run.</td></tr>'}
    </tbody></table></div>`;
}

function rotStatus(sym) {
  const L = RL(), h = (L.holdings || []).find(x => x.symbol === sym), i = (L.ranking || []).findIndex(x => x.symbol === sym);
  const lh = (V().longterm?.holdings || []).some(x => x.symbol === sym) ? ' <span class="tag t-buy">In long-term book</span>' : '';
  if (h) return `<span class="tag t-buy">In ₹5L rotation · rank ${h.rank ?? '–'}</span>` + lh;
  if (lh) return lh;
  if (L.pending && (L.pending.targets || []).includes(sym)) return '<span class="tag t-watch">Buying at next open</span>';
  return i >= 0 ? `<span class="tag t-core">Momentum rank ${i + 1}</span>` : '<span class="tag t-core">Not in the rotation</span>';
}

function lt() {
  const L = V().longterm || {}, s = L.summary || {}, R = L.rules || {}, el = $('#p-lt');
  if (!L.summary) { el.innerHTML = '<div class="empty">The ₹5L long-term book starts with the next run.</div>'; return; }
  const cap = s.capital, val = s.equity, pnl = val - cap, hold = L.holdings || [], led = L.ledger || [];
  const unreal = hold.reduce((a, x) => a + (x.pnl || 0), 0);
  const nifV = isNum(s.nifty_pct) ? cap * (1 + s.nifty_pct / 100) : null;
  const fr = x => isNum(x) ? num(x * 100, 0) + '%' : '–', x1 = x => isNum(x) ? num(x, 1) : '–';
  const nx = L.pending, o = nx?.orders || {};
  const big = (v, l, sub = '', cls = '') => `<div class="kpi"><div class="v ${cls}">${v}</div><div class="l">${l}</div>${sub ? `<div class="s">${sub}</div>` : ''}</div>`;
  const q = new Date(); const nm = [1, 4, 7, 10].map(m => new Date(q.getFullYear() + (m <= q.getMonth() + 1 ? 1 : 0), m - 1, 1)).sort((a, b) => a - b)[0];
  el.innerHTML = `<div class="card kitty">
    <div class="c-top"><div><span class="amb" style="font-size:15px;letter-spacing:.05em">₹5 LAKH LONG-TERM BOOK</span>
      <div class="mut" style="font-size:12px">Great businesses bought cheap, held for years · started ${esc(s.since ? mon(s.since) : '–')} with ${inr(cap)} · no top-ups · ${R.slots} slots of ${inr(cap / R.slots)} · winners are never trimmed</div></div>
      <div style="text-align:right"><a class="lnk" onclick="window.WSR && WSR.scorecard()">⎙ Monthly scorecard (PDF)</a><br>
      <a class="lnk" onclick="window.WSE && WSE.taxReport()">⎙ Tax summary by year (PDF)</a></div></div>
    <div class="grid g6 kgrid">
      ${big(inr(val), 'Portfolio value today', pct(s.return_pct, 2) + ' since start')}
      ${big(sinr(pnl), 'Total profit / loss', `realised ${sinr(L.realised || 0)} · open ${sinr(unreal)}`, pnl >= 0 ? 'pos' : 'neg')}
      ${big(`${s.holdings} / ${R.slots}`, 'Businesses held', `${num(s.invested_pct, 0)}% invested`)}
      ${big(inr(s.cash), 'Cash', 'earning ~6.5% until a slot fills')}
      ${big(inr(L.charges || 0), 'Charges paid', `${led.length} orders · tax paid ${inr(L.taxes_paid || 0)}`)}
      ${big(`${num(s.max_dd, 1)}%`, 'Worst fall so far', '')}
    </div>
    <div class="row" style="margin-top:8px">${nifV == null ? '<span class="dim">₹5L in the Nifty 50: tracking starts with the next session</span>' : `₹5L in the Nifty 50 would be <b>${inr(nifV)}</b> <span class="${val >= nifV ? 'pos' : 'neg'}">(${val >= nifV ? 'ahead by ' : 'behind by '}${inr(Math.abs(val - nifV))})</span>`}
      &nbsp;·&nbsp; ${nx ? `<b class="amb">Next open:</b> sell ${(o.sell || []).length}, buy ${(o.buy || []).length} (signal ${esc(nx.signal_date)})` : `<b>Next review:</b> ${nm.toLocaleDateString('en-IN', {month: 'long', year: 'numeric'})} (empty slots fill only at quarterly reviews)`}</div>
    ${(L.history || []).length >= 2 ? '<div class="chart" id="lt-chart" style="height:180px"></div><div class="legend"><span><i style="background:#3ccf91"></i>Long-term book ₹</span><span><i style="background:#8a9099"></i>₹5L in Nifty 50</span></div>' : ''}
  </div>
  ${nx ? `<div class="card" style="margin-top:10px;border-color:#3a3320"><div class="amb">Orders for the next open · signal ${esc(nx.signal_date)} · about ${inr(cap / R.slots)} per new stock</div>
    <div class="grid g2" style="margin-top:6px"><div><b class="neg">SELL</b><ul class="ord">${(o.sell || []).map(x => `<li>${esc(x.symbol)} <span class="dim">${esc(x.why)}</span></li>`).join('') || '<li class="dim">none</li>'}</ul></div>
    <div><b class="pos">BUY</b><ul class="ord">${(o.buy || []).map(x => `<li>${esc(x.symbol)} <span class="dim">${esc(x.why)}</span></li>`).join('') || '<li class="dim">none</li>'}</ul></div></div></div>` : ''}
  ${riskPanel(L)}
  <h2>Holdings <span class="hint">sold only if the business weakens, gets wildly expensive, or falls ${fr(R.stop)} below cost</span></h2>
  <div class="tbl"><table class="sortable"><thead><tr><th class="l">Business</th><th>Qty</th><th>Bought</th><th>Buy price</th><th>Now</th><th>Value</th><th>P&amp;L ₹</th><th>P&amp;L %</th><th>P/E</th><th>ROE</th><th class="l">Verdict</th><th class="l">Thesis</th></tr></thead><tbody>
    ${hold.map(x => `<tr class="click" onclick="WS.showStock('${esc(x.symbol)}')"><td class="l"><span class="sym">${esc(x.symbol)}</span><div class="c-name">${esc((x.name || x.industry || '').slice(0, 28))}</div></td><td>${x.qty}</td><td>${esc(x.entry_date)}</td><td>${num(x.entry_price, 2)}</td><td>${num(x.last, 2)}</td><td>${inr(x.value)}</td><td data-v="${x.pnl}">${sinr(x.pnl)}</td><td data-v="${x.pnl_pct}">${pct(x.pnl_pct, 2)}</td><td>${x1(x.pe)}</td><td>${fr(x.roe)}</td><td class="l">${window.WSV ? WSV.badge(W.bySym(x.symbol)?.verdict) + ' ' + WSV.change(W.bySym(x.symbol)?.verdict) : ''}</td><td class="l ${x.status === 'AMBER' ? 'amb' : x.status === 'RED' || x.strikes ? 'neg' : 'mut'}"><span class="tag ${x.status === 'GREEN' ? 't-buy' : x.status === 'RED' ? 't-avoid' : 't-watch'}">${esc(x.status || 'AMBER')}</span> ${esc(x.note)}${x.strikes ? ` (${x.strikes}/${R.fail_sessions})` : ''}<div class="dim" style="font-size:10px">fundamentals ${esc(x.fund_asof || 'undated')}</div></td></tr>`).join('')
      || `<tr><td colspan="12" class="empty">Nothing held yet.${nx ? ' The first buys fill at the next market open.' : ''}</td></tr>`}</tbody></table></div>
  <h2>Shortlist: great businesses that are cheap today <span class="hint">${L.eligible} pass · ranked by quality 50% + cheapness 35% + promoter holding 15%</span></h2>
  <div class="tbl"><table class="sortable"><thead><tr><th>#</th><th class="l">Business</th><th>Score</th><th>P/E</th><th>Sector P/E</th><th>PEG</th><th>ROE</th><th>Debt/eq</th><th>Profit growth</th><th>Margin</th><th>Promoter</th><th>Mcap ₹ Cr</th><th>Held</th></tr></thead><tbody>
    ${(L.candidates || []).map((c, i) => `<tr class="click" onclick="WS.showStock('${esc(c.symbol)}')"><td>${i + 1}</td><td class="l"><span class="sym">${esc(c.symbol)}</span><div class="c-name">${esc((c.name || '').slice(0, 28))}</div></td><td data-v="${c.score}">${num(c.score, 0)}</td><td>${x1(c.pe)}</td><td>${x1(c.sector_pe)}</td><td>${isNum(c.peg) ? num(c.peg, 2) : '–'}</td><td>${fr(c.roe)}</td><td>${isNum(c.de) ? num(c.de / 100, 2) + 'x' : '–'}</td><td>${fr(c.eg)}</td><td>${fr(c.pm)}</td><td>${fr(c.promoter)}</td><td data-v="${c.mcap || 0}">${isNum(c.mcap) ? num(c.mcap / 1e7, 0) : '–'}</td><td>${hold.some(h => h.symbol === c.symbol) ? '<span class="pos">✓</span>' : ''}</td></tr>`).join('') || '<tr><td colspan="13" class="empty">Nothing passes the screen today.</td></tr>'}</tbody></table></div>
  <div class="card note-card" style="margin-top:10px"><b>Rules</b><ul>
    <li><b>Great business:</b> ROE ≥ ${fr(R.min_roe)} (banks ≥ 14%), debt ≤ ${num(R.max_de, 1)}x equity, profits growing ≥ 10% (or sales ≥ 12%), margin ≥ 8%, market cap ≥ ₹${num(R.min_mcap_cr, 0)} Cr.</li>
    <li><b>Cheap:</b> P/E ≤ ${R.max_pe} and either at or below the sector's median P/E, or PEG ≤ 1. Not more than 15% under its 200-day average (no falling knives). Skips cyclicals (metals, mining, oil &amp; gas, power, shipping), where a low P/E usually means peak earnings, and state-run banks/insurers. At most 2 per industry. AI news red flags are excluded.</li>
    <li><b>Buying:</b> empty slots fill on the first run and then only at the quarterly review (first trading day of Jan, Apr, Jul, Oct), at the next open, with all charges.</li>
    <li><b>Selling:</b> quality broken on ${R.fail_sessions} sessions in a row (ROE &lt; 12%, debt &gt; 1x, profits down &gt; 15%); P/E above max(60, 2.5× sector) on ${R.fail_sessions} sessions = take profit; or ${fr(R.stop)} below cost. No price targets, no time limit.</li>
    <li class="dim">No backtest: free data only has today's fundamentals, so a back-test would cheat by using future knowledge. This book is judged on its live record. Research tool, not investment advice.</li></ul></div>
  <h2>Trade history <span class="hint">every buy and sell, actual fill after slippage, charges included · kept permanently</span></h2>
  <div class="tbl"><table class="sortable"><thead><tr><th>Date</th><th>Side</th><th class="l">Stock</th><th>Qty</th><th>Price</th><th>Value</th><th>Charges</th><th>P&amp;L</th><th class="l">Reason</th></tr></thead><tbody>
    ${led.map(x => `<tr class="click" onclick="WS.showStock('${esc(x.symbol)}')"><td>${esc(x.date)}</td><td><span class="${x.side === 'BUY' ? 'pos' : 'neg'}">${x.side}</span></td><td class="l sym">${esc(x.symbol)}</td><td>${x.qty}</td><td>${num(x.price, 2)}</td><td>${inr(x.value)}</td><td>${inr(x.costs)}</td><td data-v="${x.pnl ?? 0}">${x.pnl == null ? '–' : sinr(x.pnl)}</td><td class="l mut">${esc(x.reason)}</td></tr>`).join('') || '<tr><td colspan="9" class="empty">No trades yet.</td></tr>'}</tbody></table></div>`;
  const h = (L.history || []).filter(x => isNum(x.equity)), n0 = h.find(x => isNum(x.nifty))?.nifty;
  if (h.length >= 2) {
    const ser = [{data: h.map(x => ({time: toT(x.date), value: x.equity})), color: '#3ccf91', last: true}];
    if (n0) ser.push({data: h.filter(x => isNum(x.nifty)).map(x => ({time: toT(x.date), value: Math.round(cap * x.nifty / n0)})), color: '#8a9099', w: 1, last: true});
    W.lineChart($('#lt-chart'), ser, 180);
  }
  W.makeSortable(el);
}

function detail(sym) {
  const L = RL(), hp = (L.holdings || []).find(p => p.symbol === sym);
  const r = W.D().stocks?.find(s => s.symbol === sym) || {}, f = r.f || {}, dq = r.dq;
  let h = '';
  if (hp) h += `<div class="card" style="border-color:#3a3320"><div class="amb">In the ₹5L rotation book</div><div class="kv"><span>Bought</span><span>${hp.qty} @ ${num(hp.entry_price, 2)} on ${esc(hp.entry_date)}</span>
    <span>Value</span><span>${inr(hp.value)}</span><span>P&amp;L</span><span>${sinr(hp.pnl)} ${pct(hp.pnl_pct, 2)}</span><span>Momentum rank</span><span>${hp.rank ?? '–'} (sold if it drops below 40 at a monthly check)</span></div></div>`;
  const na = '<span class="dim">not in free data</span>';
  h += `<div class="card"><div class="mut">Stock research</div><div class="kv"><span>Fundamental quality</span><span>${r.gate ? '<span class="pos">passes gate</span>' : '<span class="dim">fails gate</span>'}</span>
    <span>Sales growth (yoy)</span><span>${H.frac(f.rev_g, 1)}</span><span>Profit growth (yoy)</span><span>${H.frac(f.eps_g, 1)}</span><span>Quarterly growth trend</span><span>${na}</span>
    <span>ROE</span><span>${H.frac(f.roe, 1)}</span><span>Debt / equity</span><span>${isNum(f.de) ? num(f.de / 100, 2) + 'x' : '–'}</span><span>Promoter holding</span><span>${H.frac(f.promoter, 1)}</span>
    <span>Pledged shares</span><span>${na}</span><span>Market cap</span><span>${H.cr(f.mcap)}</span>
    <span>Data</span><span>${dq ? `${esc(dq.status)} · last candle ${esc(dq.last_bar)}${dq.note ? ' · ' + esc(dq.note) : ''}` : '–'} · Yahoo Finance</span></div></div>`;
  return h;
}
function plan(sym) {
  const hp = (RL().holdings || []).find(p => p.symbol === sym);
  return hp ? {entry: hp.entry_price} : null;
}
window.WSX = {rot, lt, mom, book, bt, core, strip, kitty, kittyChart, rankTable, rotStatus, detail, plan};
})();
