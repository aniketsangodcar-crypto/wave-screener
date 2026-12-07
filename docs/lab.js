/* Wave Screener — Strategy Lab tab, Risk & Quality tab, and the stock page's indicators + research verdict.
   Read-only views over docs/lab.json, docs/lab/*.json and docs/intel.json. Nothing here changes either book. */
(() => {
const W = window.WS, {esc, num, pct, inr, sinr, isNum} = W.h;
const $ = (s, el = document) => el.querySelector(s);
const getJ = u => fetch(u + '?' + Date.now()).then(r => r.ok ? r.json() : null).catch(() => null);
const pill = s => `<span class="pill p-${(s || '').toLowerCase()}">${esc(s)}</span>`;
const f2 = (x, d = 2) => isNum(x) ? num(x, d) : '<span class="dim">–</span>';
const fx = x => isNum(x) ? num(x / 100, 2) + 'x' : '<span class="dim">n/a</span>';
const fp = (x, d = 1) => isNum(x) ? num(x * 100, d) + '%' : '<span class="dim">n/a</span>';
const COL = {s: '#f5a524', nifty50_tr: '#8a9099', nifty500_tr: '#5aa9ff', mom30: '#c084fc'};
const NAME = {s: 'Control (production)', nifty50_tr: 'Nifty 50 +TR', nifty500_tr: 'Nifty 500 +TR', mom30: 'Nifty200 Momentum 30'};
const VCOL = ['#3ccf91', '#ff5d5d', '#f5d24a', '#e879f9'];

/* ================================================================ STRATEGY LAB */
const LAB = {sel: new Set(), d: null};
function metricRow(label, o) {
  return `<tr><td class="l">${label}</td><td>${pct(o.cagr, 2)}</td><td>${pct(o.max_dd, 1)}</td><td>${f2(o.sharpe)}</td><td>${f2(o.sortino)}</td><td>${f2(o.calmar)}</td><td>${pct(o.total, 0)}</td></tr>`;
}
function heat(monthly) {
  const yrs = Object.keys(monthly || {}).sort();
  const c = v => { if (!isNum(v)) return ''; const a = Math.min(Math.abs(v) / 10, 1); return `background:${v >= 0 ? `rgba(60,207,145,${.1 + a * .55})` : `rgba(255,93,93,${.1 + a * .55})`}`; };
  return `<table class="heatm"><thead><tr><th class="l">Year</th>${'JFMAMJJASOND'.split('').map(m => `<th>${m}</th>`).join('')}</tr></thead><tbody>
    ${yrs.map(y => `<tr><td class="l">${y}</td>${monthly[y].map(v => `<td style="${c(v)}">${isNum(v) ? num(v, 1) : ''}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
}
function bars(rows, key, lab, fmt) {
  const mx = Math.max(1, ...rows.map(r => Math.abs(r[key] || 0)));
  return rows.map(r => `<div class="hb"><span class="hb-l" title="${esc(r[lab])}">${esc(r[lab])}</span><span class="hb-b"><i class="${r[key] >= 0 ? 'up' : 'dn'}" style="width:${Math.abs(r[key] || 0) / mx * 100}%"></i></span><span class="hb-v">${fmt(r[key])}</span></div>`).join('');
}
function drawLab() {
  const d = LAB.d, c = d.control, el = $('#lab-eq');
  if (!el || !window.LightweightCharts) return;
  el.innerHTML = '';
  const line = key => c.curve.filter(p => isNum(p[key])).map(p => ({time: p.d, value: p[key]}));
  const series = ['s', 'nifty50_tr', 'nifty500_tr', 'mom30'].filter(k => c.curve.some(p => isNum(p[k]))).map(k => ({data: line(k), color: COL[k], w: k === 's' ? 2 : 1, last: k === 's'}));
  [...LAB.sel].slice(0, 4).forEach((id, i) => { const v = d.variants.find(x => x.id === id); if (v) series.push({data: v.curve.map((y, j) => ({time: d.variant_dates[j], value: y})).filter(p => p.time), color: VCOL[i], w: 1}); });
  W.lineChart(el, series, 300);
  $('#lab-eq-leg').innerHTML = ['s', 'nifty50_tr', 'nifty500_tr', 'mom30'].filter(k => c.curve.some(p => isNum(p[k]))).map(k => `<span><i style="background:${COL[k]}"></i>${NAME[k]}</span>`).join('')
    + [...LAB.sel].slice(0, 4).map((id, i) => `<span><i style="background:${VCOL[i]}"></i>${esc((d.variants.find(x => x.id === id) || {}).name)}</span>`).join('');
  const dd = $('#lab-dd'); dd.innerHTML = '';
  W.lineChart(dd, [{data: c.curve.map((p, i) => ({time: p.d, value: c.drawdown[i]})), color: '#ff5d5d', w: 1}], 140);
  const rl = $('#lab-roll'); rl.innerHTML = '';
  const r12 = c.rolling12 || [];
  W.lineChart(rl, [{data: r12.map(x => ({time: x.d + '-28', value: x.s})), color: '#f5a524'}, {data: r12.filter(x => isNum(x.b)).map(x => ({time: x.d + '-28', value: x.b})), color: '#8a9099', w: 1}], 160);
}
async function lab() {
  const el = $('#p-lab');
  el.innerHTML = '<div class="empty">Loading the Strategy Lab…</div>';
  const d = await getJ('lab.json');
  LAB.d = d;
  if (!d) { el.innerHTML = `<div class="empty">No research results yet. They are produced by the <b>Strategy Lab</b> workflow (Actions → Strategy Lab → Run workflow), which runs every Sunday.</div>`; return; }
  const c = d.control, B = d.benchmarks || {}, wf = d.walk_forward, cp = d.control_params || {};
  const best = d.variants.filter(v => v.family !== 'Stress').sort((a, b) => (b.sharpe ?? -9) - (a.sharpe ?? -9))[0];
  el.innerHTML = `
  <div class="term-bar"><span>STRATEGY LAB</span><span>data to <b>${esc(d.data_cutoff)}</b></span><span>${esc(d.range[0])} → ${esc(d.range[1])}</span><span>${d.universe} stocks</span><span>code ${esc(d.code_version)}</span><span>generated ${esc(d.generated_at)}</span></div>
  <div class="card note">Research only. The production books keep running their current rules; nothing here changes them. <b>Control</b> = the live rotation's exact rules (top ${cp.n}, keep while rank ≤ ${cp.retain}, ${cp.lookbacks.join(' + ')}-month volatility-adjusted momentum, 200-DMA filter, monthly, ${Math.round(cp.bear_invest * 100)}% invested when the Nifty is below its 200-DMA).</div>
  <h2>Control vs benchmarks <span class="hint">after costs and tax · Sharpe/Sortino over the 6.5% cash rate</span></h2>
  <div class="tbl"><table><thead><tr><th class="l"></th><th>CAGR</th><th>Max DD</th><th>Sharpe</th><th>Sortino</th><th>Calmar</th><th>Total</th></tr></thead><tbody>
    ${metricRow('<b class="amb">Control (production rules)</b>', c)}
    ${B.nifty50_tr ? metricRow('Nifty 50 +TR proxy', B.nifty50_tr) : ''}${B.nifty500_tr ? metricRow('Nifty 500 +TR proxy', B.nifty500_tr) : ''}
    ${B.mom30 ? metricRow(`Nifty200 Momentum 30 <span class="dim">(${esc(B.mom30_source || '')})</span>`, B.mom30) : '<tr><td class="l dim" colspan="7">Nifty200 Momentum 30: no free source responded</td></tr>'}
  </tbody></table></div>
  <div class="grid g6 lab-kpi">
    ${[['Trades', c.trades, 0], ['Win rate', c.win_rate, 1, '%'], ['Profit factor', c.profit_factor, 2], ['Avg hold', c.avg_hold_days, 0, ' d'], ['Turnover', c.turnover, 2, 'x/yr'], ['Cost drag', c.cost_drag_pct_yr, 2, '%/yr'],
       ['Avg win', c.avg_win_pct, 1, '%'], ['Avg loss', c.avg_loss_pct, 1, '%'], ['Invested', c.invested_pct, 0, '%'], ['Volatility', c.vol, 1, '%'], ['Bias-stressed CAGR', c.bias_stressed_cagr, 2, '%'], ['Years', c.years, 1]]
      .map(([l, v, dg, u]) => `<div class="card kpi"><div class="v">${isNum(v) ? num(v, dg) + (u || '') : '–'}</div><div class="l">${l}</div></div>`).join('')}
  </div>
  <h2>Equity curve <span class="hint">% gain from the start · tick variants in the table to overlay up to 4</span></h2>
  <div class="card"><div id="lab-eq" class="chart-lg"></div><div class="legend" id="lab-eq-leg"></div></div>
  <div class="grid g2" style="margin-top:10px">
    <div class="card"><div class="mut">Drawdown (control)</div><div id="lab-dd"></div></div>
    <div class="card"><div class="mut">Rolling 12-month return <span class="dim">· control vs Nifty 50 +TR</span></div><div id="lab-roll"></div></div>
  </div>
  <h2>Variants <span class="hint">one change from the control each · click a header to sort · Δ = CAGR minus control</span></h2>
  <div class="tbl"><table class="sortable lab-var"><thead><tr><th></th><th class="l">Family</th><th class="l">Variant</th><th>CAGR</th><th>Δ</th><th>Max DD</th><th>Sharpe</th><th>Sortino</th><th>Calmar</th><th>PF</th><th>Win %</th><th>Avg win</th><th>Avg loss</th><th>Trades</th><th>Hold d</th><th>Turn.</th><th>Cost %/yr</th><th title="Removes best 5% of trades, 2%/yr of holdings exit at -50%">Bias-stressed</th></tr></thead><tbody>
    <tr class="ctrl"><td></td><td class="l">—</td><td class="l"><b class="amb">Control</b></td><td>${pct(c.cagr, 2)}</td><td>0.00</td><td>${pct(c.max_dd, 1)}</td><td>${f2(c.sharpe)}</td><td>${f2(c.sortino)}</td><td>${f2(c.calmar)}</td><td>${f2(c.profit_factor)}</td><td>${f2(c.win_rate, 1)}</td><td>${f2(c.avg_win_pct, 1)}</td><td>${f2(c.avg_loss_pct, 1)}</td><td>${c.trades}</td><td>${f2(c.avg_hold_days, 0)}</td><td>${f2(c.turnover)}</td><td>${f2(c.cost_drag_pct_yr)}</td><td>${pct(c.bias_stressed_cagr, 2)}</td></tr>
    ${d.variants.map(v => `<tr><td><input type="checkbox" data-id="${v.id}"></td><td class="l">${esc(v.family)}</td><td class="l" title="${esc(JSON.stringify(v.params))}">${esc(v.name)}</td><td>${pct(v.cagr, 2)}</td><td data-v="${v.vs_control_cagr}">${pct(v.vs_control_cagr, 2)}</td><td>${pct(v.max_dd, 1)}</td><td>${f2(v.sharpe)}</td><td>${f2(v.sortino)}</td><td>${f2(v.calmar)}</td><td>${f2(v.profit_factor)}</td><td>${f2(v.win_rate, 1)}</td><td>${f2(v.avg_win_pct, 1)}</td><td>${f2(v.avg_loss_pct, 1)}</td><td>${v.trades}</td><td>${f2(v.avg_hold_days, 0)}</td><td>${f2(v.turnover)}</td><td>${f2(v.cost_drag_pct_yr)}</td><td>${pct(v.bias_stressed_cagr, 2)}</td></tr>`).join('')}
  </tbody></table></div>
  <div class="card note" style="margin-top:8px">Best in-sample Sharpe: <b>${esc(best?.name || '–')}</b>. In-sample winners are usually luck; the walk-forward test below is the honest check.</div>
  <h2>Walk-forward (out-of-sample) <span class="hint">each year: pick the best trailing-${wf?.train_years || 3}-year Sharpe, trade it for 12 months</span></h2>
  ${wf ? `<div class="card ${(wf.oos.cagr || 0) > (wf.control_same_period.cagr || 0) ? '' : 'note'}"><b>${esc(wf.verdict)}.</b>
    Out-of-sample CAGR ${pct(wf.oos.cagr, 2)} (max DD ${pct(wf.oos.max_dd, 1)}) vs control ${pct(wf.control_same_period.cagr, 2)} (max DD ${pct(wf.control_same_period.max_dd, 1)}) over the same ${num(wf.oos.years, 1)} years.
    The control was picked ${wf.control_picked} of ${wf.n_windows} times.</div>
    <div class="tbl" style="margin-top:8px"><table><thead><tr><th class="l">From</th><th class="l">To</th><th class="l">Picked</th><th>Its return</th><th>Control</th></tr></thead><tbody>
    ${wf.windows.map(w => `<tr><td class="l">${esc(w.from)}</td><td class="l">${esc(w.to)}</td><td class="l">${esc(w.picked)}</td><td>${pct(w.oos_return, 1)}</td><td>${pct(w.control_return, 1)}</td></tr>`).join('')}</tbody></table></div>`
    : '<div class="empty">Not enough history for a walk-forward test.</div>'}
  <div class="grid g2" style="margin-top:4px">
    <div><h2>Bull / bear / sideways <span class="hint">avg monthly return by Nifty regime at month start</span></h2>
      <div class="tbl"><table><thead><tr><th class="l">Regime</th><th>Months</th><th>Control</th><th>Nifty 50 +TR</th><th>Up months</th></tr></thead><tbody>
      ${['bull', 'sideways', 'bear'].filter(k => c.regimes[k]).map(k => `<tr><td class="l">${k}</td><td>${c.regimes[k].months}</td><td>${pct(c.regimes[k].avg_month_pct, 2)}</td><td>${pct(c.regimes[k].bench_avg_month_pct, 2)}</td><td>${f2(c.regimes[k].hit_rate, 0)}%</td></tr>`).join('')}</tbody></table></div>
      <h2>In-sample halves</h2>
      <div class="tbl"><table><thead><tr><th class="l">Period</th><th>Control CAGR</th><th>Nifty 50 +TR</th></tr></thead><tbody>${(d.halves || []).map(h => `<tr><td class="l">${esc(h.from)} → ${esc(h.to)}</td><td>${pct(h.control, 2)}</td><td>${pct(h.nifty50_tr, 2)}</td></tr>`).join('')}</tbody></table></div></div>
    <div><h2>Sector attribution <span class="hint">control · realised + open P&amp;L, ₹</span></h2><div class="card">${bars(c.sectors || [], 'pnl', 'industry', x => sinr(x))}</div></div>
  </div>
  <h2>Monthly returns <span class="hint">control, %</span></h2><div class="tbl">${heat(c.monthly)}</div>
  <h2>Calendar years <span class="hint">control vs Nifty 50 +TR</span></h2>
  <div class="tbl"><table><thead><tr><th class="l">Year</th><th>Control</th><th>Nifty 50 +TR</th><th>Edge</th></tr></thead><tbody>${(c.yearly || []).map(y => `<tr><td class="l">${y.year}</td><td>${pct(y.s, 1)}</td><td>${pct(y.b, 1)}</td><td>${pct(isNum(y.b) ? y.s - y.b : null, 1)}</td></tr>`).join('')}</tbody></table></div>
  <h2>Quality + value screen (today) <span class="hint">industry-specific rules on current fundamentals · cannot be backtested on free data</span></h2>
  <div class="tbl"><table class="sortable"><thead><tr><th class="l">Stock</th><th class="l">Type</th><th>P/E</th><th>Sector P/E</th><th>Momentum rank</th><th class="l">Rules passed</th><th class="l">Data as of</th></tr></thead><tbody>
  ${(d.quality_screen || []).map(r => `<tr><td class="l"><a onclick="WS.showStock('${esc(r.symbol)}')" style="cursor:pointer"><b>${esc(r.symbol)}</b></a> <span class="dim">${esc((r.name || '').slice(0, 26))}</span></td><td class="l">${esc(r.kind)}</td><td>${f2(r.pe, 1)}</td><td>${f2(r.sector_pe, 1)}</td><td>${r.momentum_rank ?? '<span class="dim">not ranked</span>'}</td><td class="l dim">${esc(r.rules.join(' · '))}</td><td class="l">${esc(r.as_of || 'n/a')}</td></tr>`).join('') || '<tr><td colspan="7" class="dim">No stock passes every rule for its industry with complete data.</td></tr>'}
  </tbody></table></div>
  <div class="card note" style="margin-top:6px">Rules: banks ROE ≥ 14%, P/B ≤ 3, profit growth ≥ 10% · NBFC/financial ROE ≥ 15%, P/B ≤ 4, growth ≥ 12% · IT ROE ≥ 20%, operating margin ≥ 15%, debt ≤ 0.2x · manufacturing ROE ≥ 15%, debt ≤ 0.5x, free cash flow &gt; 0, net margin ≥ 8% · others ROE ≥ 15%, debt ≤ 0.8x, margin ≥ 6%. All also need P/E at or below the sector median. A missing number never passes.</div>
  <h2>Custom experiment <span class="hint">reproducible: saved with its parameters, data cutoff and code version</span></h2>
  <div class="card"><div class="expf">
    ${[['n', 'Holdings', cp.n], ['retain', 'Keep while rank ≤', cp.retain], ['min_turnover', 'Min turnover ₹ cr', cp.min_turnover], ['bear_invest', 'Bear: share invested (0–1)', cp.bear_invest], ['extra_slip', 'Extra slippage / side', 0]]
      .map(([k, l, v]) => `<label>${l}<input data-k="${k}" type="number" step="any" value="${v}"></label>`).join('')}
    <label>Lookbacks (months)<input data-k="lookbacks" value="${cp.lookbacks.join(',')}"></label>
    ${[['rebalance', 'Rebalance', ['M', 'Q']], ['trend', 'Trend filter', ['sma200', 'stack', 'none']], ['regime', 'Regime index', ['n50', 'n500', 'none']], ['weighting', 'Weights', ['equal', 'invvol']]]
      .map(([k, l, o]) => `<label>${l}<select data-k="${k}">${o.map(x => `<option${x === cp[k] ? ' selected' : ''}>${x}</option>`).join('')}</select></label>`).join('')}
    <label class="cb"><input data-k="vol_adjust" type="checkbox" ${cp.vol_adjust ? 'checked' : ''}> Volatility-adjusted</label>
    <label class="cb"><input data-k="skip_month" type="checkbox"> Skip latest month</label>
    <label class="cb"><input data-k="rs_bench" type="checkbox"> Relative to Nifty 500</label>
  </div>
  <div style="margin-top:8px">Parameters <code id="exp-json"></code> <button class="rpt" id="exp-copy">Copy</button></div>
  <div class="dim" style="margin-top:6px">To run: GitHub → Actions → <b>Strategy Lab</b> → Run workflow → paste the parameters (and a name) → Run. The result appears below in about 10 minutes. Only settings that differ from the control are sent.</div></div>
  <div id="exp-list" style="margin-top:10px"></div>
  <h2>Caveats</h2><div class="card"><ul class="caveats">${(d.caveats || []).map(x => `<li>${esc(x)}</li>`).join('')}</ul></div>`;
  W.makeSortable(el);
  el.querySelectorAll('.lab-var input[type=checkbox]').forEach(cb => cb.onchange = () => { cb.checked ? LAB.sel.add(cb.dataset.id) : LAB.sel.delete(cb.dataset.id);
    if (LAB.sel.size > 4) { cb.checked = false; LAB.sel.delete(cb.dataset.id); } drawLab(); });
  const exp = () => { const o = {};
    el.querySelectorAll('.expf [data-k]').forEach(i => { const k = i.dataset.k; let v = i.type === 'checkbox' ? i.checked : i.value;
      if (k === 'rs_bench') v = v ? 'n500' : null; else if (k === 'lookbacks') v = String(v).split(',').map(x => parseInt(x)).filter(x => x > 0);
      else if (i.type === 'number') v = parseFloat(v);
      const base = k === 'extra_slip' ? 0 : cp[k];
      if (JSON.stringify(v) !== JSON.stringify(base) && !(v === null && !base)) o[k] = v; });
    $('#exp-json').textContent = JSON.stringify(o); };
  el.querySelectorAll('.expf [data-k]').forEach(i => i.oninput = i.onchange = exp); exp();
  $('#exp-copy').onclick = () => navigator.clipboard?.writeText($('#exp-json').textContent);
  drawLab();
  const idx = await getJ('lab/index.json');
  $('#exp-list').innerHTML = idx && idx.length ? `<div class="tbl"><table><thead><tr><th class="l">Experiment</th><th class="l">Parameters</th><th class="l">Data to</th><th>CAGR</th><th>Control</th><th>Max DD</th><th>Sharpe</th></tr></thead><tbody>
    ${idx.slice().reverse().map(x => `<tr><td class="l"><b>${esc(x.name)}</b> <span class="dim">${esc(x.id)}</span></td><td class="l dim">${esc(JSON.stringify(x.params))}</td><td class="l">${esc(x.data_cutoff)}</td><td>${pct(x.cagr, 2)}</td><td>${pct(x.control_cagr, 2)}</td><td>${pct(x.max_dd, 1)}</td><td>${f2(x.sharpe)}</td></tr>`).join('')}</tbody></table></div>`
    : '<div class="dim">No custom experiments yet.</div>';
}

/* ================================================================ RISK & QUALITY */
async function risk() {
  const el = $('#p-risk');
  el.innerHTML = '<div class="empty">Loading…</div>';
  const d = await getJ('intel.json');
  if (!d) { el.innerHTML = '<div class="empty">Portfolio intelligence appears after the next scan.</div>'; return; }
  const c = d.combined, r = d.risk || {}, bk = d.books || {};
  const bn = {rotation: 'Rotation', longterm: 'Long term'};
  el.innerHTML = `
  <div class="term-bar"><span>RISK &amp; QUALITY</span><span>both ₹5L books combined</span><span>session ${esc(d.session)}</span><span>built ${esc(d.generated_at)}</span>
    <span>${pill('RED')} ${d.counts.RED} ${pill('AMBER')} ${d.counts.AMBER} ${pill('GREEN')} ${d.counts.GREEN}</span></div>
  <div class="grid g6 lab-kpi">
    ${[['Total value', inr(c.equity), `capital ${inr(c.capital)}`], ['Return', pct(c.return_pct, 2), `since ${esc(c.since || '–')}`], ['Invested (cost)', inr(c.invested_cost), `cash ${inr(c.cash)}`],
       ['Unrealised P&amp;L', sinr(c.unrealised), `net if sold today ${sinr(c.net_if_sold)}`], ['Realised P&amp;L', sinr(c.realised), ''], ['Max drawdown (actual)', pct(c.max_dd_actual_pct, 2), 'combined books'],
       ['Beta vs Nifty', f2(r.beta), '1-year, today\'s weights'], ['Volatility', isNum(r.vol_pct) ? num(r.vol_pct, 1) + '%' : '–', 'annualised, ex-ante'], ['Avg correlation', f2(r.avg_corr), 'between holdings'],
       ['Backcast max DD', pct(r.backcast_max_dd_pct, 1), 'hypothetical, last year'], ['Shared stocks', d.shared_stocks.length, esc(d.shared_stocks.join(', ') || 'none')], ['Shared industries', d.shared_industries.length, 'held by both books']]
      .map(([l, v, s]) => `<div class="card kpi"><div class="v">${v}</div><div class="l">${l}</div><div class="s">${s}</div></div>`).join('')}
  </div>
  <div class="tbl" style="margin-top:10px"><table><thead><tr><th class="l">Book</th><th>Value + cash</th><th>Return</th><th>Holdings value</th><th>Cash</th><th>Unrealised</th><th>Realised</th><th>Interest earned</th><th class="l">Ledger check</th></tr></thead><tbody>
    ${Object.entries(bk).map(([k, b]) => `<tr><td class="l">${bn[k] || k}</td><td>${inr(b.equity)}</td><td>${pct(b.return_pct, 2)}</td><td>${inr(b.value)}</td><td>${inr(b.cash)}</td><td>${sinr(b.unrealised)}</td><td>${sinr(b.realised)}</td><td>${inr(b.interest)}</td>
      <td class="l">${b.integrity ? (b.integrity.errors.length ? `<span class="neg">✗ ${esc(b.integrity.errors[0])}</span>` : `<span class="pos">✓ reconciles</span> <span class="dim">${esc(b.integrity.checked_at)}</span>`) : '<span class="dim">checked from next run</span>'}</td></tr>`).join('')}</tbody></table></div>
  <div class="grid g2">
    <div><h2>Industry concentration <span class="hint">% of combined value · ◆ = both books</span></h2><div class="card">${bars(d.industry.slice(0, 14).map(x => ({...x, industry: (x.books.length > 1 ? '◆ ' : '') + x.industry})), 'pct', 'industry', x => num(x, 1) + '%')}</div>
      <h2>Largest positions</h2><div class="card">${bars(d.stocks.slice(0, 10), 'pct', 'symbol', x => num(x, 1) + '%')}</div></div>
    <div><h2>Risk contribution <span class="hint">share of portfolio volatility vs share of money</span></h2>
      <div class="tbl"><table><thead><tr><th class="l">Stock</th><th>Weight</th><th>Risk share</th></tr></thead><tbody>${(r.risk_contrib || []).map(x => `<tr><td class="l">${esc(x.symbol)}</td><td>${num(x.weight_pct, 1)}%</td><td class="${x.risk_pct > 1.5 * x.weight_pct ? 'amb' : ''}">${num(x.risk_pct, 1)}%</td></tr>`).join('')}</tbody></table></div>
      <h2>Most correlated pairs</h2><div class="tbl"><table><tbody>${(r.top_pairs || []).map(p => `<tr><td class="l">${esc(p.a)} · ${esc(p.b)}</td><td>${num(p.corr, 2)}</td></tr>`).join('')}</tbody></table></div>
      <div class="dim" style="margin-top:6px">${esc(r.note || '')}${(r.missing_history || []).length ? ' · not enough history: ' + esc(r.missing_history.join(', ')) : ''}</div></div>
  </div>
  <h2>Early warnings <span class="hint">rule-based · every warning names its source and data date · RED first</span></h2>
  <div class="warns">${d.holdings.map(h => `<div class="card warn w-${h.status.toLowerCase()}"><div class="c-top"><div>${pill(h.status)} <a onclick="WS.showStock('${esc(h.symbol)}')" style="cursor:pointer"><b>${esc(h.symbol)}</b></a> <span class="dim">${esc(bn[h.book])} · ${esc(h.industry || '')}</span></div>
      <div>${inr(h.value)} ${pct(h.pnl_pct, 1)}${h.rank ? ` <span class="dim">· rank ${h.rank}</span>` : ''}</div></div>
      ${h.warnings.length ? `<ul class="wl">${h.warnings.map(w => `<li><b class="${w.level === 'RED' ? 'neg' : 'amb'}">${w.level}</b> ${esc(w.text)} <span class="dim">— ${esc(w.source)}${w.as_of && !String(w.source).includes(w.as_of) ? ' · ' + esc(w.as_of) : ''}</span></li>`).join('')}</ul>` : '<div class="dim" style="margin-top:4px">No warnings: rules, prices and fundamentals all current.</div>'}</div>`).join('')}</div>
  <h2>Financial quality monitor <span class="hint">latest fundamentals with their fetch date · trend from yearly results + recorded snapshots</span></h2>
  <div class="tbl"><table class="sortable"><thead><tr><th class="l">Stock</th><th>ROE</th><th>ROCE</th><th>Debt/eq</th><th>Op. margin</th><th>Net margin</th><th>Rev. growth</th><th>Profit growth</th><th>Free cash flow</th><th>Promoter</th><th>Pledged</th><th class="l">Cash vs profit</th><th class="l">Trend</th><th class="l">As of</th></tr></thead><tbody>
    ${d.holdings.map(h => { const q = h.quality || {}; return `<tr><td class="l"><b>${esc(h.symbol)}</b></td><td>${fp(q.roe)}</td><td>${isNum(q.roce) ? num(q.roce, 1) + '%' : '<span class="dim">n/a</span>'}</td><td>${fx(q.de)}</td><td>${fp(q.opm)}</td><td>${fp(q.npm)}</td><td>${fp(q.rg)}</td><td>${fp(q.eg)}</td>
      <td>${isNum(q.fcf) ? '₹' + Math.round(q.fcf / 1e7).toLocaleString('en-IN') + ' Cr' : '<span class="dim">n/a</span>'}</td><td>${fp(q.promoter)}</td><td class="dim" title="${esc(q.pledge_note)}">n/a</td>
      <td class="l ${String(q.cash_vs_profit || '').startsWith('red') ? 'neg' : String(q.cash_vs_profit || '').startsWith('amber') ? 'amb' : 'dim'}">${esc((q.cash_vs_profit || 'n/a').replace(/^\w+: /, ''))}</td>
      <td class="l ${q.trend === 'deteriorating' ? 'neg' : q.trend === 'improving' ? 'pos' : 'dim'}" title="${esc((q.trend_why || []).join('; '))}">${esc(q.trend)}</td><td class="l ${q.stale ? 'amb' : ''}">${esc(q.as_of || 'never')}</td></tr>`; }).join('')}
  </tbody></table></div>
  <div class="card note" style="margin-top:8px"><ul class="caveats">${d.notes.map(n => `<li>${esc(n)}</li>`).join('')}</ul></div>`;
  W.makeSortable(el);
}

/* ================================================================ STOCK PAGE: indicators + verdict */
const ema = (a, n) => { const k = 2 / (n + 1), o = []; let p = null; a.forEach((v, i) => { p = p == null ? v : v * k + p * (1 - k); o.push(i >= n - 1 ? p : null); }); return o; };
const smaL = (a, n) => { if (a.length < n) return null; let s = 0; for (let i = a.length - n; i < a.length; i++) s += a[i]; return s / n; };
function rsi(c, n = 14) {
  if (c.length <= n) return null; let g = 0, l = 0;
  for (let i = 1; i <= n; i++) { const d = c[i] - c[i - 1]; d > 0 ? g += d : l -= d; }
  g /= n; l /= n;
  for (let i = n + 1; i < c.length; i++) { const d = c[i] - c[i - 1]; g = (g * (n - 1) + Math.max(d, 0)) / n; l = (l * (n - 1) + Math.max(-d, 0)) / n; }
  return l === 0 ? 100 : 100 - 100 / (1 + g / l);
}
function adx(h, l, c, n = 14) {
  if (c.length < 2 * n + 1) return null;
  let tr = 0, pd = 0, md = 0; const dx = [];
  for (let i = 1; i < c.length; i++) {
    const t = Math.max(h[i] - l[i], Math.abs(h[i] - c[i - 1]), Math.abs(l[i] - c[i - 1]));
    const up = h[i] - h[i - 1], dn = l[i - 1] - l[i];
    const p = up > dn && up > 0 ? up : 0, m = dn > up && dn > 0 ? dn : 0;
    if (i <= n) { tr += t; pd += p; md += m; if (i < n) continue; }
    else { tr = tr - tr / n + t; pd = pd - pd / n + p; md = md - md / n + m; }
    const pdi = 100 * pd / tr, mdi = 100 * md / tr; dx.push({dx: pdi + mdi ? 100 * Math.abs(pdi - mdi) / (pdi + mdi) : 0, pdi, mdi});
  }
  if (dx.length < n) return null;
  let a = dx.slice(0, n).reduce((s, x) => s + x.dx, 0) / n;
  for (let i = n; i < dx.length; i++) a = (a * (n - 1) + dx[i].dx) / n;
  const last = dx[dx.length - 1]; return {adx: a, pdi: last.pdi, mdi: last.mdi};
}
function indicators(s) {
  const c = s.c.filter(isNum), h = s.h, l = s.l;
  if (c.length < 60) return null;
  const e12 = ema(c, 12), e26 = ema(c, 26), macd = c.map((_, i) => e12[i] != null && e26[i] != null ? e12[i] - e26[i] : null).filter(x => x != null);
  const sig = ema(macd, 9), m = macd[macd.length - 1], sg = sig[sig.length - 1];
  const r = []; for (let i = Math.max(1, c.length - 252); i < c.length; i++) r.push(Math.log(c[i] / c[i - 1]));
  const sd = Math.sqrt(r.reduce((a, x) => a + x * x, 0) / r.length - (r.reduce((a, x) => a + x, 0) / r.length) ** 2) * Math.sqrt(252) * 100;
  const hi = Math.max(...c.slice(-252)), px = c[c.length - 1];
  let peak = c[Math.max(0, c.length - 252)], mdd = 0; c.slice(-252).forEach(v => { peak = Math.max(peak, v); mdd = Math.min(mdd, v / peak - 1); });
  return {px, d20: smaL(c, 20), d50: smaL(c, 50), d100: smaL(c, 100), d200: smaL(c, 200), rsi: rsi(c), macd: m, macd_sig: sg, macd_hist: m != null && sg != null ? m - sg : null,
          adx: adx(h, l, s.c), vol: sd, off_hi: (px / hi - 1) * 100, mdd1y: mdd * 100, n: c.length, last: s.t[s.t.length - 1]};
}
function verdict(r, I) {
  const f = r.f || {}, t = r.t || {}, why = [], warn = [];
  let pts = 0, used = 0;
  const asofDays = isNum(f.asof) ? (Date.now() / 1000 - f.asof) / 86400 : null;
  const add = (cond, p, txt) => { used++; if (cond) { pts += p; (p > 0 ? why : warn).push(txt); } };
  if (!I || !isNum(I.d200)) return {label: 'INSUFFICIENT DATA', cls: 'dim', why: [], warn: ['under 200 sessions of price history: no verdict from incomplete data'], asofDays};
  add(I.px > I.d50 && I.d50 > I.d200, 2, 'uptrend: price above the 50-DMA, which is above the 200-DMA');
  add(I.px < I.d200, -2, 'below the 200-day average (long-term downtrend)');
  add(I.adx && I.adx.adx >= 25 && I.adx.pdi > I.adx.mdi, 1, `strong trend (ADX ${num(I.adx?.adx, 0)}) in the up direction`);
  add(I.macd_hist > 0, 1, 'MACD above its signal line (momentum improving)');
  add(I.rsi > 75, -1, `RSI ${num(I.rsi, 0)}: stretched, pullbacks are common from here`);
  add(I.rsi < 35, -1, `RSI ${num(I.rsi, 0)}: weak momentum`);
  const freshF = asofDays != null && asofDays <= 10;
  if (freshF) {
    add(isNum(f.roe) && f.roe >= 0.15, 1, `good returns on capital (ROE ${num(f.roe * 100, 0)}%)`);
    add(isNum(f.roe) && f.roe < 0.10, -1, `low ROE (${num(f.roe * 100, 0)}%)`);
    add(isNum(f.de) && f.de > 150 && !/bank|financ/i.test(r.industry || ''), -1, `high debt (${num(f.de / 100, 1)}x equity)`);
    add(isNum(f.pe) && isNum(f.sector_pe) && f.pe > 0 && f.pe <= f.sector_pe, 1, `P/E ${num(f.pe, 0)} at or below the sector's ${num(f.sector_pe, 0)}`);
    add(isNum(f.pe) && isNum(f.sector_pe) && f.pe > 2 * f.sector_pe, -1, `expensive: P/E ${num(f.pe, 0)} vs sector ${num(f.sector_pe, 0)}`);
    add(isNum(f.eps_g) && f.eps_g < -0.15, -1, `profits down ${num(-f.eps_g * 100, 0)}%`);
  } else warn.push(`fundamentals ${asofDays == null ? 'have no date' : num(asofDays, 0) + ' days old'}: valuation and quality left out of the verdict`);
  add(I.vol > 55, -1, `very volatile (${num(I.vol, 0)}% a year)`);
  add(I.off_hi > -8 && I.px > I.d50, 1, I.off_hi > -0.5 ? 'at its 52-week high' : `within ${num(Math.abs(I.off_hi), 0)}% of its 52-week high`);
  const label = pts >= 5 ? 'STRONG' : pts >= 2 ? 'FAVOURABLE' : pts >= -1 ? 'NEUTRAL' : pts >= -3 ? 'CAUTION' : 'WEAK';
  const cls = {STRONG: 'pos', FAVOURABLE: 'pos', NEUTRAL: 'dim', CAUTION: 'amb', WEAK: 'neg'}[label];
  return {label, cls, pts, why, warn, asofDays};
}
async function stockExtra(sym, r) {
  const el = document.getElementById('d-ind');
  if (!el) return;
  const h = await W.loadHist(sym), s = W.merged(sym, h);
  const I = s ? indicators(s) : null, v = verdict(r, I);
  if (!document.getElementById('d-ind')) return;
  const kv = rows => `<div class="kv">${rows.map(([a, b]) => `<span>${a}</span><span>${b}</span>`).join('')}</div>`;
  const vs = (x) => isNum(x) && I ? `${num(x, 1)} ${I.px >= x ? '<span class="pos">above</span>' : '<span class="neg">below</span>'}` : '<span class="dim">n/a</span>';
  el.innerHTML = `<div class="mut">Research verdict <span class="dim">· rules over price, trend, valuation and quality · not a trade instruction</span></div>
    <div class="verdict ${v.cls}">${v.label}</div>
    ${v.why.length ? `<ul class="checks">${v.why.map(x => `<li><span class="pos">+</span> ${esc(x)}</li>`).join('')}</ul>` : ''}
    ${v.warn.length ? `<ul class="checks">${v.warn.map(x => `<li><span class="neg">−</span> ${esc(x)}</li>`).join('')}</ul>` : ''}
    ${I ? kv([['20 / 50 DMA', `${vs(I.d20)} · ${vs(I.d50)}`], ['100 / 200 DMA', `${vs(I.d100)} · ${vs(I.d200)}`], ['RSI (14)', f2(I.rsi, 0)],
      ['MACD (12,26,9)', `${f2(I.macd, 2)} vs ${f2(I.macd_sig, 2)} ${I.macd_hist > 0 ? '<span class="pos">bullish</span>' : '<span class="neg">bearish</span>'}`],
      ['ADX (14)', I.adx ? `${num(I.adx.adx, 0)} <span class="dim">+DI ${num(I.adx.pdi, 0)} / −DI ${num(I.adx.mdi, 0)}</span>` : 'n/a'],
      ['Volatility (1y)', num(I.vol, 1) + '%'], ['From 52-week high', pct(I.off_hi, 1)], ['Worst fall (1y)', pct(I.mdd1y, 1)]]) : ''}
    <div class="dim" style="margin-top:6px;font-size:11px">${I ? `${I.n} sessions of prices` : 'price history unavailable'} · fundamentals ${v.asofDays == null ? 'undated' : 'fetched ' + num(v.asofDays, 0) + ' days ago'} · Yahoo Finance</div>`;
}

if (window.WSX) Object.assign(WSX, {lab, risk});
window.WSL = {stockExtra, indicators, verdict};
})();
