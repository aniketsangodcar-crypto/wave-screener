/* Wave Screener — results & dividend calendar (Calendar tab) and the yearly tax summary PDF. */
(() => {
const W = window.WS, {esc, num, isNum} = W.h;
const V = () => W.D().v2 || {};
const R = x => isNum(x) ? '₹' + Math.round(x).toLocaleString('en-IN') : 'n/a';
const SG = x => (x < 0 ? '−' : '+') + R(Math.abs(x));
const iso = ts => { const d = new Date(ts * 1000 + 19800 * 1000); return d.toISOString().slice(0, 10); };   // IST calendar day

/* ---------------- calendar ---------------- */
const CAL = {off: 0, scope: 'mine'};
function mine() {
  const v = V(), m = {};
  const tag = (s, t) => { (m[s] = m[s] || new Set()).add(t); };
  (v.rotation?.holdings || []).forEach(h => tag(h.symbol, 'Rotation'));
  (v.longterm?.holdings || []).forEach(h => tag(h.symbol, 'Long-term'));
  ((v.rotation?.pending || {}).orders?.buy || []).forEach(x => tag(x.symbol, 'Rotation (buying)'));
  ((v.longterm?.pending || {}).orders?.buy || []).forEach(x => tag(x.symbol, 'Long-term (buying)'));
  ((window.WSR && WSR.cmpList()) || []).forEach(s => tag(s, 'Compare list'));
  return m;
}
function events() {
  const my = mine(), out = [];
  (W.D().stocks || []).forEach(r => {
    const f = r.f || {}, own = my[r.symbol];
    if (CAL.scope === 'mine' && !own) return;
    if (isNum(f.res) && f.res > 0) out.push({d: iso(f.res), s: r.symbol, n: r.name, k: 'r', own, txt: 'Results'});
    if (isNum(f.exd) && f.exd > 0) out.push({d: iso(f.exd), s: r.symbol, n: r.name, k: 'd', own,
      txt: 'Ex-dividend' + (isNum(f.div) ? ` · ₹${num(f.div, 2)}/yr` : '') + (isNum(f.div_yield) ? ` (${num(f.div_yield, 1)}%)` : '')});
  });
  return out.sort((a, b) => a.d.localeCompare(b.d) || a.s.localeCompare(b.s));
}
function cal() {
  const el = document.querySelector('#p-cal'), now = new Date(), base = new Date(now.getFullYear(), now.getMonth() + CAL.off, 1);
  const y = base.getFullYear(), mo = base.getMonth(), today = now.toLocaleDateString('en-CA');
  const ev = events(), key = `${y}-${String(mo + 1).padStart(2, '0')}`;
  const byDay = {}; ev.filter(e => e.d.startsWith(key)).forEach(e => (byDay[e.d] = byDay[e.d] || []).push(e));
  const first = (new Date(y, mo, 1).getDay() + 6) % 7, days = new Date(y, mo + 1, 0).getDate();
  const cells = [];
  for (let i = 0; i < first; i++) cells.push('<div class="dc off"></div>');
  for (let d = 1; d <= days; d++) {
    const ds = `${key}-${String(d).padStart(2, '0')}`, list = byDay[ds] || [];
    cells.push(`<div class="dc${ds === today ? ' today' : ''}"><div class="dn">${d}</div>${list.slice(0, 5).map(e =>
      `<span class="ev ${e.k}${e.own ? ' mine' : ''}" title="${esc(e.s)} · ${esc(e.txt)}${e.own ? ' · ' + esc([...e.own].join(', ')) : ''}" onclick="WS.showStock('${esc(e.s)}')">${e.k === 'r' ? 'R' : 'D'} ${esc(e.s)}</span>`).join('')}${list.length > 5 ? `<span class="dim">+${list.length - 5} more</span>` : ''}</div>`);
  }
  const upcoming = ev.filter(e => e.d >= today).slice(0, 60);
  const past = ev.filter(e => e.d < today && e.d >= new Date(Date.now() - 30 * 864e5).toISOString().slice(0, 10)).slice(-20).reverse();
  const row = e => `<tr class="click" onclick="WS.showStock('${esc(e.s)}')"><td>${esc(e.d)}</td><td class="l"><span class="sym">${esc(e.s)}</span><div class="c-name">${esc((e.n || '').slice(0, 30))}</div></td>
    <td class="l"><span class="ev ${e.k}" style="display:inline-block">${esc(e.txt)}</span></td><td class="l dim">${e.own ? esc([...e.own].join(', ')) : ''}</td></tr>`;
  el.innerHTML = `<div class="controls"><span class="chip" id="cal-prev">‹</span><b style="min-width:150px;text-align:center">${base.toLocaleDateString('en-IN', {month: 'long', year: 'numeric'})}</b><span class="chip" id="cal-next">›</span>
      <span class="chip${CAL.scope === 'mine' ? ' on' : ''}" data-sc="mine">Books + compare list</span><span class="chip${CAL.scope === 'all' ? ' on' : ''}" data-sc="all">All stocks</span>
      <span class="dim">R = quarterly results · D = ex-dividend (buy before this date to get the dividend)</span></div>
    <div class="calg">${['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map(d => `<div class="dh">${d}</div>`).join('')}${cells.join('')}</div>
    <div class="grid g2" style="margin-top:12px"><div><h2>Coming up <span class="hint">${CAL.scope === 'mine' ? 'what the books hold, are buying, or you are comparing' : 'all stocks'}</span></h2>
      <div class="tbl"><table><thead><tr><th>Date</th><th class="l">Stock</th><th class="l">Event</th><th class="l">Why it's here</th></tr></thead><tbody>${upcoming.map(row).join('') || '<tr><td colspan="4" class="empty">No dates announced yet.</td></tr>'}</tbody></table></div></div>
      <div><h2>Last 30 days</h2><div class="tbl"><table><thead><tr><th>Date</th><th class="l">Stock</th><th class="l">Event</th><th class="l">Why it's here</th></tr></thead><tbody>${past.map(row).join('') || '<tr><td colspan="4" class="empty">Nothing in the last 30 days.</td></tr>'}</tbody></table></div></div></div>
    <div class="dim" style="font-size:11px;margin-top:8px">Dates come from Yahoo Finance and are often estimates until the company confirms them; check the exchange filing for the final date. Results dates fill in as company data refreshes (weekly).</div>`;
  el.querySelector('#cal-prev').onclick = () => { CAL.off--; cal(); };
  el.querySelector('#cal-next').onclick = () => { CAL.off++; cal(); };
  el.querySelectorAll('[data-sc]').forEach(c => c.onclick = () => { CAL.scope = c.dataset.sc; cal(); });
}

/* ---------------- tax summary ---------------- */
const fyName = y => `FY ${y}-${String((+y + 1) % 100).padStart(2, '0')}`;
const fyOf = d => { const x = new Date(d + 'T00:00:00'); return x.getMonth() >= 3 ? x.getFullYear() : x.getFullYear() - 1; };
function taxOn(st, lt, rules) {
  /* Indian listed-equity rules: short-term losses offset short- then long-term gains; long-term losses offset long-term gains only */
  let s = st, l = lt;
  if (s < 0) { l += s; s = 0; }
  const ltTaxable = Math.max(0, l - rules.ltcg_exempt);
  return {stcg: st, ltcg: lt, tax: Math.max(0, s) * rules.stcg + ltTaxable * rules.ltcg, used: Math.min(Math.max(l, 0), rules.ltcg_exempt)};
}
function bookYears(L) {
  const trades = L.trades_all || L.trades || [], by = {};
  trades.forEach(t => { const y = fyOf(t.exit_date); (by[y] = by[y] || {st: 0, lt: 0, n: 0, list: []}); const k = t.days > 365 ? 'lt' : 'st'; by[y][k] += t.pnl; by[y].n++; by[y].list.push(t); });
  return by;
}
function taxReport() {
  const v = V(), win = window.open('', '_blank');
  const rules = v.longterm?.tax_rules || v.rotation?.tax_rules || {stcg: 0.2, ltcg: 0.125, ltcg_exempt: 125000};
  const books = [['₹5L momentum rotation', v.rotation || {}], ['₹5L long-term book', v.longterm || {}]];
  const curFY = fyOf(new Date().toISOString().slice(0, 10));
  const allYears = new Set([curFY]); books.forEach(([, L]) => Object.keys(bookYears(L)).forEach(y => allYears.add(+y)));
  const years = [...allYears].sort((a, b) => b - a);
  const today = new Date();
  const openRows = L => (L.holdings || []).map(h => { const days = Math.floor((today - new Date(h.entry_date + 'T00:00:00')) / 864e5);
    return {...h, days, lt: days > 365, toLt: Math.max(0, 366 - days)}; });
  let combined = '';
  const sec = years.map(y => {
    const per = books.map(([n, L]) => { const b = bookYears(L)[y] || {st: 0, lt: 0, n: 0, list: []}; return {n, b, t: taxOn(b.st, b.lt, rules)}; });
    const cs = per.reduce((a, x) => a + x.b.st, 0), cl = per.reduce((a, x) => a + x.b.lt, 0), ct = taxOn(cs, cl, rules);
    return `<section><h2>${fyName(y)}${y === curFY ? ' · so far (year runs to 31 March)' : ''}</h2>
      <table><tr><th>Book</th><th>Sales</th><th>Short-term gain</th><th>Long-term gain</th><th>Tax if separate people</th></tr>
      ${per.map(x => `<tr><td>${esc(x.n)}</td><td>${x.b.n}</td><td>${SG(x.b.st)}</td><td>${SG(x.b.lt)}</td><td>${R(x.t.tax)}</td></tr>`).join('')}
      <tr style="font-weight:700"><td>Both books, one person</td><td>${per.reduce((a, x) => a + x.b.n, 0)}</td><td>${SG(cs)}</td><td>${SG(cl)}</td><td>${R(ct.tax)}</td></tr></table>
      <div class="muted small">Short-term (held 12 months or less) taxed at ${num(rules.stcg * 100, 1)}%; long-term at ${num(rules.ltcg * 100, 1)}% above ${R(rules.ltcg_exempt)} a year (one exemption per person, so it is shared if both books were yours). Losses: short-term losses offset short- then long-term gains; long-term losses only long-term gains. 4% cess and surcharge not included.</div>
      ${per.some(x => x.b.list.length) ? `<table style="margin-top:6px"><tr><th>Book</th><th>Stock</th><th>Bought</th><th>Sold</th><th>Days</th><th>Type</th><th>Gain</th></tr>
        ${per.flatMap(x => x.b.list.map(t => `<tr><td>${esc(x.n.replace('₹5L ', ''))}</td><td>${esc(t.symbol)}</td><td>${esc(t.entry_date)}</td><td>${esc(t.exit_date)}</td><td>${t.days}</td><td>${t.days > 365 ? 'Long' : 'Short'}</td><td>${SG(t.pnl)}</td></tr>`)).join('')}</table>` : '<div class="muted">No sales in this year.</div>'}
    </section>`;
  }).join('');
  const open = books.map(([n, L]) => { const rows = openRows(L); if (!rows.length) return '';
    const st = rows.filter(r => !r.lt).reduce((a, r) => a + r.pnl, 0), lt = rows.filter(r => r.lt).reduce((a, r) => a + r.pnl, 0);
    return `<section><h2>${esc(n)} · gains not yet taxed (still held)</h2>
      <div>If everything were sold today: short-term ${SG(st)}, long-term ${SG(lt)}. Holding a stock past 12 months moves its gain from ${num(rules.stcg * 100, 0)}% to ${num(rules.ltcg * 100, 1)}%.</div>
      <table style="margin-top:6px"><tr><th>Stock</th><th>Bought</th><th>Days held</th><th>Open gain</th><th>Becomes long-term in</th></tr>
      ${rows.sort((a, b) => a.toLt - b.toLt).map(r => `<tr><td>${esc(r.symbol)}</td><td>${esc(r.entry_date)}</td><td>${r.days}</td><td>${SG(r.pnl)}</td><td>${r.lt ? 'already long-term' : r.toLt + ' days'}</td></tr>`).join('')}</table></section>`; }).join('');
  const paid = books.map(([n, L]) => (L.taxes || []).map(t => `<tr><td>${esc(n)}</td><td>${esc(t.fy)}</td><td>${R(t.stcg)}</td><td>${R(t.ltcg)}</td><td>${R(t.tax)}</td></tr>`).join('')).join('');
  const html = `<!doctype html><html><head><meta charset="utf-8"><title>Wave Screener tax summary ${new Date().toISOString().slice(0, 10)}</title><style>
  @page{size:A4;margin:14mm}body{font:12px/1.5 -apple-system,Segoe UI,Roboto,Arial,sans-serif;color:#1d1d1f;margin:0;padding:18px;max-width:820px}
  h1{font-size:22px;margin:0}h2{font-size:14px;margin:18px 0 6px;padding-bottom:3px;border-bottom:2px solid #1d1d1f;text-transform:uppercase;letter-spacing:.05em}
  table{width:100%;border-collapse:collapse}td,th{padding:4px 6px;border-bottom:1px solid #eee;text-align:left}.muted{color:#777}.small{font-size:10px}
  section{break-inside:avoid}.noprint{margin-bottom:10px}@media print{.noprint{display:none}body{padding:0}}</style></head><body>
  <div class="noprint"><button onclick="print()" style="padding:6px 14px">Save as PDF / Print</button></div>
  <div class="muted">WAVE SCREENER · CAPITAL GAINS SUMMARY · ${esc(today.toLocaleDateString('en-IN', {day: 'numeric', month: 'long', year: 'numeric'}))}</div><h1>Tax summary for both paper books</h1>
  <p class="muted">The books are paper portfolios, so no tax is actually due. This shows what the trades would mean for a real investor in India, to judge the strategy after tax.</p>
  ${sec}${open}
  ${paid ? `<section><h2>Tax already deducted inside the books</h2><table><tr><th>Book</th><th>Year</th><th>Short-term</th><th>Long-term</th><th>Tax</th></tr>${paid}</table>
    <div class="muted small">The books pay each year's tax from their own cash every April, so their returns are already after tax.</div></section>` : ''}
  <div class="muted small" style="margin-top:16px">Not tax advice. Rates as per the July 2024 budget for listed equity with STT paid. Dividends (taxed at your slab rate) and interest on idle cash are not included. Confirm with a chartered accountant.</div>
  <script>setTimeout(() => { try { print(); } catch (e) {} }, 600);<\/script></body></html>`;
  if (win) { win.document.open(); win.document.write(html); win.document.close(); }
}

if (window.WSX) WSX.cal = cal;
window.WSE = {cal, taxReport, events, taxOn};
})();
