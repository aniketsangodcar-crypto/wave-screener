/* Wave Screener — one-click plain-language stock report, printed to PDF by the browser (WSR.print(sym)). */
(() => {
const W = window.WS, {esc, num, isNum} = W.h;
const V = () => W.D().v2 || {};
const P = x => isNum(x) ? num(x * 100, 0) + '%' : 'n/a';
const R = x => isNum(x) ? '₹' + Math.round(x).toLocaleString('en-IN') : 'n/a';
const Cr = x => isNum(x) ? '₹' + Math.round(x / 1e7).toLocaleString('en-IN') + ' Cr' : 'n/a';

function cagr(h, years) {
  if (!h || !h.c || h.c.length < 2) return null;
  const end = h.t[h.t.length - 1], want = end - Math.round(years * 365.25);
  let i = h.t.findIndex(d => d >= want);
  if (i < 0 || h.t[i] - want > 20) return null;            // not enough history
  return Math.pow(h.c[h.c.length - 1] / h.c[i], 1 / years) - 1;
}

function chartSvg(h) {
  if (!h || !h.c || h.c.length < 10) return '<div class="muted">Price history not available yet.</div>';
  const c = h.c, t = h.t, n = c.length, w = 700, ht = 180, pad = 30;
  const lo = Math.min(...c), hi = Math.max(...c), x = i => pad + i / (n - 1) * (w - pad - 10), y = v => 10 + (hi - v) / (hi - lo || 1) * (ht - 30);
  const ma = c.map((_, i) => i < 199 ? null : c.slice(i - 199, i + 1).reduce((a, b) => a + b, 0) / 200);
  const path = arr => arr.map((v, i) => v == null ? '' : `${arr[i - 1] == null ? 'M' : 'L'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join('');
  const yrs = []; let last = '';
  t.forEach((d, i) => { const yy = new Date(d * 864e5).getUTCFullYear(); if (yy + '' !== last) { last = yy + ''; if (i > 0) yrs.push([i, yy]); } });
  const divs = (h.div || []).map(([dt]) => { const d = Math.floor(Date.parse(dt + 'T00:00:00Z') / 864e5); const i = t.findIndex(z => z >= d); return i; }).filter(i => i >= 0);
  return `<svg viewBox="0 0 ${w} ${ht}" width="100%" style="max-width:${w}px">
    ${[lo, (lo + hi) / 2, hi].map(v => `<line x1="${pad}" x2="${w - 10}" y1="${y(v)}" y2="${y(v)}" stroke="#e6e6e6"/><text x="2" y="${y(v) + 4}" font-size="10" fill="#888">${Math.round(v)}</text>`).join('')}
    ${yrs.map(([i, yy]) => `<line x1="${x(i)}" x2="${x(i)}" y1="10" y2="${ht - 20}" stroke="#f0f0f0"/><text x="${x(i) + 3}" y="${ht - 6}" font-size="10" fill="#888">${yy}</text>`).join('')}
    <path d="${path(ma)}" fill="none" stroke="#9aa0a6" stroke-width="1.2" stroke-dasharray="4 3"/>
    <path d="${path(c)}" fill="none" stroke="#1a7f5a" stroke-width="1.6"/>
    ${divs.map(i => `<circle cx="${x(i)}" cy="${y(c[i])}" r="3" fill="#d4870b"/>`).join('')}
  </svg><div class="muted small">Green: share price (split-adjusted). Dashed grey: 200-day average, the long-term trend line. Orange dots: dividends paid.</div>`;
}

function assess(sym, r, h) {
  const f = r.f || {}, t = r.t || {}, fin = (r.fin && (r.fin.years || []).length ? r.fin : (h && h.fin)) || {}, v2 = V();
  const rot = v2.rotation || {}, lt = v2.longterm || {};
  const rk = (rot.ranking || []).findIndex(x => x.symbol === sym), inRot = (rot.holdings || []).find(x => x.symbol === sym);
  const ltc = (lt.candidates || []).find(x => x.symbol === sym), inLt = (lt.holdings || []).find(x => x.symbol === sym);
  const fin_ = /bank|financ|insur|nbfc/i.test(r.industry || '') || /financial/i.test(r.industry || '');
  const spe = f.sector_pe, pe = f.pe, peg = isNum(pe) && isNum(f.eps_g) && f.eps_g > 0 ? pe / (Math.min(f.eps_g, 0.3) * 100) : null;
  const div = (h && h.div) || [], ago = new Date(Date.now() - 365 * 864e5).toISOString().slice(0, 10);
  const ttm = div.filter(([d]) => d >= ago).reduce((a, [, x]) => a + x, 0), yld = ttm && t.close ? ttm / t.close : null;
  const yrsPaid = new Set(div.map(([d]) => d.slice(0, 4))).size;
  const c1 = cagr(h, 1), c3 = cagr(h, 3), c5 = cagr(h, 5);
  const r52 = isNum(t.hi52) && isNum(t.lo52) && t.hi52 > t.lo52 ? (t.close - t.lo52) / (t.hi52 - t.lo52) : null;

  // ---- Buffett-style checks, each with a plain-English meaning
  const checks = [
    ['Earns well on owners\' money', isNum(f.roe) && f.roe >= 0.15, `For every ₹100 of shareholders' money it earns ${isNum(f.roe) ? '₹' + num(f.roe * 100, 0) : 'n/a'} a year (ROE). Good businesses earn ₹15 or more.`],
    ['Little debt', fin_ ? null : (!isNum(f.de) || f.de <= 50), fin_ ? 'Lenders run on borrowed money by design, so this check does not apply.' : `It owes ${isNum(f.de) ? '₹' + num(f.de, 0) : 'n/a'} for every ₹100 of its own money. Under ₹50 is comfortable.`],
    ['Profits are growing', isNum(f.eps_g) ? f.eps_g >= 0.10 : null, `Profit changed ${P(f.eps_g)} and sales ${P(f.rev_g)} versus a year ago. Ten percent or more is healthy.`],
    ['Keeps a good slice of each sale', fin_ ? null : (isNum(f.npm) ? f.npm >= 0.10 : null), `From every ₹100 of sales it keeps ${isNum(f.npm) ? '₹' + num(f.npm * 100, 0) : 'n/a'} as profit. Ten or more usually means pricing power (a "moat").`],
    ['Not overpriced', isNum(pe) ? (pe > 0 && ((isNum(spe) && pe <= spe) || (isNum(peg) && peg <= 1))) : null, `You pay ₹${isNum(pe) ? num(pe, 0) : 'n/a'} for every ₹1 of yearly profit (P/E). Similar companies cost ₹${isNum(spe) ? num(spe, 0) : 'n/a'}.${isNum(peg) ? ` Price vs growth (PEG): ${num(peg, 2)}; 1 or less is cheap for its growth.` : ''}`],
    ['Owners have skin in the game', isNum(f.promoter) ? f.promoter >= 0.40 : null, `Promoters and insiders own ${P(f.promoter)}. Above 40% means the founders' money rides with yours.`],
    ['Generates real cash', isNum(f.fcf) ? f.fcf > 0 : null, `Free cash flow: ${Cr(f.fcf)} a year. Positive means the business pays for itself.`],
    ['Shares profits with you', div.length ? yrsPaid >= 4 : (isNum(f.div_yield) ? f.div_yield > 0 : null), div.length ? `Paid dividends in ${yrsPaid} of the last 5 calendar years. Last 12 months: ₹${num(ttm, 2)} a share (${yld ? num(yld * 100, 1) + '% yield' : 'n/a'}).` : 'No dividends on record in the last 5 years.'],
    ['Big enough to be stable', isNum(f.mcap) ? f.mcap >= 2e10 : null, `Company value (market cap): ${Cr(f.mcap)}. Over ₹2,000 Cr is less fragile.`],
  ];
  const tech = [
    ['Long-term trend is up', isNum(t.s200) ? t.close > t.s200 : null, `Price ${num(t.close, 2)} is ${isNum(t.s200) ? (t.close > t.s200 ? 'above' : 'below') + ' its 200-day average (' + num(t.s200, 0) + ')' : 'n/a'}. Above means buyers are in control over months.`],
    ['Short-term trend is up', isNum(t.s50) ? t.close > t.s50 : null, `Price is ${isNum(t.ext50) ? num(Math.abs(t.ext50), 1) + '% ' + (t.ext50 >= 0 ? 'above' : 'below') : 'n/a'} its 50-day average.${t.extended ? ' It has run up a lot; a pause is common after such moves.' : ''}`],
    ['Stronger than most stocks', isNum(t.rs) ? t.rs >= 70 : null, `Relative strength ${t.rs ?? 'n/a'}/99: it has done better than ${t.rs ?? 'n/a'}% of Nifty 500 stocks over the past year.`],
    ['Near its 1-year high', r52 == null ? null : r52 >= 0.7, `52-week range ₹${num(t.lo52, 0)} – ₹${num(t.hi52, 0)}; today it sits ${r52 == null ? 'n/a' : num(r52 * 100, 0) + '% of the way up'}.`],
    ['Calm enough', isNum(f.beta) ? f.beta <= 1.2 : null, `Beta ${num(f.beta, 2)}: it typically moves ${isNum(f.beta) ? num(f.beta, 1) + '×' : 'n/a'} as much as the market.`],
  ];
  const score = arr => { const k = arr.filter(x => x[1] !== null); return k.length ? Math.round(k.filter(x => x[1]).length / k.length * 10) : null; };
  const qs = score(checks.filter((_, i) => [0, 1, 2, 3, 6].includes(i))), vs = score([checks[4], checks[7]]), ts = score(tech.slice(0, 4)), ss = score([checks[1], checks[5], checks[8], tech[4]]);

  // ---- headline verdict
  const great = qs != null && qs >= 7, cheap = checks[4][1] === true, up = tech[0][1] === true;
  let verdict, vcls;
  if (inLt || inRot) { verdict = `Held in the ${[inLt && '₹5L long-term book', inRot && '₹5L momentum rotation'].filter(Boolean).join(' and the ')} — here is why.`; vcls = 'good'; }
  else if (great && cheap && up) { verdict = 'A strong business, at a fair price, in an uptrend. The rare combination long-term investors look for.'; vcls = 'good'; }
  else if (great && cheap) { verdict = 'A strong business at a fair price, but the share price trend is weak. Patient buyers often wait for the trend to turn.'; vcls = 'ok'; }
  else if (great) { verdict = 'A strong business, but the price already reflects it. Worth watching for a better entry.'; vcls = 'ok'; }
  else if (up) { verdict = 'The price trend is strong, but the business fundamentals are only average. A momentum idea, not a buy-and-forget one.'; vcls = 'ok'; }
  else { verdict = 'Does not pass enough quality or trend checks right now.'; vcls = 'bad'; }
  // Phase 5: the engine's single verdict leads; the sentence above only describes the business in plain words
  const V = r.verdict;
  if (V) {
    verdict = `Verdict: ${V.verdict} (${V.positive}/5 pillars positive). ${V.reason}. ` + verdict;
    vcls = {BUY: 'good', ACCUMULATE: 'good', 'CORE-HOLD': 'ok', WATCH: 'ok', 'EXTENDED-WAIT': 'ok'}[V.verdict] || 'bad';
  }

  const why = [];
  if (inRot || rk >= 0) why.push(`<b>Momentum:</b> ranks #${rk + 1} of ${rot.eligible || 'all eligible'} Nifty 500 stocks on 6- and 12-month strength${inRot ? `; the rotation bought it on ${esc(inRot.entry_date)} at ₹${num(inRot.entry_price, 2)} (now ${num(inRot.pnl_pct, 1)}%)` : ''}. The rotation keeps a stock while it stays in the top 40.`);
  if (inLt || ltc) why.push(`<b>Long-term:</b> passes the "great business at a fair price" screen (score ${num((ltc || {}).score, 0)}/100)${inLt ? `; the long-term book bought it on ${esc(inLt.entry_date)} at ₹${num(inLt.entry_price, 2)} and holds while the business stays strong` : ''}.`);
  checks.forEach(([n, ok]) => { if (ok === true && why.length < 7) why.push(`<b>${n}.</b> ${checks.find(c => c[0] === n)[2]}`); });
  const risks = [];
  checks.forEach(([n, ok, txt]) => { if (ok === false) risks.push(`<b>${n}: no.</b> ${txt}`); });
  tech.forEach(([n, ok, txt]) => { if (ok === false) risks.push(`<b>${n}: no.</b> ${txt}`); });
  if (r.ai && r.ai.red_flag) risks.unshift(`<b>News red flag:</b> ${esc(r.ai.flag_reason || '')}`);
  ((h && h.news) || []).filter(x => ['Regulator', 'Pledge', 'Credit', 'Management'].includes(x.tag)).slice(0, 3)
    .forEach(x => risks.push(`<b>In the news (${esc(x.tag)}):</b> ${esc(x.title)} <span class="muted">(${esc(x.date)})</span>`));
  const news = ((h && h.news) || []).filter(x => x.tag).slice(0, 6);
  const yrsF = (fin.years || []).map(String);
  return {f, t, fin, rot, lt, rk, inRot, inLt, ltc, spe, pe, peg, div, ttm, yld, yrsPaid, c1, c3, c5, r52, checks, tech, qs, vs, ts, ss, verdict, vcls, why, risks, news, yrsF};
}

function build(sym, r, h) {
  const {f, t, fin, rot, lt, rk, inRot, inLt, ltc, spe, pe, peg, div, ttm, yld, yrsPaid, c1, c3, c5, r52, checks, tech, qs, vs, ts, ss, verdict, vcls, why, risks, news, yrsF} = assess(sym, r, h);
  const row = (k, ok, txt) => `<tr><td class="ic">${ok === true ? '<span class="g">✔</span>' : ok === false ? '<span class="b">✘</span>' : '<span class="muted">–</span>'}</td><td><b>${k}</b><div>${txt}</div></td></tr>`;
  const meter = (l, s) => `<div class="meter"><div class="ml">${l}</div><div class="bar"><i style="width:${(s ?? 0) * 10}%;background:${s == null ? '#ccc' : s >= 7 ? '#1a7f5a' : s >= 4 ? '#d4870b' : '#c0392b'}"></i></div><div class="mv">${s == null ? 'n/a' : s + '/10'}</div></div>`;
  const today = new Date().toLocaleDateString('en-IN', {day: 'numeric', month: 'long', year: 'numeric'});

  return `<!doctype html><html><head><meta charset="utf-8"><title>${esc(sym)} - stock report ${new Date().toISOString().slice(0, 10)}</title><style>
  @page{size:A4;margin:14mm}*{box-sizing:border-box}body{font:12px/1.5 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:#1d1d1f;margin:0;padding:18px;max-width:820px}
  h1{font-size:24px;margin:0}h2{font-size:14px;margin:18px 0 6px;padding-bottom:3px;border-bottom:2px solid #1d1d1f;text-transform:uppercase;letter-spacing:.06em}
  .top{display:flex;justify-content:space-between;align-items:flex-end;border-bottom:1px solid #ddd;padding-bottom:8px}.px{font-size:22px;font-weight:700;text-align:right}
  .muted{color:#777}.small{font-size:10px}.verdict{margin:12px 0;padding:12px 14px;border-radius:8px;font-size:14px;font-weight:600}
  .good{background:#e8f5ee;border-left:5px solid #1a7f5a}.ok{background:#fdf3e1;border-left:5px solid #d4870b}.bad{background:#fbeaea;border-left:5px solid #c0392b}
  .meters{display:grid;grid-template-columns:1fr 1fr;gap:6px 24px}.meter{display:flex;align-items:center;gap:8px}.ml{width:120px}.bar{flex:1;height:9px;background:#eee;border-radius:5px;overflow:hidden}.bar i{display:block;height:100%}.mv{width:40px;text-align:right;font-weight:700}
  ul{margin:4px 0;padding-left:18px}li{margin:3px 0}table{width:100%;border-collapse:collapse}td,th{padding:5px 6px;border-bottom:1px solid #eee;vertical-align:top;text-align:left}
  .ic{width:22px;font-size:14px}.g{color:#1a7f5a}.b{color:#c0392b}.two{display:grid;grid-template-columns:1fr 1fr;gap:16px}
  .kv td:first-child{color:#666}.kv td:last-child{text-align:right;font-weight:600}.tag{display:inline-block;background:#fdf3e1;color:#8a5a00;border-radius:3px;padding:0 5px;font-size:10px;margin-right:4px}
  section{break-inside:avoid}.foot{margin-top:18px;border-top:1px solid #ddd;padding-top:6px;font-size:10px;color:#777}
  .noprint{margin:0 0 12px}@media print{.noprint{display:none}body{padding:0}}
  </style></head><body>
  <div class="noprint"><button onclick="print()" style="padding:6px 14px;font-size:13px">Save as PDF / Print</button> <span class="muted">Choose "Save as PDF" as the printer.</span></div>
  <div class="top"><div><div class="muted small">WAVE SCREENER · STOCK REPORT · ${esc(today)}</div><h1>${esc(r.name || sym)}</h1>
    <div class="muted">${esc(sym)} · NSE · ${esc(r.industry || '')} · company value ${Cr(f.mcap)}</div></div>
    <div><div class="px">₹${num(t.close, 2)}</div><div class="muted" style="text-align:right">${isNum(t.chg_1d) ? (t.chg_1d >= 0 ? '+' : '') + num(t.chg_1d, 2) + '% today' : ''}</div></div></div>
  <div class="verdict ${vcls}">${verdict}</div>
  <section><div class="meters">${meter('Business quality', qs)}${meter('Price (value)', vs)}${meter('Share price trend', ts)}${meter('Safety', ss)}</div>
    <div class="muted small" style="margin-top:4px">Each bar = share of simple checks passed (below). Green 7+, amber 4–6, red under 4.</div></section>
  <section><h2>Why this stock, in plain words</h2><ul>${why.map(x => `<li>${x}</li>`).join('') || '<li>It does not stand out on our checks today.</li>'}</ul></section>
  <section><h2>5-year share price</h2>${chartSvg(h)}
    <table class="kv" style="margin-top:6px"><tr><td>Return, last 1 year</td><td>${c1 == null ? 'n/a' : num(c1 * 100, 1) + '%'}</td><td>3 years (per year)</td><td>${c3 == null ? 'n/a' : num(c3 * 100, 1) + '%'}</td><td>5 years (per year)</td><td>${c5 == null ? 'n/a' : num(c5 * 100, 1) + '%'}</td></tr></table>
    <div class="muted small">Price returns only; dividends come on top. For reference, Indian large-caps have averaged roughly 11–13% a year over long periods.</div></section>
  <section><h2>The business: Warren Buffett-style checks</h2><table>${checks.map(c => row(...c)).join('')}</table></section>
  ${yrsF.length ? `<section><h2>Sales and profit, last ${yrsF.length} years</h2><table><tr><th></th>${yrsF.map(y => `<th>${esc(y)}</th>`).join('')}</tr>
    <tr><td>Sales</td>${(fin.revenue || []).map(x => `<td>${Cr(x)}</td>`).join('')}</tr><tr><td>Net profit</td>${(fin.profit || []).map(x => `<td>${Cr(x)}</td>`).join('')}</tr>
    <tr><td>ROCE</td>${(fin.roce || []).map(x => `<td>${isNum(x) ? num(x, 1) + '%' : 'n/a'}</td>`).join('')}</tr></table>
    <div class="muted small">Look for sales and profit that rise year after year; a steady climb matters more than one big year.</div></section>` : ''}
  <section><h2>The share price: simple technical checks</h2><table>${tech.map(c => row(...c)).join('')}</table></section>
  <div class="two">
    <section><h2>Price snapshot</h2><table class="kv">
      <tr><td>P/E (price ÷ yearly profit)</td><td>${num(pe, 1)}</td></tr><tr><td>Sector median P/E</td><td>${num(spe, 1)}</td></tr>
      <tr><td>Price ÷ book value</td><td>${num(f.pb, 1)}</td></tr><tr><td>Graham "fair value"</td><td>${isNum(f.graham) ? '₹' + num(f.graham, 0) + (t.close ? ` (${t.close <= f.graham ? 'price below' : 'price ' + num((t.close / f.graham - 1) * 100, 0) + '% above'})` : '') : 'n/a'}</td></tr>
      <tr><td>Analyst average target</td><td>${isNum(f.target) ? '₹' + num(f.target, 0) + ` (${f.analysts || '?'} analysts)` : 'n/a'}</td></tr>
      <tr><td>Dividend, last 12 months</td><td>${ttm ? '₹' + num(ttm, 2) + (yld ? ` · ${num(yld * 100, 1)}%` : '') : 'none'}</td></tr></table></section>
    <section><h2>What could go wrong</h2><ul>${risks.slice(0, 8).map(x => `<li>${x}</li>`).join('') || '<li>No obvious red flags on our checks. Every stock can still fall with the market.</li>'}</ul></section>
  </div>
  ${news.length ? `<section><h2>Important recent news</h2><ul>${news.map(x => `<li><span class="tag">${esc(x.tag)}</span>${esc(x.title)} <span class="muted">(${esc(x.date)})</span></li>`).join('')}</ul></section>` : ''}
  ${(h && h.spl && h.spl.length) ? `<section><h2>Splits and bonus issues</h2><div>${h.spl.map(([d, x]) => `${esc(d)}: 1 share became ${+x.toFixed(2)}`).join(' · ')}</div></section>` : ''}
  <section><h2>Words used</h2><div class="small"><b>ROE</b>: profit as a share of owners' money. <b>P/E</b>: price paid per ₹1 of yearly profit. <b>PEG</b>: P/E divided by growth rate.
    <b>Moat</b>: something that protects profits from competitors (brand, scale, patents). <b>200-day average</b>: average closing price of the last ~10 months, used as the long-term trend line.
    <b>Relative strength</b>: how the stock did versus all other Nifty 500 stocks.</div></section>
  <div class="foot">Prepared automatically by Wave Screener from free public data (NSE, Yahoo Finance, Google News) on ${esc(today)}. Figures can be delayed or incomplete.
    This is a research summary, not investment advice and not a recommendation to buy or sell. Check the company's own filings and speak to a SEBI-registered adviser before investing.</div>
  <script>setTimeout(() => { try { print(); } catch (e) {} }, 600);<\/script>
  </body></html>`;
}

async function printReport(sym) {
  const r = W.bySym(sym);
  if (!r) return;
  const win = window.open('', '_blank');                    // open now, inside the click, so pop-up blockers allow it
  if (win) win.document.write('<p style="font:14px sans-serif;padding:20px">Preparing the report for ' + esc(sym) + '…</p>');
  const h = await W.loadHist(sym);
  const html = build(sym, r, h);
  if (win) { win.document.open(); win.document.write(html); win.document.close(); return; }
  const fr = document.createElement('iframe');               // pop-ups blocked: print from a hidden frame instead
  fr.style.cssText = 'position:fixed;right:0;bottom:0;width:0;height:0;border:0';
  document.body.appendChild(fr);
  fr.contentDocument.open(); fr.contentDocument.write(html.replace(/<script>setTimeout[\s\S]*?<\/script>/, '')); fr.contentDocument.close();
  setTimeout(() => { fr.contentWindow.focus(); fr.contentWindow.print(); setTimeout(() => fr.remove(), 2000); }, 500);
}


/* ---------------- monthly scorecard for both paper books ---------------- */
function sectorMix(hold) {
  const tot = hold.reduce((a, x) => a + (x.value || 0), 0) || 1, m = {};
  hold.forEach(x => { const k = x.industry || 'Other'; m[k] = (m[k] || 0) + (x.value || 0); });
  return Object.entries(m).map(([k, v]) => [k, v / tot]).sort((a, b) => b[1] - a[1]);
}
function bookCard(name, L, mom30) {
  const s = L.summary || {}, hold = L.holdings || [], led = L.ledger || [];
  if (!L.summary) return `<section><h2>${esc(name)}</h2><div class="muted">Starts with the next run.</div></section>`;
  const cap = s.capital, val = s.equity, pnl = val - cap, mo = new Date().toISOString().slice(0, 7);
  const nif = isNum(s.nifty_pct) ? cap * (1 + s.nifty_pct / 100) : null, m30 = mom30 && isNum(s.mom30_pct) ? cap * (1 + s.mom30_pct / 100) : null;
  const unreal = hold.reduce((a, x) => a + (x.pnl || 0), 0), month = led.filter(x => (x.date || '').startsWith(mo));
  const srt = [...hold].sort((a, b) => b.pnl_pct - a.pnl_pct), mix = sectorMix(hold).slice(0, 6);
  const nx = L.pending, o = nx?.orders || {};
  const sg = x => (x >= 0 ? '+' : '−') + R(Math.abs(x)).slice(1).replace(/^/, '₹');
  return `<section><h2>${esc(name)}</h2>
    <table class="kv"><tr><td>Started</td><td>${esc(s.since || '–')} with ${R(cap)}</td><td>Value today</td><td>${R(val)} (${num(s.return_pct, 2)}%)</td></tr>
    <tr><td>Profit / loss</td><td>${sg(pnl)}</td><td>Realised · open</td><td>${sg(L.realised || 0)} · ${sg(unreal)}</td></tr>
    <tr><td>₹5L in the Nifty 50</td><td>${nif == null ? 'n/a yet' : R(nif) + ` (${val >= nif ? 'ahead ' : 'behind '}${R(Math.abs(val - nif))})`}</td>
      <td>${mom30 ? '₹5L in Momentum 30' : 'Cash'}</td><td>${mom30 ? (m30 == null ? 'n/a yet' : R(m30) + ` (${val >= m30 ? 'ahead ' : 'behind '}${R(Math.abs(val - m30))})`) : R(s.cash)}</td></tr>
    <tr><td>Charges paid</td><td>${R(L.charges || 0)}</td><td>Tax paid</td><td>${R(L.taxes_paid || 0)}</td></tr>
    <tr><td>Stocks held</td><td>${s.holdings} (${num(s.invested_pct, 0)}% invested)</td><td>Worst fall so far</td><td>${num(s.max_dd, 1)}%</td></tr></table>
    <div class="two" style="margin-top:6px"><div><b>Best</b>: ${srt.slice(0, 3).map(x => `${esc(x.symbol)} ${num(x.pnl_pct, 1)}%`).join(', ') || '–'}<br>
      <b>Worst</b>: ${srt.slice(-3).reverse().map(x => `${esc(x.symbol)} ${num(x.pnl_pct, 1)}%`).join(', ') || '–'}</div>
      <div><b>Sector mix</b>: ${mix.map(([k, v]) => `${esc(k)} ${num(v * 100, 0)}%`).join(' · ') || '–'}${mix[0] && mix[0][1] > 0.3 ? ' <span class="b">(over 30% in one sector)</span>' : ''}</div></div>
    <div style="margin-top:6px"><b>Trades this month</b> (${month.length}): ${month.slice(0, 30).map(x => `${x.side} ${esc(x.symbol)}`).join(', ') || 'none'}</div>
    <div style="margin-top:4px"><b>Next</b>: ${nx ? `sell ${(o.sell || []).length}, buy ${(o.buy || []).length} at the next open (signal ${esc(nx.signal_date)})` : 'no orders queued'}</div>
    <table style="margin-top:8px"><tr><th>Holding</th><th>Qty</th><th>Bought</th><th>Value</th><th>P&amp;L</th><th>%</th></tr>
      ${srt.map(x => `<tr><td>${esc(x.symbol)}</td><td>${x.qty}</td><td>${esc(x.entry_date)}</td><td>${R(x.value)}</td><td>${sg(x.pnl)}</td><td>${num(x.pnl_pct, 1)}%</td></tr>`).join('') || '<tr><td colspan="6" class="muted">Nothing held yet.</td></tr>'}</table></section>`;
}
function scorecard() {
  const v2 = V(), win = window.open('', '_blank');
  const month = new Date().toLocaleDateString('en-IN', {month: 'long', year: 'numeric'});
  const rot = v2.rotation || {}, lt = v2.longterm || {}, a = rot.summary || {}, b = lt.summary || {};
  const tot = (a.equity || 0) + (b.equity || 0), cap = (a.capital || 0) + (b.capital || 0);
  const html = `<!doctype html><html><head><meta charset="utf-8"><title>Wave Screener scorecard ${new Date().toISOString().slice(0, 7)}</title><style>
  @page{size:A4;margin:14mm}body{font:12px/1.5 -apple-system,Segoe UI,Roboto,Arial,sans-serif;color:#1d1d1f;margin:0;padding:18px;max-width:820px}
  h1{font-size:22px;margin:0}h2{font-size:14px;margin:18px 0 6px;padding-bottom:3px;border-bottom:2px solid #1d1d1f;text-transform:uppercase;letter-spacing:.06em}
  table{width:100%;border-collapse:collapse}td,th{padding:4px 6px;border-bottom:1px solid #eee;text-align:left}.kv td:nth-child(odd){color:#666}.kv td:nth-child(even){font-weight:600}
  .muted{color:#777}.b{color:#c0392b}.two{display:grid;grid-template-columns:1fr 1fr;gap:16px}.big{font-size:20px;font-weight:700}
  section{break-inside:avoid}.noprint{margin-bottom:10px}@media print{.noprint{display:none}body{padding:0}}</style></head><body>
  <div class="noprint"><button onclick="print()" style="padding:6px 14px">Save as PDF / Print</button></div>
  <div class="muted">WAVE SCREENER · MONTHLY SCORECARD</div><h1>${esc(month)}</h1>
  <p class="big">${R(tot)} <span class="muted" style="font-size:13px;font-weight:400">across both paper books (started with ${R(cap)}) · ${tot >= cap ? '+' : '−'}${R(Math.abs(tot - cap))}</span></p>
  ${bookCard('₹5L momentum rotation · monthly', rot, true)}${bookCard('₹5L long-term book · great businesses bought cheap', lt, false)}
  <div class="muted" style="margin-top:16px;font-size:10px">Paper portfolios: no real money. Fills at the next open with all charges and tax. Research, not investment advice.</div>
  <script>setTimeout(() => { try { print(); } catch (e) {} }, 600);<\/script></body></html>`;
  if (win) { win.document.open(); win.document.write(html); win.document.close(); }
}

/* ---------------- compare up to 3 stocks ---------------- */
const CK = 'ws_compare';
const cmpList = () => { try { return JSON.parse(localStorage.getItem(CK) || '[]'); } catch (e) { return []; } };
function cmpToggle(sym) {
  let l = cmpList();
  l = l.includes(sym) ? l.filter(x => x !== sym) : [...l, sym].slice(-3);
  try { localStorage.setItem(CK, JSON.stringify(l)); } catch (e) {}
  document.querySelectorAll('.cmpbtn').forEach(b => b.textContent = l.includes(b.dataset.s) ? '✓ In compare' : '+ Compare');
  if (document.querySelector('#p-cmp')?.classList.contains('on') || document.querySelector('#p-cmp')?.innerHTML) cmp();
  return l;
}
async function cmp() {
  const el = document.querySelector('#p-cmp'), l = cmpList();
  const all = W.D().stocks || [];
  const pick = `<div class="card" style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><b>Compare up to 3 stocks</b>
    <input id="cmp-in" list="cmp-dl" placeholder="Type a symbol, e.g. ITC" style="background:var(--card2);color:inherit;border:1px solid var(--line);border-radius:6px;padding:6px 10px;font:inherit;min-width:220px">
    <datalist id="cmp-dl">${all.map(s => `<option value="${esc(s.symbol)}">${esc((s.name || '').slice(0, 40))}</option>`).join('')}</datalist>
    <button class="rpt" id="cmp-add">Add</button><span class="dim">or use "+ Compare" on any stock page</span></div>`;
  if (!l.length) { el.innerHTML = pick + '<div class="empty">Nothing to compare yet.</div>'; wire(); return; }
  el.innerHTML = pick + '<div class="empty">Loading…</div>';
  const H = await Promise.all(l.map(s => W.loadHist(s)));
  const rows = l.map((s, i) => ({s, r: W.bySym(s), h: H[i]})).filter(x => x.r);
  const A = rows.map(x => assess(x.s, x.r, x.h));
  const sc = v => v == null ? '–' : `<span class="${v >= 7 ? 'pos' : v >= 4 ? 'amb' : 'neg'}">${v}/10</span>`;
  const line = (label, fn) => `<tr><td class="l mut">${label}</td>${rows.map((x, i) => `<td>${fn(x, A[i])}</td>`).join('')}</tr>`;
  const pc = v => isNum(v) ? num(v * 100, 1) + '%' : '–';
  const rotRank = s => { const i = (V().rotation?.ranking || []).findIndex(z => z.symbol === s); return i >= 0 ? '#' + (i + 1) : '–'; };
  el.innerHTML = pick + `<div class="tbl"><table><thead><tr><th class="l"></th>${rows.map(x => `<th><span class="sym click" onclick="WS.showStock('${esc(x.s)}')">${esc(x.s)}</span><div class="c-name">${esc((x.r.name || '').slice(0, 26))}</div><span class="chip" style="cursor:pointer" onclick="WSR.cmpToggle('${esc(x.s)}')">remove</span></th>`).join('')}</tr></thead><tbody>
    ${line('Verdict', (x, a) => `<span class="${a.vcls === 'good' ? 'pos' : a.vcls === 'bad' ? 'neg' : 'amb'}" style="font-size:11px">${esc(a.verdict)}</span>`)}
    ${line('Business quality', (x, a) => sc(a.qs))}${line('Price (value)', (x, a) => sc(a.vs))}${line('Share price trend', (x, a) => sc(a.ts))}${line('Safety', (x, a) => sc(a.ss))}
    ${line('Price', x => num(x.r.t?.close, 2))}${line('Company value', x => isNum(x.r.f?.mcap) ? '₹' + Math.round(x.r.f.mcap / 1e7).toLocaleString('en-IN') + ' Cr' : '–')}
    ${line('P/E · sector', x => `${num(x.r.f?.pe, 1)} · ${num(x.r.f?.sector_pe, 1)}`)}${line('ROE', x => pc(x.r.f?.roe))}
    ${line('Debt / equity', x => isNum(x.r.f?.de) ? num(x.r.f.de / 100, 2) + 'x' : '–')}${line('Profit growth', x => pc(x.r.f?.eps_g))}${line('Sales growth', x => pc(x.r.f?.rev_g))}
    ${line('Net margin', x => pc(x.r.f?.npm))}${line('Promoter holding', x => pc(x.r.f?.promoter))}${line('Dividend, 12 months', (x, a) => a.ttm ? '₹' + num(a.ttm, 2) + (a.yld ? ` (${num(a.yld * 100, 1)}%)` : '') : 'none')}
    ${line('Return 1Y · 3Y/yr · 5Y/yr', (x, a) => [a.c1, a.c3, a.c5].map(v => v == null ? '–' : num(v * 100, 0) + '%').join(' · '))}
    ${line('Relative strength', x => x.r.t?.rs ?? '–')}${line('Above 200-day average', x => isNum(x.r.t?.s200) ? (x.r.t.close > x.r.t.s200 ? '<span class="pos">yes</span>' : '<span class="neg">no</span>') : '–')}
    ${line('Momentum rank (rotation)', x => rotRank(x.s))}${line('Long-term screen', (x, a) => a.ltc ? '<span class="pos">passes</span>' : '<span class="dim">no</span>')}
    ${line('Report', x => `<span class="chip" style="cursor:pointer" onclick="WSR.print('${esc(x.s)}')">⎙ PDF</span>`)}
    </tbody></table></div>
    <div class="card" style="margin-top:10px"><div class="mut">Growth of ₹100 over 5 years (price only)</div><div class="chart" id="cmp-chart" style="height:260px"></div>
      <div class="legend">${rows.map((x, i) => `<span><i style="background:${['#3ccf91', '#5aa9ff', '#f5a524'][i]}"></i>${esc(x.s)}</span>`).join('')}</div></div>`;
  const start = Math.max(...rows.map(x => x.h && x.h.t.length ? x.h.t[0] : 0));
  const ser = rows.map((x, i) => { const h = x.h; if (!h) return null; const k = h.t.findIndex(d => d >= start); if (k < 0) return null; const b = h.c[k];
    return {data: h.t.slice(k).filter((_, j) => j % 5 === 0).map((d, j) => ({time: d * 86400, value: +(h.c[k + j * 5] / b * 100).toFixed(2)})), color: ['#3ccf91', '#5aa9ff', '#f5a524'][i], last: true}; }).filter(Boolean);
  if (ser.length) W.lineChart(document.querySelector('#cmp-chart'), ser, 260);
  wire();
  function wire() {}
}
document.addEventListener('click', e => {
  if (e.target && e.target.id === 'cmp-add') { const v = (document.querySelector('#cmp-in').value || '').trim().toUpperCase(); if (v && W.bySym(v)) cmpToggle(v); }
});

if (window.WSX) WSX.cmp = cmp;
window.WSR = {print: printReport, build, assess, scorecard, cmp, cmpToggle, cmpList, sectorMix};
})();
