/* Wave Screener — one verdict per stock (Phase 5 UI, 20 Dec 2026).
   Everything here READS the verdict computed in Python (core/confluence.py). The page never computes its own call. */
(function () {
  const W = () => window.WS, h = () => window.WS.h;
  const ORDER = ['BUY', 'ACCUMULATE', 'CORE-HOLD', 'WATCH', 'EXTENDED-WAIT', 'AVOID', 'INSUFFICIENT DATA'];
  const CLS = {'BUY': 'v-buy', 'ACCUMULATE': 'v-acc', 'CORE-HOLD': 'v-core', 'WATCH': 'v-watch', 'EXTENDED-WAIT': 'v-ext', 'AVOID': 'v-avoid', 'INSUFFICIENT DATA': 'v-na'};
  const PILLARS = ['Quality', 'Valuation', 'Trend', 'Structure', 'Catalyst'];
  const ACTIONABLE = new Set(['BUY', 'ACCUMULATE', 'CORE-HOLD']);
  const rank = v => { const i = ORDER.indexOf(v); return i < 0 ? 99 : i; };
  const vOf = r => (r && r.verdict) || null;
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const isNum = x => typeof x === 'number' && isFinite(x);
  const n = (x, d = 1) => isNum(x) ? x.toLocaleString('en-IN', {minimumFractionDigits: d, maximumFractionDigits: d}) : '–';

  function badge(v, big) {
    const s = (v && v.verdict) || v || 'INSUFFICIENT DATA';
    return `<span class="vbadge ${CLS[s] || 'v-na'}${big ? ' big' : ''}">${esc(s)}</span>`;
  }
  function dots(v) {
    if (!v || !v.dots) return '';
    return `<span class="vdots" title="${PILLARS.map((p, i) => `${p} ${v.dots[i] > 0 ? '+' : ''}${v.dots[i]}`).join(' · ')}">${v.dots.map((x, i) =>
      `<i class="d${x > 0 ? 'p' : x < 0 ? 'n' : 'z'}${Math.abs(x) === 2 ? '2' : ''}" aria-label="${PILLARS[i]} ${x}"></i>`).join('')}</span>`;
  }
  function change(v) {
    const c = v && v.change;
    if (!c) return '';
    return `<span class="vchg ${c.dir === 'up' ? 'pos' : 'neg'}" title="was ${esc(c.from)} at the previous session">${c.dir === 'up' ? '▲' : '▼'} ${esc(c.from)}</span>`;
  }
  function scoreBar(r) {
    const s = r.m && r.m.score;
    if (!isNum(s)) return '<span class="dim" title="' + esc(r.unscored_reason || 'not scored') + '">–</span>';
    return `<span class="sbar" title="momentum score ${n(s, 0)}/100"><span style="width:${Math.max(3, s)}%"></span></span><span class="sbar-n">${n(s, 0)}</span>`;
  }
  function cell(r) {
    const v = vOf(r);
    if (!v) return '<span class="dim">–</span>';
    return `<div class="vcell">${badge(v)} ${dots(v)} ${change(v)}<div class="vwhy">${esc(v.reason || '')}</div></div>`;
  }

  /* ---------------- freshness strip: always visible ---------------- */
  function strip() {
    const D = W().D(), m = D.verdict_meta || {}, fr = D.freshness || {};
    const today = (m.session_date || fr.expected_session || '');
    const stale = fr.block_buy || (fr.status && fr.status !== 'fresh');
    const daysBetween = (a, b) => (!a || !b) ? null : Math.round((new Date(b) - new Date(a)) / 864e5);
    const labLag = daysBetween(m.lab_data_to, today), fundLag = daysBetween(m.fundamentals_date, today);
    const item = (label, val, cls, title) => `<span class="fs-i ${cls || ''}" title="${esc(title || '')}"><b>${label}</b> ${esc(val || '–')}</span>`;
    const html = `<div class="fstrip ${stale ? 'red' : (labLag > 4 || fundLag > 10) ? 'amber' : ''}" role="status">
      ${item('Session', today, stale ? 'red' : '', stale ? fr.message : 'prices from this trading session')}
      ${item('Built', (m.built_at || D.run_at || '').replace('T', ' ').slice(0, 16), '')}
      ${item('Fundamentals', m.fundamentals_date, fundLag > 10 ? 'amber' : '', 'newest Yahoo fundamentals fetch; each stock shows its own date')}
      ${item('Strategy Lab', m.lab_data_to, labLag > 4 ? 'amber' : '', 'last date in the Strategy Lab backtest data')}
      ${stale ? `<span class="fs-msg">⚠ ${esc(fr.message || 'Prices are not from the latest session')}: BUY and ACCUMULATE are blocked</span>` : ''}</div>`;
    const host = document.getElementById('fstrip');
    if (host) host.innerHTML = html;
  }

  /* ---------------- my portfolio, pinned ---------------- */
  const PK = 'ws_pins';
  const pins = () => { try { return JSON.parse(localStorage.getItem(PK) || '[]'); } catch (e) { return []; } };
  const savePins = p => { try { localStorage.setItem(PK, JSON.stringify(p)); } catch (e) {} };
  function myRows() {
    const D = W().D(), held = (D.holdings || []).map(x => x.symbol);
    const out = [];
    held.forEach(s => out.push({s, tag: 'held'}));
    pins().forEach(s => { if (!held.includes(s)) out.push({s, tag: 'planned'}); });
    return out;
  }
  function portfolio(hostId) {
    const host = document.getElementById(hostId);
    if (!host) return;
    const rows = myRows();
    const body = rows.map(({s, tag}) => {
      const r = W().bySym(s), v = vOf(r), p = v && v.plan;
      return `<div class="pin-row click" onclick="WS.showStock('${esc(s)}')">
        <div class="pin-sym"><span class="sym">${esc(s)}</span><span class="tag ${tag === 'held' ? 't-buy' : 't-watch'}">${tag}</span></div>
        <div>${v ? badge(v) + ' ' + change(v) + ' ' + dots(v) : '<span class="dim">not in today\'s data</span>'}</div>
        <div class="pin-px">${r ? n(r.t.close, 2) : ''}</div>
        <div class="pin-plan dim">${p ? `entry ${n(p.entry, 2)} · stop ${n(p.stop, 2)} · T1 ${n(p.target1, 2)}` : (v ? esc((v.caps || [])[0] || v.reason || '') : '')}</div>
        ${tag === 'planned' ? `<button class="rpt pin-x" onclick="event.stopPropagation();WSV.unpin('${esc(s)}')" title="remove">✕</button>` : '<span></span>'}
      </div>`;
    }).join('');
    host.innerHTML = `<h2>My portfolio <span class="hint">holdings + planned buys · verdict and change since the previous session</span></h2>
      <div class="card pins">${body || '<div class="dim">Nothing pinned yet. Open any stock and press ☆ Plan to buy.</div>'}
      <div class="pin-add"><input id="${hostId}-in" placeholder="Add a planned buy (NSE symbol)" maxlength="20"><button class="rpt" onclick="WSV.pinFrom('${hostId}-in')">+ Add</button></div></div>`;
  }
  function pin(s) { s = String(s || '').trim().toUpperCase(); if (!s) return; const p = pins(); if (!p.includes(s)) { p.push(s); savePins(p); } refreshPins(); }
  function unpin(s) { savePins(pins().filter(x => x !== s)); refreshPins(); }
  function pinFrom(id) { const el = document.getElementById(id); if (el) pin(el.value); }
  function refreshPins() { ['pins-ov', 'pins-st'].forEach(portfolio); const b = document.getElementById('pinbtn'); if (b) b.textContent = pins().includes(b.dataset.s) ? '★ Planned' : '☆ Plan to buy'; }

  /* ---------------- stock detail card ---------------- */
  let DETAIL = null, DETAIL_P = null;               // verdict_detail.json, fetched once when a stock is first opened
  function loadDetail() {
    if (DETAIL) return Promise.resolve(DETAIL);
    DETAIL_P = DETAIL_P || fetch('verdict_detail.json?' + Date.now()).then(x => x.ok ? x.json() : {}).catch(() => ({})).then(j => (DETAIL = j));
    return DETAIL_P;
  }
  function detail(r, full) {
    if (!full) {                                     // render the light version now, upgrade when the detail file lands
      loadDetail().then(dt => {
        const d = dt[r.symbol], host = document.querySelector('.vcard');
        if (!d || !host || host.dataset.s !== r.symbol) return;
        host.outerHTML = detail({...r, verdict: {...r.verdict, ...d}}, true);
        drawWave(r.symbol, {...r, verdict: {...r.verdict, ...d}});
      });
    }
    const v = vOf(r);
    if (!v) return `<div class="card"><div class="mut">Verdict</div><div class="dim">No verdict in this build.</div></div>`;
    const p = v.plan, pil = v.pillars || {}, val = v.valuation || {}, fair = val.fair || {}, st = val.street || {};
    const pr = (k, label) => { const x = pil[k] || {}; return `<div class="pil"><span class="pil-n">${label}</span><span class="pil-s s${x.score > 0 ? 'p' : x.score < 0 ? 'n' : 'z'}">${x.score > 0 ? '+' : ''}${x.score ?? '–'}</span><span class="pil-w">${esc(x.why || '')}</span></div>`; };
    const gate = (r.gate_status === 'pass') ? ['<li><span class="pos">✓</span> passes the quality gate</li>'] :
      (r.gate_fails || []).map(x => `<li><span class="${/^insufficient/.test(x) ? 'amb' : 'neg'}">${/^insufficient/.test(x) ? '?' : '✗'}</span> ${esc(x)}</li>`);
    const flags = [...(v.caps || []).map(c => `<li><span class="neg">⛔</span> ${esc(c)}</li>`),
      ...Object.entries(r.unverified || {}).map(([k, why]) => `<li><span class="amb">UNVERIFIED</span> ${esc(k)}: ${esc(why)}</li>`),
      ...((val.unverified || []).map(u => `<li><span class="amb">UNVERIFIED</span> ${esc(u)}</li>`)),
      ...(r.ai && r.ai.red_flag ? [`<li><span class="neg">🚩</span> ${esc(r.ai.flag_reason || 'news red flag')} <span class="dim">(AI-read, verify)</span></li>`] : [])];
    const plan = p ? `<div class="plan-grid">
        <div><span>Entry</span><b>${n(p.entry, 2)}</b><em>${esc(p.entry_type)}</em></div>
        <div><span>Stop</span><b class="neg">${n(p.stop, 2)}</b><em>risk ${n(p.risk_pct, 1)}%</em></div>
        <div><span>Target 1</span><b class="pos">${n(p.target1, 2)}</b><em>2R</em></div>
        <div><span>Target 2</span><b class="pos">${n(p.target2, 2)}</b><em>${esc(p.target2_basis)}</em></div>
        <div><span>Size hint</span><b>${p.size_hint_qty} sh</b><em>₹${Math.round(p.size_hint_value).toLocaleString('en-IN')} · ${esc(p.size_basis)}</em></div>
        <div><span>Invalidation</span><b>${n(p.invalidation, 2)}</b><em>${esc(p.invalidation_basis)}</em></div></div>`
      : `<div class="dim">No buy plan: ${v.verdict === 'AVOID' ? 'the verdict is AVOID' : 'data is insufficient for a call'}.</div>`;
    const valHtml = val.meaningful ? `<div class="kv"><span>Model</span><span>${esc(val.method_label)}</span>
        <span>Bear / base / bull</span><span>₹${n(fair.bear, 0)} / <b>₹${n(fair.base, 0)}</b> / ₹${n(fair.bull, 0)} ${isNum(val.upside_base_pct) ? `<span class="${val.upside_base_pct >= 0 ? 'pos' : 'neg'}">(${val.upside_base_pct > 0 ? '+' : ''}${n(val.upside_base_pct, 0)}%)</span>` : ''}</span>
        ${val.inputs ? `<span>Key assumptions</span><span class="dim">${esc(Object.entries(val.inputs).filter(([, x]) => x != null).map(([k, x]) => `${k.replace(/_/g, ' ')} ${Array.isArray(x) ? x.join('/') : x}`).join(' · '))}</span>` : ''}
        <span>Street consensus</span><span>${st.mean ? `₹${n(st.mean, 0)} (${st.gap_pct > 0 ? '+' : ''}${n(st.gap_pct, 0)}%, ${st.n || 0} analysts)${isNum(st.model_vs_street_pct) ? ` · model ${st.model_vs_street_pct > 0 ? '+' : ''}${n(st.model_vs_street_pct, 0)}% vs street` : ''}` : '<span class="dim">none</span>'}</span></div>`
      : `<div class="dim">${esc(val.method_label || 'Valuation')}: not meaningful (${esc(val.reason || 'no inputs')})${st.mean ? ` · street ₹${n(st.mean, 0)} (${st.gap_pct > 0 ? '+' : ''}${n(st.gap_pct, 0)}%)` : ''}</div>`;
    const pinned = pins().includes(r.symbol);
    return `<div class="card vcard" data-s="${esc(r.symbol)}">
      <div class="vhead">${badge(v, true)} ${change(v)} <span class="vpos">${v.positive}/5 pillars positive</span>
        <button class="rpt" id="pinbtn" data-s="${esc(r.symbol)}" onclick="WSV.togglePin('${esc(r.symbol)}')">${pinned ? '★ Planned' : '☆ Plan to buy'}</button></div>
      <div class="vwhy big">${esc(v.reason || '')}</div>
      ${plan}
      <div class="mut sect">Confluence (−2 … +2 each; correlated inputs count once)</div>
      <div class="pils">${!full ? '<div class="dim">Loading the pillar breakdown…</div>' : ''}${pr('quality', 'Quality')}${pr('valuation', 'Valuation')}${pr('trend', 'Trend')}${pr('structure', 'Structure')}${pr('catalyst', 'Catalyst')}</div>
      <div class="mut sect">Elliott wave <span class="dim">(rules-based; preferred count, alternate, hard invalidation)</span></div>
      <div id="wave-chart" class="wave-chart">${waveText(v.wave)}</div>
      <div class="mut sect">Valuation vs street <span class="dim">· fundamentals ${esc(v.fund_asof || 'undated')}</span></div>${valHtml}
      <div class="mut sect">Quality gate</div><ul class="checks">${gate.join('') || '<li class="dim">no gate data</li>'}</ul>
      ${flags.length ? `<div class="mut sect">Red flags &amp; caps</div><ul class="checks">${flags.join('')}</ul>` : ''}
      <div class="dim" style="font-size:11px;margin-top:8px">Numbers are computed by the engine; text from the AI only explains them. Paper research, not advice. <a href="#method">How the verdict works</a></div>
    </div>`;
  }
  function togglePin(s) { pins().includes(s) ? unpin(s) : pin(s); }

  function waveText(w) {
    if (!w) return '<div class="dim">No wave view.</div>';
    if (w.status !== 'clear') return `<div class="dim">Unclear: ${esc(w.reason || 'ambiguous structure')} — structure pillar scored 0.</div>`;
    const p = w.preferred || {}, a = w.alternate;
    return `<div class="kv"><span>Preferred</span><span><b>${esc(p.label)}</b> · ${esc(p.degree)} degree · invalid ${p.direction === 'up' ? 'below' : 'above'} ₹${n(p.invalidation, 2)}${isNum(p.target) ? ` · projection ₹${n(p.target, 2)}` : ''}${p.zone ? ` · zone ₹${n(p.zone[0], 0)}–${n(p.zone[1], 0)}` : ''}</span>
      <span>Alternate</span><span>${a ? `${esc(a.label)} · invalid ₹${n(a.invalidation, 2)}` : '<span class="dim">none that passes the rules</span>'}</span></div>`;
  }
  /* SVG wave chart over the published closes; pivots and wave numbers come from the engine */
  function drawWave(sym, r) {
    const v = vOf(r), w = v && v.wave, host = document.getElementById('wave-chart'), S = W().S()[sym];
    if (!host || !w || !S || !S.c || !w.pivots) return;
    const c = S.c, N = c.length, W0 = 560, H0 = 190, pad = 6;
    const lo = Math.min(...S.l.filter(isNum)), hi = Math.max(...S.h.filter(isNum));
    const p = w.preferred || {};
    const lvl = [p.invalidation, p.target].filter(isNum);
    const y0 = Math.min(lo, ...lvl), y1 = Math.max(hi, ...lvl);
    const X = i => pad + (W0 - 2 * pad) * i / (N - 1), Y = y => H0 - pad - (H0 - 2 * pad) * (y - y0) / ((y1 - y0) || 1);
    const off = (w.pivots[0] && isNum(w.pivots[0].i) && w.pivots[0].i >= N) ? 0 : 0;
    const path = c.map((y, i) => `${i ? 'L' : 'M'}${X(i).toFixed(1)},${Y(y).toFixed(1)}`).join('');
    const piv = (w.pivots || []).filter(q => q.i - off < N).map(q => `<circle cx="${X(q.i - off)}" cy="${Y(q.price)}" r="2.2" class="wpiv"/>`).join('');
    const wv = (p.waves || []).filter(q => q.i - off < N);
    const wl = wv.length > 1 ? `<path d="${wv.map((q, k) => `${k ? 'L' : 'M'}${X(q.i - off)},${Y(q.price)}`).join('')}" class="wline"/>` +
      wv.map(q => `<text x="${X(q.i - off)}" y="${Y(q.price) + (p.direction === 'up' ? (q.wave % 2 ? -6 : 13) : (q.wave % 2 ? 13 : -6))}" class="wnum">${q.wave === 0 ? '' : q.wave}</text>`).join('') : '';
    const hline = (y, cls, label) => isNum(y) ? `<line x1="${pad}" x2="${W0 - pad}" y1="${Y(y)}" y2="${Y(y)}" class="${cls}"/><text x="${W0 - pad}" y="${Y(y) - 3}" class="wlab" text-anchor="end">${label} ${n(y, 0)}</text>` : '';
    const zone = p.zone && p.zone.every(isNum) ? `<rect x="${pad}" width="${W0 - 2 * pad}" y="${Y(Math.max(...p.zone))}" height="${Math.abs(Y(p.zone[0]) - Y(p.zone[1]))}" class="wzone"/>` : '';
    host.innerHTML = `<svg viewBox="0 0 ${W0} ${H0}" class="wsvg" role="img" aria-label="Price with Elliott wave count">${zone}<path d="${path}" class="wpx"/>${piv}${wl}
      ${hline(p.invalidation, 'winv', 'invalid')}${hline(p.target, 'wtgt', 'projection')}</svg>` + host.innerHTML;
  }

  /* ---------------- mobile stock cards ---------------- */
  function cards(rows) {
    return `<div class="mcards">${rows.map(r => {
      const v = vOf(r), p = v && v.plan;
      return `<div class="mcard click" onclick="WS.showStock('${esc(r.symbol)}')">
        <div class="mc-top"><span class="sym">${esc(r.symbol)}</span>${badge(v)}</div>
        <div class="mc-mid">${dots(v)} ${change(v)} <span class="mc-px">${n(r.t.close, 2)}</span></div>
        <div class="vwhy">${esc((v && v.reason) || '')}</div>
        ${p ? `<div class="mc-plan">entry ${n(p.entry, 2)} · stop ${n(p.stop, 2)} · T1 ${n(p.target1, 2)} · risk ${n(p.risk_pct, 1)}%</div>` : ''}
      </div>`; }).join('')}</div>`;
  }

  /* ---------------- methodology page ---------------- */
  function method() {
    const el = document.getElementById('p-method');
    if (!el) return;
    el.innerHTML = `<h2>How the verdict works <span class="hint">one call per stock · engine: ${esc((W().D().verdict_meta || {}).engine || 'confluence')}</span></h2>
    <div class="card method">
      <p>Every stock gets exactly one verdict: <b>BUY · ACCUMULATE · CORE-HOLD · WATCH · EXTENDED-WAIT · AVOID · INSUFFICIENT DATA</b>. Numbers are computed in code; the AI only writes explanations and can never create a number or a call.</p>
      <h3>Five independent pillars (−2 … +2 each)</h3>
      <ol>
        <li><b>Quality</b>: the quality gate (ROE ≥ 15%, debt ≤ 1× except lenders, profit turning into cash, growth, size), ROE ≥ 20% with low debt for +2, Ticker Analyst's ten-question checks when available. A failed gate is −2.</li>
        <li><b>Valuation</b>: a model that fits the business. Banks/NBFCs: P/B justified by ROE and credit cost (never a cash-flow DCF). AMCs/brokers/exchanges: P/E vs history on through-cycle earnings, adjusted for AUM growth. Pharma, FMCG, IT, telecom, defence: P/E band adjusted for growth. Cyclicals: mid-cycle earnings × through-cycle P/E. Others: free-cash-flow DCF with capped growth. Base > +25% = +2, > +10% = +1, within ±10% = 0, below = −1, more than 35% over or above the bull case = −2. When inputs are proxies and the street disagrees by over 40%, the model cannot veto.</li>
        <li><b>Trend</b>: price vs 50/150/200-day averages, RS rating, ADX. RSI, MACD and volume are one momentum family and get one vote. RSI 70–75 costs a point (timing).</li>
        <li><b>Structure</b>: rules-based Elliott count (zigzag swings ≥ max(5%, 2.5 ATR); wave 2 never beyond wave 1's start, wave 3 never shortest, wave 4 never into wave 1) plus Darvas box position. Up wave 3 = +2; ambiguous = 0; every count has a hard invalidation price.</li>
        <li><b>Catalyst</b>: results trend, street stance, breakout volume.</li>
      </ol>
      <h3>Vetoes beat averages</h3>
      <ul><li>Data not usable (stale/suspect prices, missing fundamentals) → INSUFFICIENT DATA, no plan.</li>
        <li>Quality gate failed → AVOID, no plan.</li><li>Any other pillar at −2 → at best WATCH.</li><li>Wave invalidated → at best WATCH.</li>
        <li>RSI above 75 or more than 25% above the 50-day average → EXTENDED-WAIT.</li><li>AI news red flag → at best WATCH.</li>
        <li>Prices not from the latest session → BUY/ACCUMULATE blocked, red banner.</li></ul>
      <h3>BUY needs</h3><p>At least 3 pillars positive, none at −2, Quality and Trend positive, and a timing trigger (breakout on 1.5× volume or a constructive wave position).</p>
      <h3>Every plan</h3><p>Entry, stop (tighter of 50-DMA, 2 ATR, 8%), target 1 = 2R, target 2 = Elliott projection or 3R, risk %, size hint (1% of ₹5L at risk, max 15% per stock), invalidation.</p>
      <h3>Does it work?</h3><p id="m-bt" class="dim">Loading the confluence-tier backtest…</p>
      <h3>Alerts (Telegram)</h3><p>Only four: verdict change for a holding or planned buy, a new BUY with ≥ 4 pillars, an invalidation level hit, stale data. Once per session.</p>
    </div>`;
    fetch('confluence_bt.json?' + Date.now()).then(r => r.ok ? r.json() : null).then(b => {
      const m = document.getElementById('m-bt');
      if (!m) return;
      if (!b || !b.ok) { m.textContent = 'Not run yet (runs with the Sunday Strategy Lab).'; return; }
      const t = b.tiers.out_of_sample || {};
      m.innerHTML = `<b>${esc(b.verdict.text)}</b><br>Out of sample (${esc(b.split)} → ${esc(b.data_to)}, ${b.trades} trades, ${b.stocks} stocks, costs + tax): ` +
        Object.entries(t).map(([k, x]) => `${k}/3 technical pillars: ${x.avg_net_pct > 0 ? '+' : ''}${x.avg_net_pct}% per trade, hit ${x.hit_rate_pct}% (n=${x.n})`).join(' · ') +
        `<br><span class="dim">Quality and Valuation cannot be backtested on free data (today's fundamentals only) and are excluded. Universe is today's list: survivorship flatters all tiers.</span>`;
      m.classList.remove('dim');
    }).catch(() => {});
  }

  /* label every table cell with its column header so phones can stack rows as cards */
  function labelTables(root) {
    (root || document).querySelectorAll('.tbl table').forEach(tb => {
      const heads = [...tb.querySelectorAll('thead th')].map(th => th.innerText.replace(/[▲▼]/g, '').trim());
      if (!heads.length) return;
      tb.querySelectorAll('tbody tr').forEach(tr => [...tr.children].forEach((td, i) => { if (heads[i] && !td.dataset.label && td.colSpan <= 1) td.dataset.label = heads[i]; }));
    });
  }
  if (window.MutationObserver) {
    let t = null;
    new MutationObserver(() => { clearTimeout(t); t = setTimeout(() => labelTables(document), 50); })
      .observe(document.documentElement, {childList: true, subtree: true});
  }

  window.WSV = {labelTables, badge, dots, change, scoreBar, cell, strip, portfolio, detail, drawWave, cards, method, pin, unpin, pinFrom, togglePin,
    rank, actionable: r => !!(r && r.gate_status === 'pass' && vOf(r) && ACTIONABLE.has(vOf(r).verdict)), ORDER};
})();
