/* Wave Desk: one list, one page per stock. Reads only db/ (built by hub/build.py) and the 5-year price files. */
(() => {
const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const has = x => typeof x === 'number' && isFinite(x);
const fmt = (x, d = 0) => has(x) ? x.toLocaleString('en-IN', {minimumFractionDigits: d, maximumFractionDigits: d}) : '–';
const rs = x => '₹' + fmt(x, has(x) && Math.abs(x) < 1000 ? 2 : 0);
const pc = (x, d = 1) => has(x) ? (x > 0 ? '+' : x < 0 ? '−' : '') + fmt(Math.abs(x), d) + '%' : '–';
const dir = x => !has(x) || x === 0 ? '' : x > 0 ? 'up' : 'down';
const crore = x => !has(x) ? '–' : Math.abs(x) >= 1e5 ? '₹' + fmt(x / 1e5, 2) + ' lakh Cr' : '₹' + fmt(x) + ' Cr';
const tone = v => ({'Buy': 'g', 'Buy in parts': 'g', 'Hold': 'g', 'Avoid': 'b', 'Wait for a dip': 'w', 'Watch': 'w'}[v] || '');
const HIST = location.hostname.endsWith('github.io')
  ? `https://raw.githubusercontent.com/${location.hostname.split('.')[0]}/${location.pathname.split('/')[1]}/history/h/` : 'h/';
const phone = matchMedia('(max-width:900px)');
const store = {get: () => { try { return JSON.parse(localStorage.getItem('saved') || '[]'); } catch { return []; } },
  set: a => { try { localStorage.setItem('saved', JSON.stringify(a)); } catch {} }};
let saved = store.get(), L = [], META = {}, view = [], shown = 0, filter = 'best', cur = null, books = null, chart = null, listY = 0;

/* ---------- list ---------- */
const FILTERS = [
  ['best', 'Ready now', r => r.best, 'Rated Buy or Hold and passing at least two of the five checks, or passing four'],
  ['nh', 'Strong, near high', r => r.nh, 'A strong business trading within 10% of its 52-week high: the combination that did best in our check'],
  ['sb', 'Strong businesses', r => r.sb, 'Return on capital 15%+, sales up over 3 years, cash from operations at least 0.8× profit, no red flags, ₹1,000 Cr or more; whatever the price trend'],
  ['breakout', 'Breaking out', r => r.c[1] === '+' && r.v !== 'Avoid', 'A live price pattern, and not rated Avoid'],
  ['value', 'Good value', r => r.c[2] !== '-' && r.c[3] === '+', 'Passes the value check without a quality failure'],
  ['early', 'Early growth', r => r.c[4] === '+', 'Smaller companies on the possible-multibagger list. Higher risk'],
  ['saved', 'Saved', r => saved.includes(r.s), ''], ['all', 'All stocks', () => true, '']];
const five = c => `<span class="five" role="img" aria-label="${[...c].filter(x => x === '+').length} of 5 checks passed">${[...c].map(x => `<i class="${{'+': 'g', '-': 'b', '.': 'n'}[x] || ''}"></i>`).join('')}</span>`;
const ABC = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz';
const path = (a, w, h) => { const v = a.filter(has), lo = Math.min(...v), sp = Math.max(...v) - lo || 1;
  return a.map((y, i) => has(y) ? `${(i * w / (a.length - 1)).toFixed(1)},${(h - 2 - (y - lo) / sp * (h - 4)).toFixed(1)}` : '').join(' '); };
const spark = s => { if (!s) return '<svg></svg>'; const a = [...s].map(c => ABC.indexOf(c));
  return `<svg class="sp" viewBox="0 0 62 30" aria-hidden="true"><polyline points="${path(a, 62, 30)}" stroke="var(--${a.at(-1) >= a[0] ? 'up' : 'down'})"/></svg>`; };
const row = r => `<a class="row" href="#${encodeURIComponent(r.s)}" data-s="${esc(r.s)}"${r.s === cur ? ' aria-current="true"' : ''}><span class="nm">${esc(r.n)}</span>${spark(r.sp)}
  <span class="p">${rs(r.px)}</span><span class="sub"><span class="v ${tone(r.v)}">${esc(r.v)}</span>${five(r.c)}</span><span class="c ${dir(r.chg)}">${pc(r.chg)}</span></a>`;
function draw() {
  const q = $('#q').value.trim().toLowerCase(), f = FILTERS.find(x => x[0] === filter), k = $('#sort').value;
  if (q) { const hit = r => { const s = r.s.toLowerCase(), n = r.n.toLowerCase(); return s === q ? 4 : s.startsWith(q) || n.startsWith(q) ? 3 : n.includes(' ' + q) ? 2 : s.includes(q) || n.includes(q) ? 1 : 0; };
    view = L.map(r => [hit(r), r]).filter(x => x[0]).sort((a, b) => b[0] - a[0] || (b[1].mcap || 0) - (a[1].mcap || 0)).map(x => x[1]);
  } else {
    view = L.filter(f[2]);
    if (k === 's') view = [...view].sort((a, b) => a.n.localeCompare(b.n));
    else if (k !== 'best') { const s = k === 'pe' ? 1 : -1, bad = r => !has(r[k]) || (k === 'pe' && r.pe <= 0); view = [...view].sort((a, b) => bad(a) - bad(b) || s * (a[k] - b[k])); }
  }
  $('#count').textContent = `${fmt(view.length)} ${view.length === 1 ? 'stock' : 'stocks'}${q ? ' found' : ''}`;
  $('#count').title = q ? '' : f[3]; shown = 0;
  $('#rows').innerHTML = view.length ? '' : `<p class="empty">${q ? 'No NSE stock matches that name or symbol.' : filter === 'saved' ? 'Nothing saved yet. Open a stock and choose Save to keep it here.' : 'No stock meets this today.'}</p>`;
  more();
  $('#filters').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', !q && b.dataset.f === filter));
}
const top0 = () => phone.matches ? scrollTo(0, 0) : $('#list').scrollTop = 0;
function more() { if (shown >= view.length) return; $('#rows').insertAdjacentHTML('beforeend', view.slice(shown, shown + 60).map(row).join('')); shown += 60; }

/* ---------- one stock ---------- */
const MARK = {1: '<svg class="mk" viewBox="0 0 18 18"><circle cx="9" cy="9" r="9" fill="#0a7a55"/><path d="M5 9.3l2.8 2.8L13 6.5" fill="none" stroke="#fff" stroke-width="2"/></svg><span class="sr">Good:</span>',
  0: '<svg class="mk" viewBox="0 0 18 18"><circle cx="9" cy="9" r="8" fill="none" stroke="#8592a8" stroke-width="2"/></svg><span class="sr">Neutral:</span>',
  '-1': '<svg class="mk" viewBox="0 0 18 18"><circle cx="9" cy="9" r="9" fill="#c0372c"/><path d="M6 6l6 6M12 6l-6 6" stroke="#fff" stroke-width="2"/></svg><span class="sr">Poor:</span>'};
/* ---------- one level deeper: six checks, where the gain came from, what the price assumes ---------- */
const SIX = {roce: 'Return on capital', cash: 'Cash vs profit', debt: 'Debt', margin: 'Margin trend', pledge: 'Promoter pledge', price: 'Price vs sector'};
const sixVal = (k, v) => !has(v) ? '' : ({roce: fmt(v, 1) + '%', cash: fmt(v, 2) + '× profit', debt: fmt(v, 2) + '× equity',
  margin: (v >= 0 ? '+' : '−') + fmt(Math.abs(v), 1) + ' pts', pledge: fmt(v, 1) + '%', price: fmt(v, 2) + '× sector P/E'}[k] || fmt(v, 2));
const sixMark = p => p === true ? MARK[1] : p === false ? MARK[-1] : MARK[0];
function deeper(dp) {
  const g = dp.g || {}, ck = dp.ck || [];
  const box = (t, x, sub) => `<div><span>${t}</span><b class="${dir(x)}">${pc(x)}</b>${sub ? `<small class="soft">${esc(sub)}</small>` : ''}</div>`;
  return `<section class="b deeper"><h2>One level deeper: ${dp.of ? `${dp.sc} of ${dp.of} checks look strong` : 'not enough data for the checks'}</h2>
    <ul class="checks six">${ck.map(([k, p, v, note]) => `<li>${sixMark(p)}<b>${SIX[k] || esc(k)}</b><span>${p === 'n/a' ? 'Not used for lenders' : esc(sixVal(k, v))}${note ? ` <span class="soft">· ${esc(note)}</span>` : ''}${p === null || p === undefined ? ' <span class="soft">· unknown, not counted</span>' : ''}</span></li>`).join('')}</ul>
    <h3>Where the 12-month move came from</h3>${g.meaningful ? `<div class="nums gain">${box('Share price', g.price_change_pct)}${box('Profit growth', g.profit_growth_pct, g.profit_window ? 'profit ' + g.profit_window : '')}${box('Change in P/E', g.pe_change_pct, 'what the market pays per rupee of profit')}${has(g.dividend_yield_pct) ? box('Dividends', g.dividend_yield_pct, 'current yield') : ''}</div>
      <p>${esc(g.summary)}</p>` : `<p class="soft">${esc(g.reason || 'Not available')}.</p>`}
    ${dp.co ? `<h3>What the share price is counting on</h3><p>${esc(dp.co)}</p>` : ''}
    <p class="soft" style="font-size:14px">Rules of thumb, not a rating. <a href="#/lists">How the checks work</a>.</p></section>`;
}

function ruler(d) {                                       // one line from the year's low to high, with every level on it
  const p = d.plan || {}, f = d.fair || {}, pts = [[p.stop, 'Stop', '#c0372c'], [p.entry, 'Entry', '#14284b'], [p.target, 'Target', '#0a7a55'], [f.base, 'Fair value', '#8a5a00']].filter(x => has(x[0]));
  if (!has(d.lo) || !has(d.hi) || d.hi <= d.lo) return '';
  const all = [d.lo, d.hi, d.px, ...pts.map(x => x[0]).filter(v => v < d.hi * 1.6 && v > d.lo * .5)], lo = Math.min(...all), hi = Math.max(...all), W = phone.matches ? 340 : 800, x = v => 6 + (Math.max(lo, Math.min(hi, v)) - lo) / (hi - lo) * (W - 12);
  const last = []; const lab = pts.filter(q => q[0] >= lo && q[0] <= hi).sort((a, b) => a[0] - b[0]).map(([v, n, c]) => { const X = x(v), w = (n.length + 7) * 6.6, cx = Math.max(w / 2, Math.min(W - w / 2, X));
    let l = last.findIndex(e => cx - w / 2 > e + 6); if (l < 0) l = last.length; last[l] = cx + w / 2;
    return `<line x1="${X}" x2="${X}" y1="42" y2="${64 + l * 18}" stroke="${c}" stroke-width="2"/><text x="${cx}" y="${77 + l * 18}" text-anchor="middle" style="fill:${c}">${n} ${rs(v)}</text>`; }).join('');
  const deep = last.length, H = 60 + deep * 18, nx = x(d.px), nw = 46;
  return `<svg class="ruler" viewBox="0 0 ${W} ${H}" role="img" aria-label="Price now ${rs(d.px)}, year low ${rs(d.lo)}, year high ${rs(d.hi)}">
    <rect x="${x(d.lo)}" y="42" width="${x(d.hi) - x(d.lo)}" height="8" rx="4" fill="#d9dfe9"/>${lab}
    <circle cx="${nx}" cy="46" r="8" fill="#f0a51e" stroke="#fff" stroke-width="2"/><text x="${Math.max(nw, Math.min(W - nw, nx))}" y="30" text-anchor="middle" style="font-weight:700">Now ${rs(d.px)}</text>
    <text x="0" y="12" style="fill:#566179">Year's low ${rs(d.lo)}</text><text x="${W}" y="12" text-anchor="end" style="fill:#566179">Year's high ${rs(d.hi)}</text></svg>`;
}
const FIN = [['sales', 'Sales', crore, '#2f5fa8'], ['profit', 'Net profit', crore, '#2f5fa8'], ['cash', 'Cash from operations', crore, '#2f5fa8'], ['roce', 'Return on capital', x => fmt(x) + '%', '#0a7a55'], ['debt', 'Borrowings', crore, '#8592a8'], ['owner', 'Promoter holding', x => fmt(x, 1) + '%', '#8592a8']];
function fins(f, at) {
  return FIN.filter(([k]) => f[k]).map(([k, n, show, col]) => { const a = f[k], v = a.filter(has), hi = Math.max(0, ...v), lo = Math.min(0, ...v), sp = hi - lo || 1, w = 240 / a.length, y = z => 4 + (hi - z) / sp * 76;
    const i = at ?? a.length - 1;
    return `<div class="fin"><h3>${n}, ${f.y[i]}</h3><div class="n">${has(a[i]) ? show(a[i]) : 'Not reported'}</div><svg viewBox="0 0 240 84" preserveAspectRatio="none" aria-hidden="true">${a.map((z, j) =>
      `${has(z) ? `<rect x="${j * w + 1.5}" width="${w - 3}" y="${Math.min(y(z), y(0))}" height="${Math.max(1.5, Math.abs(y(z) - y(0)))}" fill="${z < 0 ? '#c0372c' : col}" opacity="${j === i ? 1 : .38}"/>` : ''}<rect data-y="${j}" x="${j * w}" y="0" width="${w}" height="84" fill="transparent"/>`).join('')}</svg>
      <div class="yrs"><span>${f.y[0]}</span><span>${f.y.at(-1)}</span></div></div>`; }).join('');
}

/* ---------- stock page pieces ---------- */
let BK = null;
function snow(sides) {
  const C = 160, R = 108, pt = (i, r) => { const t = (-90 + i * 72) * Math.PI / 180; return [C + r * Math.cos(t), C + r * Math.sin(t)]; };
  const ring = f => sides.map((_, i) => pt(i, R * f).map(x => x.toFixed(1)).join(',')).join(' ');
  const A = sides.map(([k, pass, checked, total], i) => { const r = checked ? R * pass / checked : 0, [x, y] = pt(i, r), [lx, ly] = pt(i, R + 24);
    return {k, x, y, lx, ly, anc: Math.abs(lx - C) < 10 ? 'middle' : lx > C ? 'start' : 'end', full: checked === total, sc: checked ? (checked === total ? `${pass} of ${total}` : `${pass} of ${checked} checked`) : 'not checked'}; });
  return `<svg class="st-radar" viewBox="-78 -8 476 326" role="img" aria-label="${A.map(a => a.k + ' ' + a.sc).join(', ')}">
    <g fill="none" stroke="#EFECE3"><polygon points="${ring(.5)}"/><polygon points="${ring(1)}"/>${sides.map((_, i) => { const [x, y] = pt(i, R); return `<line x1="${C}" y1="${C}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}"/>`; }).join('')}</g>
    <polygon points="${A.map(a => a.x.toFixed(1) + ',' + a.y.toFixed(1)).join(' ')}" fill="rgba(11,122,75,.16)" stroke="#0B7A4B" stroke-width="2" stroke-linejoin="round"/>
    ${A.map(a => `<circle cx="${a.x.toFixed(1)}" cy="${a.y.toFixed(1)}" r="4.5" fill="${a.full ? '#0B7A4B' : '#fff'}" stroke="#0B7A4B" stroke-width="2"/>
      <text x="${a.lx.toFixed(1)}" y="${(a.ly - 2).toFixed(1)}" text-anchor="${a.anc}" class="k">${a.k}</text><text x="${a.lx.toFixed(1)}" y="${(a.ly + 13).toFixed(1)}" text-anchor="${a.anc}" class="s">${a.sc}</text>`).join('')}</svg>`;
}
const r0 = x => '₹' + fmt(x, 0);
function brokerStrip(d, calls) {
  const a = d.an, vals = [d.px, ...calls.map(c => c.target), ...(a ? [a.lo, a.hi, a.mid] : [])].filter(has);
  if (vals.length < 2) return '';
  const lo = Math.min(...vals), hi = Math.max(...vals), pad = (hi - lo) * .08 || hi * .05, W = 1000, x = v => 30 + (v - lo + pad) / (hi - lo + 2 * pad) * (W - 60);
  const col = {Buy: '#0B7A4B', Hold: '#8A5200', Sell: '#B42318'}, lanes = [];
  const icons = [...calls].sort((p, q) => p.target - q.target).map(c => { const X = x(c.target); let l = lanes.findIndex(e => X - e > 34); if (l < 0) l = lanes.length; lanes[l] = X;
    const dt = new Date(c.iso).toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric'}), y = 22 + l * 34;
    return `<a class="st-brk" href="${/^https:\/\//.test(c.link) ? esc(c.link) : '#'}" target="_blank" rel="noopener" style="left:${(X / W * 100).toFixed(2)}%;top:${y - 14}px;--c:${col[c.rating]}"
      aria-label="${esc(c.broker)}, ${c.rating}, target ${rs(c.target)}, ${dt}"><span>${esc(c.code)}</span><em>${esc(c.broker)} · ${c.rating}<br>${r0(c.target)} target · ${dt}</em></a>
      <i class="st-stem" style="left:${(X / W * 100).toFixed(2)}%;top:${y + 14}px;height:${Math.max(0, 22 + lanes.length * 34 + 6 - y - 14)}px;--c:${col[c.rating]}"></i>`; });
  const base = 22 + Math.max(1, lanes.length) * 34 + 6, P = v => (x(v) / W * 100).toFixed(2) + '%';
  return `<div class="st-bk" style="height:${base + 34}px"><div class="st-bkh"><span>${calls.length ? `${calls.length} broker${calls.length > 1 ? 's' : ''}, last 6 months` : 'No calls from our 8 brokers in the last 6 months'}</span><span>${calls.length ? 'tap an icon for the report' : ''}</span></div>
    ${a ? `<i class="st-rng" style="left:${P(a.lo)};width:calc(${P(a.hi)} - ${P(a.lo)});top:${base}px"></i><i class="st-avg" style="left:${P(a.mid)};top:${base - 3}px"></i>
      ${Math.abs(x(a.lo) - x(d.px)) > 90 ? `<span class="st-lbl" style="left:${P(a.lo)};top:${base + 12}px">${r0(a.lo)} low</span>` : ''}${Math.abs(x(a.hi) - x(d.px)) > 90 ? `<span class="st-lbl" style="left:${P(a.hi)};top:${base + 12}px">${r0(a.hi)} high</span>` : ''}<span class="st-lbl gold" style="left:${P(a.mid)};top:${base + 12}px">${fmt(a.n)} analysts avg ${r0(a.mid)}${Math.abs(x(a.lo) - x(d.px)) > 90 && Math.abs(x(a.hi) - x(d.px)) > 90 ? '' : ` · range ${r0(a.lo)}–${r0(a.hi)}`}</span>` : ''}
    <i class="st-now" style="left:${P(d.px)};top:24px;height:${base - 16}px"></i><span class="st-lbl now" style="left:${P(d.px)};top:${base + 12}px">now ${rs(d.px)}</span>${icons.join('')}</div>`;
}
function valueBar(d) {
  const f = d.fair || {}, a = d.an, vals = [d.px, f.bear, f.bull, a?.lo, a?.hi].filter(has);
  if (vals.length < 3) return '';
  const lo = Math.min(...vals) * .92, hi = Math.max(...vals) * 1.04, P = v => ((v - lo) / (hi - lo) * 100).toFixed(2) + '%';
  const bar = (t, l, r, c) => has(l) && has(r) ? `<div class="st-vb"><span>${t}</span><div><i style="left:${P(l)};width:calc(${P(r)} - ${P(l)});background:${c}"></i></div><small>${r0(l)}–${r0(r)}</small></div>` : '';
  return `<div class="st-val">${bar('Our cash-flow value', f.bear, f.bull, '#8C9AB0')}${a ? bar(`${fmt(a.n)} analysts`, a.lo, a.hi, '#D9A441') : ''}<i class="st-vnow" style="left:calc(150px + (100% - 250px) * ${((d.px - lo) / (hi - lo)).toFixed(4)})"><b>${r0(d.px)} now</b></i></div>`;
}
function miniBars(f, k1, k2, n1, n2, c1, c2, own) {
  const ys = f.y.slice(-5), A = f[k1]?.slice(-5) || [], B = f[k2]?.slice(-5) || [], top = Math.max(1, ...A.filter(has), ...B.filter(has));
  const tA = own ? Math.max(1, ...A.filter(has)) : top, tB = own ? Math.max(1, ...B.filter(has)) : top;
  if (!A.some(has) && !B.some(has)) return '';
  return `<div class="st-mb"><div class="st-mbb">${ys.map((y, i) => `<div><span><i style="height:${has(A[i]) ? Math.max(1, A[i] / tA * 100) : 0}%;background:${c1}" title="${n1} ${y}: ${crore(A[i])}"></i><i style="height:${has(B[i]) ? Math.max(1, Math.max(0, B[i]) / tB * 100) : 0}%;background:${c2}" title="${n2} ${y}: ${crore(B[i])}"></i></span><small>FY${String(y).slice(-2)}</small></div>`).join('')}</div>
    <div class="st-mbk"><span><i style="background:${c1}"></i>${n1}</span><span><i style="background:${c2}"></i>${n2}</span><small class="soft">${own ? 'each scaled to its own peak · ' : ''}latest ${crore(A.at(-1))} · ${crore(B.at(-1))}</small></div></div>`;
}

const get = u => fetch(u).then(r => r.ok ? r.json() : null).catch(() => null);
async function open(sym) {
  cur = sym; document.querySelectorAll('.row').forEach(a => a.toggleAttribute('aria-current', a.dataset.s === sym));
  const el = $('#stock'), id = encodeURIComponent(sym), v = '?v=' + encodeURIComponent(META.updated || '');
  if (chart) { chart.remove(); chart = null; }
  const [d, f] = await Promise.all([get(`db/s/${id}.json${v}`), get(`db/f/${id}.json${v}`)]);
  if (cur !== sym) return;
  if (!d) { el.innerHTML = `<div class="sheet"><div class="stick"><button class="back">‹ All stocks</button></div><p class="empty">${esc(sym)} is not in the list. It may be delisted or traded only on BSE. Search for another stock.</p></div>`; return; }
  document.title = `${d.n} · Wave Desk`;
  BK ||= await get('db/brokers.json' + v) || {s: {}};
  if (cur !== sym) return;
  const p = d.plan || {}, n = d.num || {}, a = d.an, g = d.dp?.g || {}, isS = saved.includes(sym), sv = `<button class="save" aria-pressed="${isS}">${isS ? 'Saved' : 'Save'}</button>`;
  const gain = p.target && p.entry ? (p.target / p.entry - 1) * 100 : null, loss = p.stop && p.entry ? (p.stop / p.entry - 1) * 100 : null;
  const sides = d.sides || [], rules = sides.flatMap(x => x[4].map(r => [x[0], ...r]));
  const tile = (k, val, sub, c = '') => val === '–' ? '' : `<div class="st-tile"><span>${k}</span><b class="${c}">${val}</b><small>${sub}</small></div>`;
  const tiles = [tile('Market value', crore(n.mcap), n.mcap >= 20000 ? 'large company' : n.mcap >= 5000 ? 'mid-sized company' : 'small company'),
    tile('P/E', fmt(n.pe, 1), has(n.spe) ? 'sector ' + fmt(n.spe, 1) : 'price ÷ profit'), tile('Return on capital', has(n.roce) ? fmt(n.roce, 0) + '%' : '–', 'ROCE, latest year'),
    tile('Debt to equity', d.dp?.ck?.some(c => c[0] === 'debt' && c[1] === 'n/a') ? '–' : fmt(n.de, 2), has(n.de) ? (n.de < 0.1 ? 'almost no debt' : n.de < 1 ? 'less debt than equity' : 'more debt than equity') : ''),
    tile('Dividend yield', has(n.dy) ? fmt(n.dy, 2) + '%' : '–', 'at today’s price'), tile('1-year return', pc(d.ret?.['1Y']), has(META.market?.y1) ? 'Nifty ' + pc(META.market.y1) : '', dir(d.ret?.['1Y']))].join('');
  /* rewards and risks come straight from the rules: passes and fails, in a fixed order of importance */
  const order = ['Health', 'Past', 'Value', 'Momentum', 'Dividend'], pick = ok => order.flatMap(k => rules.filter(r => r[0] === k && r[2] === ok)).slice(0, 4);
  const good = pick(1).map(r => `${r[1]} <span class="soft">· ${esc(r[3])}</span>`), bad = [...(d.warn || []).map(esc), ...pick(0).map(r => `Fails: ${esc(r[1].charAt(0).toLowerCase() + r[1].slice(1))} <span class="soft">· ${esc(r[3])}</span>`)].slice(0, 4);
  const side = x => { const [name, pass, checked, total] = x, full = checked === total;
    return `<span class="st-score ${!checked ? '' : pass / checked >= .67 ? 'g' : pass / checked >= .34 ? 'w' : 'b'}">${checked ? (full ? `${pass} of ${total}` : `${pass} of ${checked} checked`) : 'not checked'}</span>`; };
  const ruleList = x => `<ul class="st-rules">${x[4].map(([l, ok, val]) => `<li><i class="${ok === 1 ? 'y' : ok === 0 ? 'n' : 'u'}" aria-label="${ok === 1 ? 'Yes' : ok === 0 ? 'No' : 'Not checked'}">${ok === 1 ? '✓' : ok === 0 ? '✕' : '–'}</i><span>${esc(l)}</span><small>${ok === null ? 'not checked' : esc(val)}</small></li>`).join('')}</ul>`;
  const S = Object.fromEntries(sides.map(x => [x[0], x]));
  const card = (name, title, extra = '') => S[name] ? `<section class="st-card"><div class="st-ch"><h2>${title}</h2>${side(S[name])}</div>${extra}${ruleList(S[name])}${name === 'Value' ? '<p class="soft" style="font-size:13px">For reference: in our check, cheaper stocks did not do better, so this side no longer moves the lists.</p>' : ''}</section>` : '';
  el.innerHTML = `<div class="sheet st"><div class="stick"><button class="back">‹ All stocks</button>${sv}</div>
  <div class="st-head"><div><div class="st-kick">NSE: ${esc(sym)} · ${esc(d.sec)}${d.held ? ` · <b>In: ${d.held.map(esc).join(', ')}</b>` : ''}</div><h1>${esc(d.n)}</h1></div>
    <div class="st-px"><b>${rs(d.px)}</b><span class="${dir(d.chg)}">${pc(d.chg, 2)} · ${new Date(META.session).toLocaleDateString('en-GB', {day: 'numeric', month: 'short'})} close</span>${sv}</div></div>
  <div class="st-tiles">${tiles}</div>
  <div class="st-top">${sides.length ? `<section class="st-card st-snow"><div class="st-ch"><h2>Five sides</h2><small class="soft">six checks each</small></div>${snow(sides)}<p class="soft">Hollow point: only part of that side could be checked from our data.</p></section>` : ''}
    <div class="st-call"><div class="st-verdict"><span class="st-v ${tone(d.v)}">${esc(d.v)}</span><div><p>${esc(d.why)}</p><small class="soft">Verdict from our checks · not investment advice</small></div></div>
      <div class="st-rr"><section class="st-card"><h3 class="g">Going for it</h3><ul>${good.map(x => `<li><i class="y">✓</i><span>${x}</span></li>`).join('') || '<li class="soft">Nothing stands out yet.</li>'}</ul></section>
      <section class="st-card"><h3 class="b">Watch out for</h3><ul>${bad.map(x => `<li><i class="n">!</i><span>${x}</span></li>`).join('') || '<li class="soft">No failed checks.</li>'}</ul></section></div></div></div>
  <section class="st-card st-price"><div class="st-ch"><h2>Price${a || BK.s?.[sym] ? ' and what brokers expect' : ''}</h2><div class="seg" role="group" aria-label="Chart period">${['3M', '6M', '1Y', '5Y'].map(r => `<button data-r="${r}" aria-pressed="${r === '1Y'}">${r}</button>`).join('')}</div></div>
    ${brokerStrip(d, BK.s?.[sym] || [])}<div id="ohlc"></div><div id="chart"></div>
    ${d.ret ? `<div class="st-rets">${Object.entries({'1W': '1 week', '1M': '1 month', '3M': '3 months', '6M': '6 months', '1Y': '1 year'}).filter(([k]) => has(d.ret[k])).map(([k, t]) => `<div><span>${t}</span><b class="${dir(d.ret[k])}">${pc(d.ret[k])}</b></div>`).join('')}</div>` : ''}
    ${p.entry ? `<div class="st-plan"><span>Trade plan</span><div><small>Buy above</small><b>${rs(p.entry)}</b></div>${p.stop ? `<div><small>Stop</small><b class="down">${rs(p.stop)}</b><small>${pc(loss)}</small></div>` : ''}${p.target ? `<div><small>Target</small><b class="up">${rs(p.target)}</b><small>${pc(gain)}</small></div>` : ''}<p class="soft">${esc(p.note || '')}</p></div>` : ''}</section>
  <div class="st-grid">${card('Value', 'Value', valueBar(d))}${card('Past', 'Past performance', f ? miniBars(f, 'sales', 'profit', 'Sales', 'Net profit', '#C9D0DC', '#12161F', true) : '')}
    ${card('Health', 'Financial health', f ? miniBars(f, 'debt', 'cash', 'Borrowings', 'Cash from operations', '#E9C9C4', '#0B7A4B') : '')}<div class="st-col">${card('Momentum', 'Momentum')}${card('Dividend', 'Dividend')}</div></div>
  <div class="st-grid">${has(n.own) ? `<section class="st-card"><h2>Who owns it</h2><div class="st-own"><i style="width:${n.own}%"></i><i style="width:${n.inst || 0}%"></i><i style="flex:1"></i></div>
      <div class="st-ownk"><span><b>${fmt(n.own, 1)}%</b> promoters</span>${has(n.inst) ? `<span><b>${fmt(n.inst, 1)}%</b> institutions</span><span><b>${fmt(100 - n.own - n.inst, 1)}%</b> public and others</span>` : ''}</div></section>` : ''}
    ${g.meaningful ? `<section class="st-card"><h2>Where the 12-month move came from</h2><div class="st-gain"><div><span>Share price</span><b class="${dir(g.price_change_pct)}">${pc(g.price_change_pct)}</b></div><div><span>Profit growth</span><b class="${dir(g.profit_growth_pct)}">${pc(g.profit_growth_pct)}</b></div><div><span>Change in P/E</span><b class="${dir(g.pe_change_pct)}">${pc(g.pe_change_pct)}</b></div>${has(g.dividend_yield_pct) ? `<div><span>Dividends</span><b class="up">${pc(g.dividend_yield_pct)}</b></div>` : ''}</div><p>${esc(g.summary)}${d.dp?.co ? ' ' + esc(d.dp.co) : ''}</p></section>` : ''}</div>
  ${f ? `<section class="st-card"><h2>The business over ${f.y.length} years</h2><div class="fins">${fins(f)}</div><p class="soft" style="margin-top:10px;font-size:14px">Tap any bar to see that year in every chart. Years end in March for most companies.</p></section>` : ''}
  <section class="st-card" id="news" hidden></section>
  <p class="foot">Every check is a fixed rule computed in code from Screener.in accounts, NSE prices and Yahoo Finance; a check we can't run is shown as not checked, never as a pass. Broker targets are read from news headlines and link to them. Research only, not investment advice.</p></div>`;
  if (phone.matches) scrollTo(0, 0); else el.scrollTop = 0;
  if (f) $('.fins', el).addEventListener('click', e => { const y = e.target.dataset?.y; if (y) $('.fins', el).innerHTML = fins(f, +y); });
  const h = await get(HIST + id + '.json?d=' + (META.session || ''));
  if (cur !== sym) return;
  prices(d, h);
  const nw = (h?.news || []).slice(0, 8);
  if (nw.length) { $('#news').hidden = false; $('#news').innerHTML = `<h2>In the news</h2><ul class="news">${nw.map(x => `<li><span class="soft">${esc(x.date)}</span><a href="${/^https:\/\//.test(x.link) ? esc(x.link) : '#'}" target="_blank" rel="noopener">${esc(x.title)}</a></li>`).join('')}</ul>`; }
}
function prices(d, h) {
  const box = $('#chart');
  if (!h?.t?.length || !window.LightweightCharts) { box.style.height = 'auto'; box.innerHTML = `<p class="soft">${h?.t?.length ? 'The chart could not load. Check your connection and reload.' : 'No price history yet for this stock.'}</p>`; return; }
  const day = t => new Date(t * 864e5).toISOString().slice(0, 10), C = h.t.map((t, i) => ({time: day(t), open: h.o[i], high: h.h[i], low: h.l[i], close: h.c[i], v: h.v[i]}));
  if (d.bar) { const [t, o, hi, lo, c, v] = d.bar, b = {time: day(t), open: o, high: hi, low: lo, close: c, v}; if (b.time > C.at(-1).time) C.push(b); else if (b.time === C.at(-1).time) C[C.length - 1] = b; }
  const lc = LightweightCharts; chart = lc.createChart(box, {autoSize: true, layout: {background: {color: '#fff'}, textColor: '#566179', fontFamily: '"Anek Latin",system-ui', fontSize: 13}, grid: {vertLines: {visible: false}, horzLines: {color: '#eef2f8'}},
    rightPriceScale: {borderVisible: false, scaleMargins: {top: .06, bottom: .24}}, timeScale: {borderColor: '#d9dfe9'}, handleScroll: {vertTouchDrag: false}, crosshair: {mode: 0}, localization: {priceFormatter: x => fmt(x, x < 1000 ? 1 : 0)}});
  const s = chart.addCandlestickSeries({upColor: '#0a7a55', downColor: '#c0372c', wickUpColor: '#0a7a55', wickDownColor: '#c0372c', borderVisible: false, priceLineVisible: false}), vol = chart.addHistogramSeries({priceScaleId: 'v', priceFormat: {type: 'volume'}, lastValueVisible: false, priceLineVisible: false});
  chart.priceScale('v').applyOptions({scaleMargins: {top: .84, bottom: 0}});
  const avg = (n, color) => { let sum = 0; const out = []; C.forEach((x, i) => { sum += x.close; if (i >= n) sum -= C[i - n].close; if (i >= n - 1) out.push({time: x.time, value: sum / n}); }); chart.addLineSeries({color, lineWidth: 1.5, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false}).setData(out); };
  s.setData(C); vol.setData(C.map(x => ({time: x.time, value: x.v, color: '#cfd7e4'}))); avg(50, '#f0a51e'); avg(200, '#2f5fa8');
  const p = d.plan || {}; [[p.entry, 'Entry', '#14284b'], [p.stop, 'Stop', '#c0372c'], [p.target, 'Target', '#0a7a55']].forEach(([v, title, color]) => has(v) && s.createPriceLine({price: v, title, color, lineStyle: 2, lineWidth: 1, axisLabelVisible: false}));
  const say = x => $('#ohlc') && ($('#ohlc').innerHTML = `${new Date(x.time).toLocaleDateString('en-IN', {day: 'numeric', month: 'short', year: 'numeric'})}: open ${fmt(x.open, 2)}, high ${fmt(x.high, 2)}, low ${fmt(x.low, 2)}, close <b>${fmt(x.close, 2)}</b>. Lines: <span style="color:#8a5a00">50-day</span> and <span style="color:#2f5fa8">200-day</span> average`), by = new Map(C.map(x => [x.time, x]));
  say(C.at(-1)); chart.subscribeCrosshairMove(e => say(by.get(e.time) || C.at(-1)));
  const range = r => { const n = {'3M': 63, '6M': 126, '1Y': 250, '5Y': 5000}[r]; chart.timeScale().setVisibleLogicalRange({from: Math.max(0, C.length - n), to: C.length + 1}); document.querySelectorAll('.seg button').forEach(b => b.setAttribute('aria-pressed', b.dataset.r === r)); };
  range('1Y'); $('.seg').onclick = e => e.target.dataset.r && range(e.target.dataset.r);
}

/* ---------- portfolios ---------- */
async function portfolios() {
  books ||= await get('db/books.json?v=' + encodeURIComponent(META.updated || '')) || [];
  $('#books').innerHTML = `<h1>Paper portfolios</h1><p>Pretend money, used to test whether each method works before trusting it. A few weeks of results prove nothing.</p>` + books.map((b, i) => { const c = b.curve || [];
    const all = c.flatMap(x => [x[1], x[2]]).filter(has), lo = Math.min(...all), sp = Math.max(...all) - lo || 1, ln = (k, col) => c.length > 1 ? `<polyline points="${c.map((x, j) => has(x[k]) ? `${(j * 120 / (c.length - 1)).toFixed(1)},${(38 - (x[k] - lo) / sp * 36).toFixed(1)}` : '').join(' ')}" stroke="${col}"/>` : '';
    return `<details class="book"${i ? '' : ' open'}><summary><div><h2>${esc(b.name)}</h2><span class="soft">${esc(b.about)}</span></div><svg class="sp" viewBox="0 0 120 40" aria-hidden="true">${ln(2, '#b5bfcf')}${ln(1, '#14284b')}</svg>
      <div class="r"><b class="${dir(b.ret)}">${pc(b.ret)}</b><span>Portfolio</span></div><div class="r"><b>${pc(b.nifty)}</b><span>Nifty 50</span></div></summary>
      <p class="soft" style="margin-bottom:10px">${b.since ? `Since ${new Date(b.since).toLocaleDateString('en-IN', {day: 'numeric', month: 'long', year: 'numeric'})}, starting with ${rs(b.capital)}. ` : ''}${esc(b.note || '')}</p>
      ${b.holdings?.length ? `<table class="hold"><tr><th>Stock</th><th class="x">Shares</th><th class="x">Bought at</th><th>Now</th><th>Gain</th></tr>${b.holdings.map(([s, n, q, co, la, g]) => `<tr><td><a href="#${encodeURIComponent(s)}">${esc(n)}</a></td><td class="x">${fmt(q)}</td><td class="x">${rs(co)}</td><td>${rs(la)}</td><td class="${dir(g)}">${pc(g)}</td></tr>`).join('')}</table>` : '<p style="margin-bottom:18px">Holding only cash right now.</p>'}</details>`; }).join('') + `<section class="b" style="max-width:70ch"><h2>Stopped on 25 December 2026</h2><p><b>Breakouts:</b> down 1.4% after 10 trades. Too few to judge the method, but it needs watching during the day and trades often. The breakout check on each stock stays.</p><p style="margin-top:8px"><b>Claude + Gemini:</b> never started. It cannot be tested on past years, and it costs money to run.</p></section>`;
}

/* ---------- lists: every stock on one picture, multibaggers, turnarounds ---------- */
let DPL = null;
function trackView(t) {
  const P = t?.picks || [], sum = t?.summary || {};
  if (!P.length) return '<p class="soft">The track record starts with the first saved list.</p>';
  const dt = x => new Date(x).toLocaleDateString('en-IN', {day: 'numeric', month: 'short', year: 'numeric'});
  const mx = Math.max(10, ...P.map(p => Math.abs(p[7] ?? 0)));
  const row = ([l, s, n, added, p0, dropped, px, ret]) => { const w = has(ret) ? Math.abs(ret) / mx * 50 : 0;
    return `<tr class="${dropped ? 'drop' : 'sel'}"><td><a href="#${encodeURIComponent(s)}">${esc(n)}</a><small class="soft">${l === 'multibagger' ? 'Multibagger' : 'Turnaround'} · picked ${dt(added)} at ${rs(p0)}${dropped ? ` · dropped ${dt(dropped)}` : ''}</small></td>
      <td class="bar"><span class="axis"></span>${has(ret) ? `<span class="fill" style="${ret >= 0 ? 'left:50%' : `right:50%`};width:${w.toFixed(1)}%"></span>` : ''}</td><td class="${dir(ret)}"><b>${has(ret) ? pc(ret) : '–'}</b></td></tr>`; };
  const line = (k, label) => { const x = sum[k] || {}; return x.selected_n || x.dropped_n ? `<div><span>${label}</span><b class="${dir(x.selected_avg)}">${pc(x.selected_avg)}</b><small class="soft">${x.selected_n} on the list${x.dropped_n ? ` · dropped ones ${pc(x.dropped_avg)} (${x.dropped_n})` : ''}</small></div>` : ''; };
  return `<div class="nums gain">${line('multibagger', 'Multibagger picks, average')}${line('turnaround', 'Turnaround picks, average')}</div>
    <p class="soft" style="font-size:14px"><span class="key sel"></span> still on the list · <span class="key drop"></span> dropped. Return is from the price on the day the stock was picked to today, without dividends. Record kept since ${dt(t.since)} (${t.lists_saved} saved list${t.lists_saved === 1 ? '' : 's'}); nothing before that is filled in.</p>
    <div class="scroll short"><table class="hold lst trk">${P.map(row).join('')}</table></div>`;
}
const qcell = x => has(x) ? `<span class="${dir(x)}">${pc(x, 0)}</span>` : '–';
function mbRows(rows) {
  return `<table class="hold lst"><tr><th>Company</th><th class="x">Size</th><th>Sales</th><th>Profit</th><th class="x">Margin</th><th>P/E</th></tr>${rows.map(r => `<tr><td><a href="#${encodeURIComponent(r.s)}">${esc(r.n)}</a>${r.new ? ' <b class="new">new</b>' : ''}${(r.tags || []).map(t => ` <span class="tag">${esc(t)}</span>`).join('')}</td>
    <td class="x">${crore(r.mc)}</td><td>${qcell(r.q?.sales_yoy)}</td><td>${qcell(r.q?.profit_yoy)}</td><td class="x">${has(r.q?.opm) ? fmt(r.q.opm, 1) + '%' : '–'}${has(r.q?.opm_prev_year) ? ` <span class="soft">from ${fmt(r.q.opm_prev_year, 1)}%</span>` : ''}</td><td>${fmt(r.pe, 1)}</td></tr>`).join('')}</table>`;
}
function bars(v) {
  const x = (v || []).filter(has); if (!x.length) return '';
  const mx = Math.max(...x.map(Math.abs)) || 1;
  return `<svg class="qb" viewBox="0 0 90 24" aria-hidden="true">${(v || []).map((y, i) => has(y) ? `<rect x="${i * 10}" y="${y >= 0 ? 12 - y / mx * 12 : 12}" width="7" height="${Math.max(1, Math.abs(y) / mx * 12)}" class="${i === v.length - 1 ? 'lq' : i === v.length - 5 ? 'pq' : 'oq'}"/>` : '').join('')}</svg>`;
}
function taRows(rows) {
  return `<table class="hold lst"><tr><th>Company</th><th>Operating profit, 9 quarters</th><th>Op. profit</th><th class="x">Margin</th><th>1-yr price</th></tr>${rows.map(r => `<tr><td><a href="#${encodeURIComponent(r.s)}">${esc(r.n)}</a>${(r.tags || []).map(t => ` <span class="tag">${esc(t)}</span>`).join('')}</td>
    <td>${bars(r.ops)}</td><td>${qcell(r.q?.op_yoy)}</td><td class="x">${has(r.q?.opm) ? fmt(r.q.opm, 1) + '%' : '–'}</td><td class="${dir(r.r12)}">${pc(r.r12, 0)}</td></tr>`).join('')}</table>`;
}
let SCR = null, SCRN = 60;
const dtS = x => new Date(x).toLocaleDateString('en-IN', {day: 'numeric', month: 'short', year: 'numeric'});
const ART = {
  mb: `<svg viewBox="0 0 300 150" class="art" aria-hidden="true"><rect width="300" height="150" rx="12" class="bg"/>
    <polyline points="20,120 80,104 140,86 200,60 280,28" class="l1"/><polyline points="20,128 80,116 140,96 200,74 280,44" class="l2"/><polyline points="20,134 80,126 140,112 200,94 280,66" class="l3"/>
    <text x="286" y="26" text-anchor="end">Sales</text><text x="286" y="44" text-anchor="end" dy="0">Profit</text><text x="286" y="66" text-anchor="end">Margin</text></svg>`,
  ta: `<svg viewBox="0 0 300 150" class="art" aria-hidden="true"><rect width="300" height="150" rx="12" class="bg"/>
    <polyline points="20,40 70,52 110,96 150,118 190,104 230,80 280,62" class="l1"/><circle cx="150" cy="118" r="5" class="dot"/>
    <text x="150" y="140" text-anchor="middle">bad year</text><text x="236" y="72">healing</text></svg>`,
  sc: `<div class="art chips-art">${['Little or no debt', 'Growing fast', 'Pays a dividend', 'Founders not selling', 'Cheaper than its peers', 'No shares pledged'].map((c, i) => `<span class="${i % 3 ? '' : 'on'}">${c}</span>`).join('')}</div>`};
function card(href, art, title, text, cta) { return `<a class="idea" href="${href}">${art}<h3>${title}</h3><p>${text}</p><span class="cta">${cta} →</span></a>`; }
function coverView(groups) {
  if (!groups?.length) return '<p class="soft">Filling in after the next run.</p>';
  return '<div class="covwrap">' + groups.map(g => `<div class="grp"><h3><span>${esc(g.sector)}</span></h3><div class="cov">${g.companies.map(c => `<a class="co${c.largest ? ' big' : ''}" href="#${encodeURIComponent(c.s)}">
      <div><b>${esc(c.n)}</b>${c.largest ? ' <em>Largest</em>' : ''}${c.t?.length ? `<span class="tg">${c.t.map(esc).join(' · ')}</span>` : ''}<small>${esc(c.d || '')}</small></div>
      <span class="r ${dir(c.y1)}">${has(c.y1) ? pc(c.y1, 0) : '–'}</span></a>`).join('')}</div></div>`).join('') + '</div>';
}
function screenerView() {
  const F = SCR?.flags || [], R = SCR?.rows || [], on = new Set((sessionStorage.getItem('scr') || '').split(',').filter(Boolean));
  const idx = k => (SCR.cols || []).indexOf(k);
  const hit = R.filter(r => [...on].every(k => r[idx(k)] === 1)).sort((a, b) => (b[5] || 0) - (a[5] || 0));
  return `<div class="chips">${F.map(([k, l, rule]) => `<button class="chip${on.has(k) ? ' on' : ''}" data-k="${k}" title="${esc(rule)}" aria-pressed="${on.has(k)}">${esc(l)}</button>`).join('')}</div>
    <p class="soft" style="font-size:14px">${on.size ? `${fmt(hit.length)} companies match all ${on.size} choice${on.size > 1 ? 's' : ''}` : `Tap what matters to you. ${fmt(R.length)} companies`}. A company we can't judge on a choice is left out of it, never counted as a yes. Biggest first.</p>
    <div class="scroll"><table class="hold lst"><thead><tr><th>Company</th><th class="x">Industry</th><th class="x">Size</th><th>P/E</th><th>1 year</th></tr></thead>${hit.slice(0, SCRN).map(r => `<tr><td><a href="#${encodeURIComponent(r[0])}">${esc(r[1])}</a></td><td class="x soft">${esc(r[2])}</td><td class="x">${crore(r[5])}</td><td>${fmt(r[6], 1)}</td><td class="${dir(r[4])}">${has(r[4]) ? pc(r[4], 0) : '–'}</td></tr>`).join('')}</table>
    ${hit.length > SCRN ? `<button class="chip more" data-more="1">Show more (${fmt(Math.min(hit.length - SCRN, 100))} of ${fmt(hit.length - SCRN)} left)</button>` : ''}</div>
    <details class="means"><summary>What each choice means</summary><ul class="warn">${F.map(([k, l, rule]) => `<li><b>${esc(l)}</b>: ${esc(rule)}</li>`).join('')}</ul></details>`;
}
let CHK = null;
function chkView(c) {
  const runs = c?.runs || [];
  if (!runs.length) return '';
  const L = ['All stocks', 'Ready now (momentum)', 'Core quality (ROCE 15%+, sales up 3y, cash 0.8x)', 'Core quality + near 52-week high'];
  const nm = {'All stocks': 'Median stock', 'Ready now (momentum)': 'Rising, strong stocks', 'Core quality (ROCE 15%+, sales up 3y, cash 0.8x)': 'Strong businesses', 'Core quality + near 52-week high': 'Strong, and near its high'};
  const d = x => new Date(x).toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric'});
  const rule = r => `<tr><td>${esc(r.rule.split(': ')[1].replace(/^./, c => c.toUpperCase()))}</td><td class="${dir(r.edge)}">${r.edge > 0 ? '+' : ''}${fmt(r.edge, 1)} pts</td></tr>`;
  const r0 = runs[0];
  return `<section class="chk"><h2>What worked, and what didn't</h2><p>We rebuilt each rule as it stood on a past date, using only accounts and prices known then, and measured what each group of stocks did afterwards. Medians, before costs.</p>
    <table><tr><th></th>${runs.map(r => `<th>${d(r.start)} to ${d(r.end)}</th>`).join('')}</tr>
    <tr><td>Nifty 50</td>${runs.map(r => `<td class="${dir(r.nifty)}">${pc(r.nifty)}</td>`).join('')}</tr>
    ${L.map(k => `<tr${k.includes('near') ? ' class="best"' : ''}><td>${nm[k]}</td>${runs.map(r => { const v = r.lanes[k]?.median; return `<td class="${dir(v)}">${pc(v)}</td>`; }).join('')}</tr>`).join('')}</table>
    <h3>Each rule: passers minus failers, from ${d(r0.start)}</h3><div class="chk2"><table><tr><th>Helped most</th><th></th></tr>${r0.rules.slice(0, 6).map(rule).join('')}</table>
    <table><tr><th>Helped least or hurt</th><th></th></tr>${r0.rules.slice(-5).reverse().map(rule).join('')}</table></div>
    <p class="soft">${esc(c.limits)}</p></section>`;
}
async function lists(sub) {
  DPL ||= await get('db/deeper.json?v=' + encodeURIComponent(META.updated || '')) || {};
  const d = DPL, T = d.thresholds || {}, mb = d.multibagger || {}, ta = d.turnaround || {}, back = '<a class="back" href="#/lists">← Ideas</a>';
  const trk = l => ({...d.track, picks: (d.track?.picks || []).filter(p => p[0] === l), summary: {[l]: d.track?.summary?.[l]}});
  const nMb = (mb.rows || []).length, nTa = (ta.rows || []).length + (ta.still_in_loss || []).length;
  let html;
  if (sub === 'multibagger') {
    const bands = ['under 30', '30 to 60', 'over 60'].map(b => [b, (mb.rows || []).filter(r => r.band === b)]).filter(x => x[1].length);
    html = `${back}<h1>The multibagger list</h1><p>${nMb} companies whose sales, profit and margins are rising together in the latest quarter, on top of quality filters. Every check must pass. New names first, then by sales growth. A new list is saved every fortnight${d.date ? `; this one is from ${dtS(d.date)}` : ''}.</p>
      ${bands.length ? bands.map(([b, rows]) => `<h2>P/E ${b} <span class="soft">· ${rows.length}</span></h2>${mbRows(rows)}`).join('') : '<p class="soft">No company passes every check yet.</p>'}
      ${mb.dropped?.length ? `<h2>Dropped since the last list</h2><ul class="warn">${mb.dropped.map(x => `<li><a href="#${encodeURIComponent(x.s)}">${esc(x.n)}</a>: ${esc(x.why)}</li>`).join('')}</ul>` : ''}
      <section class="b"><h2>How past picks have done</h2>${trackView(trk('multibagger'))}</section>
      <p><a href="#/lists/method">Every check explained →</a></p>`;
  } else if (sub === 'turnaround') {
    html = `${back}<h1>The turnaround list</h1><p>${nTa} companies coming back from a bad year, with the share price still lower than a year ago. Biggest price fall first. In the bars, gold is the latest quarter and dark grey the same quarter a year earlier.</p>
      ${ta.rows?.length ? taRows(ta.rows) : '<p class="soft">No company passes all ten checks yet.</p>'}
      ${ta.still_in_loss?.length ? `<h2>Still in loss, but losing less</h2><p class="soft">Earlier in the recovery, and riskier.</p>${taRows(ta.still_in_loss)}` : ''}
      <section class="b"><h2>How past picks have done</h2>${trackView(trk('turnaround'))}</section>
      <p><a href="#/lists/method">Every check explained →</a></p>`;
  } else if (sub === 'screener') {
    SCR ||= await get('db/screen.json?v=' + encodeURIComponent(META.updated || '')) || {};
    html = `${back}<h1>The screener</h1><div id="scr">${screenerView()}</div>`;
  } else if (sub === 'method') {
    CHK ||= await get('db/check.json?v=' + encodeURIComponent(META.updated || '')) || {};
    html = `${back}<h1>How the checks work</h1>${chkView(CHK)}
    <h2>Six checks (on every stock's page)</h2><ul class="warn">
      <li>Return on capital: ROCE at least ${T.roce_min}% in the latest full year (lenders: ROE)</li>
      <li>Cash vs profit: cash from operations at least ${T.cash_ratio_min}× profit after tax over 3 years (not used for lenders)</li>
      <li>Debt: below ${T.de_max}× equity (not used for lenders)</li>
      <li>Margin trend: operating margin no more than ${T.margin_drop_max} point below the year before</li>
      <li>Promoter pledge: none. Read from Screener's summary, not yet checked against the shareholding filing</li>
      <li>Price vs sector: P/E at most ${Math.round((T.pe_premium_max - 1) * 100)}% above the median of at least ${T.sector_min_peers} peers, otherwise the 50 largest companies</li></ul>
    <h2>Where the move came from</h2><p>Share price = P/E × profit per share, so 1 + price change = (1 + profit growth) × (1 + change in P/E). Profit is the last four quarters against the four before, using total profit so splits and bonuses don't distort it; changes in share count are ignored. When profit was negative in either year, P/E has no meaning and no split is shown.</p>
    <h2>What the price is counting on</h2><p>The profit growth a year for ${T.years} years that today's P/E needs, if the stock then trades at P/E ${T.exit_pe} and you want ${Math.round(T.cost_of_equity * 100)}% a year. Dividends are ignored, so it slightly overstates the growth needed.</p>
    <h2>Multibagger checks</h2><p>Latest quarter vs the same quarter a year earlier: sales up more than ${T.mb_q_sales_yoy}%, profit and operating profit up more than ${T.mb_q_profit_yoy}%, margin higher. Also: 3-year sales and profit growth above ${T.mb_3y_sales_cagr}% a year (our threshold), market value above ₹${T.mb_mcap_min} Cr, the return on capital, debt, cash and pledge checks, and P/E below ${T.mb_pe_max}. Tags flag a profit spike, a promoter holding change of 2 points or more, commodity prices, a listing under 2 years and finance companies; they don't change the list.</p>
    <h2>Turnaround checks</h2><p>Hurt: last year's EBIT and operating margin below their 5-year averages. Healing: latest quarter's operating profit more than ${T.ta_q_op_ratio}× a year earlier, margin up more than ${T.ta_q_opm_gain} point, last 12 months' operating profit more than ${T.ta_ttm_op_ratio}× last full year, sales more than ${T.ta_q_sales_ratio}× a year earlier. Holding: operating profit not down more than 10% from the previous quarter, positive cash from operations last year. Price: lower than a year ago, market value above ₹${T.ta_mcap_min} Cr.</p>
    <h2>How picks are tracked</h2><p>Both lists are saved every fortnight with that day's price, and saved lists are never changed. A stock counts as picked from the first saved list that includes it, and as dropped from the first saved list that leaves it out. Returns run from the pick-day price to today, without dividends, so dropped stocks keep showing what happened after they left.</p>
    <h2>Companies we cover</h2><p>Your holdings and watchlist, plus every company the two lists pick. Grouped by industry; the largest by market value in each group is marked. The short line under each name is written by Gemini from the company's own profile and checked by code for length.</p>
    <p class="soft">Method adapted from One Level Deeper's published six checks, multibagger and turnaround lists. Accounts from Screener.in, prices from NSE and Yahoo Finance. Not investment advice.</p>`;
  } else {
    html = `<h1>Give me new ideas</h1><p>Lists built from the numbers, with every check explained. Lists to research, not recommendations.</p>
      <div class="ideas">${card('#/lists/multibagger', ART.mb, 'The multibagger list', `${nMb} companies whose sales, profit and margins are rising together. New list every fortnight.`, 'See the list')}
      ${card('#/lists/turnaround', ART.ta, 'The turnaround list', `${nTa} companies coming back from a bad year, with the share price still down.`, 'See the list')}
      ${card('#/lists/screener', ART.sc, 'The screener', 'Little debt? Growing fast? Founders not selling? Tap what matters to you.', 'Open the screener')}</div>
      <h1 style="margin-top:34px">Companies we cover</h1><p>Your holdings and watchlist, plus whatever the lists pick. 12-month share price change.</p>
      ${coverView(d.coverage_groups)}
      <p class="soft" style="font-size:14px;margin-top:18px">Short descriptions are written by Gemini from each company's profile. <a href="#/lists/method">How everything is worked out</a>.</p>`;
  }
  $('#lists').innerHTML = html;
  if (sub === 'screener') $('#scr').onclick = e => { const b = e.target.closest('.chip'); if (!b) return;
    if (b.dataset.more) { SCRN += 100; const y = $('#scr .scroll').scrollTop; $('#scr').innerHTML = screenerView(); $('#scr .scroll').scrollTop = y; return; }
    SCRN = 60;
    const on = new Set((sessionStorage.getItem('scr') || '').split(',').filter(Boolean)); on.has(b.dataset.k) ? on.delete(b.dataset.k) : on.add(b.dataset.k);
    sessionStorage.setItem('scr', [...on].join(',')); $('#scr').innerHTML = screenerView(); };
}


/* ---------- today (home) ---------- */
const VB = {'Buy': 'g', 'Buy in parts': 'g', 'Hold': 'g', 'Watch': 'w', 'Wait for a dip': 'w', 'Avoid': 'b'};
const y1s = x => !has(x) ? '–' : Math.round(x) === 0 ? '0%' : (x > 0 ? '+' : '−') + fmt(Math.abs(x)) + '%';
const HART = {
  mb: `<svg viewBox="0 0 400 170" aria-hidden="true"><g fill="none" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"><polyline points="24,140 110,122 200,96 290,62 376,24" stroke="#12161F"/><polyline points="24,150 110,136 200,114 290,86 376,52" stroke="#B86E00"/><polyline points="24,158 110,150 200,134 290,112 376,84" stroke="#8C9AB0"/></g><g font-size="13" font-weight="600"><rect x="24" y="22" width="14" height="4" rx="2" fill="#12161F"/><text x="44" y="28" fill="#12161F">Sales</text><rect x="96" y="22" width="14" height="4" rx="2" fill="#B86E00"/><text x="116" y="28" fill="#8A5200">Profit</text><rect x="168" y="22" width="14" height="4" rx="2" fill="#8C9AB0"/><text x="188" y="28" fill="#5D6B82">Margin</text></g></svg>`,
  ta: `<svg viewBox="0 0 400 170" aria-hidden="true"><polyline points="24,40 90,52 150,104 200,132 250,118 310,84 376,62" fill="none" stroke="#12161F" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/><circle cx="200" cy="132" r="7" fill="#B42318"/><g font-size="13" font-weight="600"><text x="200" y="160" text-anchor="middle" fill="#B42318">bad year</text><text x="322" y="112" fill="#0B7A4B">healing</text></g></svg>`,
  sc: `<div class="hm-chips"><span class="on">Little or no debt</span><span class="on">Growing fast</span><span>Pays a dividend</span><span class="on">Founders not selling</span><span>Big funds are buying</span><span>Cheaper than its peers</span></div>`};
const tidy = n => String(n || '').replace(/\s+(Ltd|Limited)\.?$/i, '').replace(/ of India$/, '');
let HOME = null;
async function home() {
  const el = $('#home'), m = META.market || {}, b = L.filter(r => r.best), v = '?v=' + encodeURIComponent(META.updated || '');
  const day = new Date(META.session), when = day.toLocaleDateString('en-GB', {weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'});
  const old = Date.now() - day > 5 * 864e5, tot = (m.adv || 0) + (m.dec || 0);
  if (!HOME) { DPL ||= await get('db/deeper.json' + v) || {};
    const top = [...b].sort((x, y) => (y.good - x.good) || ((y.d6 || 0) - (x.d6 || 0)) || ((y.rs || 0) - (x.rs || 0))).slice(0, 4);
    const det = await Promise.all(top.map(r => get(`db/s/${encodeURIComponent(r.s)}.json${v}`)));
    HOME = {top, det}; }
  const big = (x, y) => (y.mcap || 0) - (x.mcap || 0), sb = L.filter(r => r.sb).sort((x, y) => (y.nh - x.nh) || big(x, y)), nh = sb.filter(r => r.nh).sort((x, y) => (y.rs || 0) - (x.rs || 0) || big(x, y));
  const sbCard = r => `<a href="#${encodeURIComponent(r.s)}"><div><b>${esc(r.n)}</b><small>${esc(r.sec)}</small></div><div class="hm-sbn"><span>${rs(r.px)}</span><span class="${dir(r.y1)}">${y1s(r.y1)}</span></div><div class="hm-sbk">${has(r.roe) ? `<span>ROE ${fmt(r.roe, 0)}%</span>` : ''}${has(r.pe) && r.pe > 0 ? `<span>P/E ${fmt(r.pe, 0)}</span>` : ''}<span class="${r.nh ? 'hm-rn' : 'soft'}">${r.nh ? 'Near its high' : r.c?.[0] === '-' ? 'Price falling' : 'Below its high'}</span>${r.best ? '<i>Ready now</i>' : ''}</div></a>`;
  const {top, det} = HOME, mb = (DPL.multibagger?.rows || []).length, ta = (DPL.turnaround?.rows || []).length + (DPL.turnaround?.still_in_loss || []).length;
  const pick = (r, i) => `<a class="hm-pick" href="#${encodeURIComponent(r.s)}"><div class="hm-pt"><span class="hm-v ${VB[r.v] || ''}">${esc(r.v)}</span><span class="hm-sect">${esc(r.sec)}</span></div>
    <div class="hm-pn">${esc(r.n)}</div><div class="hm-pp"><b>${rs(r.px)}</b><span class="${dir(r.y1)}">${y1s(r.y1)} in a year</span></div>
    <div class="hm-dots" role="img" aria-label="${r.good} of 5 checks strong">${[0, 1, 2, 3, 4].map(k => `<i${k < r.good ? ' class="on"' : ''}></i>`).join('')}</div>
    <p>${esc(det[i]?.why || '')}</p></a>`;
  const co = c => `<a class="hm-co${c.largest ? ' big' : ''}" href="#${encodeURIComponent(c.s)}"><div><div class="hm-cn"><b>${esc(tidy(c.n))}</b>${c.largest ? '<em>Largest</em>' : ''}<small>${esc((c.t || []).join(' · '))}</small></div><p>${esc(c.d)}</p></div><span class="${has(c.y1) ? dir(c.y1) : 'soft'}">${y1s(c.y1)}</span></a>`;
  const card = (href, art, t, d, cta) => `<a class="hm-card" href="${href}"><div class="hm-art">${art}</div><div class="hm-cb"><h3>${t}</h3><p>${d}</p><span>${cta} →</span></div></a>`;
  el.innerHTML = `<div class="hm">
  <section class="hm-hero"><div class="hm-lead"><div class="hm-kick">${esc(when)}</div>
    <h1>${b.length} ${b.length === 1 ? 'stock passes' : 'stocks pass'} enough checks to look at today.</h1>
    <p>Every NSE stock is held to the same checks on trend, quality, value and recent results. These are the ones worth your research time, not a list to buy.</p></div>
    <div class="hm-mkt"><div class="hm-mr"><span>Nifty 50</span><span class="${dir(m.chg)}">${pc(m.chg, 2)} on the day</span></div>
      <div class="hm-ml">${fmt(m.nifty)}</div><div class="hm-mr soft"><span>12 months</span><span class="${dir(m.y1)}">${pc(m.y1)}</span></div>
      ${tot ? `<div class="hm-br" role="img" aria-label="${m.adv} stocks rose, ${m.dec} fell"><i style="width:${(m.adv / tot * 100).toFixed(1)}%"></i></div><div class="hm-mr soft"><span><b class="up">${fmt(m.adv)}</b> rose</span><span><b class="down">${fmt(m.dec)}</b> fell</span></div>` : ''}
      <div class="hm-mr soft"><span>Above their 200-day average</span><b>${fmt(m.above200)}%</b></div>
      <div class="hm-fresh"><i class="${old ? 'old' : ''}"></i>${old ? 'These prices are several days old' : `Prices from the ${day.toLocaleDateString('en-GB', {day: 'numeric', month: 'short'})} session`}</div></div></section>
  <section class="hm-sec"><div class="hm-h"><h2>Ready now</h2><a href="#/stocks" data-go="best">All ${b.length} →</a></div><div class="hm-picks">${top.map(pick).join('')}</div></section>
  ${nh.length ? `<section class="hm-sec"><div class="hm-h"><h2>Strong, and near its high</h2><a href="#/stocks" data-go="nh">All ${nh.length} →</a></div>
    <p class="hm-note">Strong businesses trading within 10% of their 52-week high. In our check of the last 7 months, this mix did best: <a href="#/lists/method" class="hm-ln">what we tested</a>.</p>
    <div class="hm-sb">${nh.slice(0, 8).map(sbCard).join('')}</div></section>` : ''}
  ${sb.length ? `<section class="hm-sec"><div class="hm-h"><h2>Strong businesses</h2><a href="#/stocks" data-go="sb">All ${sb.length} →</a></div>
    <p class="hm-note">Return on capital of 15% or more, sales up over 3 years, and cash from operations at least 0.8× profit, whatever the share price is doing. Largest first.</p>
    <div class="hm-sb">${sb.filter(r => !r.nh).slice(0, 8).map(sbCard).join('')}</div></section>` : ''}
  <section class="hm-sec"><div class="hm-h"><h2>Give me new ideas</h2><span class="soft">Lists built from the numbers, with every check explained.</span></div><div class="hm-cards">
    ${card('#/lists/multibagger', HART.mb, 'The multibagger list', `${mb} companies whose sales, profit and margins are rising together. New list every fortnight.`, 'See the list')}
    ${card('#/lists/turnaround', HART.ta, 'The turnaround list', `${ta} companies coming back from a bad year, with the share price still down.`, 'See the list')}
    ${card('#/lists/screener', HART.sc, 'The screener', 'Little debt? Growing fast? Founders not selling? Tap what matters to you.', 'Open the screener')}</div></section>
  ${(DPL.coverage_groups || []).length ? `<section class="hm-sec"><div class="hm-h rule"><h2>Companies we cover</h2><span class="soft">Your holdings and watchlist, plus whatever the lists pick · 12-month price change</span></div>
    <div class="hm-cov">${DPL.coverage_groups.map(g => `<div class="hm-grp"><div class="hm-gh"><b>${esc(g.sector)}</b><small>${g.companies.length} ${g.companies.length === 1 ? 'company' : 'companies'}</small></div>${g.companies.map(co).join('')}${g.companies.length > 5 ? `<button class="hm-all" type="button">Show all ${g.companies.length}</button>` : ''}</div>`).join('')}</div></section>` : ''}
  <footer class="hm-foot"><p>Numbers are computed in code from company accounts (Screener.in), NSE end-of-day prices and Yahoo Finance; anything we can't verify is marked. Short descriptions are written by AI from each company's profile. Research only: not investment advice.</p><a href="#/lists/method">How every check works →</a></footer></div>`;
}

/* ---------- moving around ---------- */
function route() {
  const h = decodeURIComponent(location.hash.slice(1)), hm = h === '', st = h === '/stocks', pf = h === '/portfolios', ls = h === '/lists' || h.startsWith('/lists/'),
    sym = hm || st || pf || ls ? '' : h.toUpperCase(), was = document.body.classList.contains('open');
  document.title = 'Wave Desk';
  if (!was && sym && phone.matches) listY = scrollY;
  document.body.classList.toggle('open', !!sym); document.body.classList.toggle('wide', hm || pf || ls);
  $('#home').hidden = !hm; $('#books').hidden = !pf; $('#lists').hidden = !ls; $('#list').hidden = hm || pf || ls; $('#stock').hidden = hm || pf || ls;
  document.querySelectorAll('[data-tab]').forEach(a => a.toggleAttribute('aria-current', a.dataset.tab === (hm ? 'home' : pf ? 'portfolios' : ls ? 'lists' : 'stocks')));
  if (hm) { cur = null; home(); scrollTo(0, 0); }
  else if (pf) { cur = null; portfolios(); scrollTo(0, 0); }
  else if (ls) { cur = null; lists(h.split('/')[2]); scrollTo(0, 0); }
  else if (sym) open(sym);
  else if (!phone.matches && L.length) open(cur || view[0]?.s || L[0].s);
  else { cur = null; if (was) scrollTo(0, listY); }
}
addEventListener('hashchange', route);
document.addEventListener('click', e => {
  const al = e.target.closest('.hm-all'); if (al) { al.parentElement.classList.add('all'); al.remove(); }
  const go = e.target.closest('[data-go]'); if (go) { filter = go.dataset.go; document.querySelectorAll('#filters button').forEach(b => b.setAttribute('aria-pressed', b.dataset.f === filter)); draw(); }
  if (e.target.closest('.back')) { if (history.length > 1 && shown) history.back(); else location.hash = '/stocks'; }
  if (e.target.closest('.save') && cur) { saved = saved.includes(cur) ? saved.filter(x => x !== cur) : [...saved, cur]; store.set(saved);
    document.querySelectorAll('.save').forEach(b => { const on = saved.includes(cur); b.setAttribute('aria-pressed', on); b.textContent = on ? 'Saved' : 'Save'; }); if (filter === 'saved') draw(); }
});
get('db/list.json?v=' + Math.floor(Date.now() / 3e5)).then(d => {
  if (!d) { $('#rows').innerHTML = '<p class="empty">The stock list could not load. Check your connection, then reload the page.</p>'; return; }
  META = d; L = d.rows.map(r => Object.fromEntries(d.cols.map((c, i) => [c, r[i]])));
  const m = d.market, when = new Date(d.session).toLocaleDateString('en-IN', {weekday: 'long', day: 'numeric', month: 'long'});
  $('#market').innerHTML = `<b>Nifty 50 ${fmt(m.nifty)}</b> <span class="${dir(m.chg)}">${pc(m.chg)}</span> on ${when}. ${fmt(m.above200)}% of stocks are above their 200-day average.${Date.now() - new Date(d.session) > 5 * 864e5 ? ' <b class="down">These prices are several days old.</b>' : ''}`;
  get('db/digest.json?v=' + encodeURIComponent(d.updated)).then(g => { const c = g?.changes; if (!c || g.session !== d.session) return; const go = a => a.slice(0, 6).map(x => `<a href="#${encodeURIComponent(x[0])}">${esc(x[1])}</a>`).join(', ') + (a.length > 6 ? ` and ${a.length - 6} more` : '');
    const t = [c.added.length && `<b>New on the shortlist:</b> ${go(c.added)}.`, c.dropped.length && `<b>Left it:</b> ${go(c.dropped)}.`].filter(Boolean).join(' '); if (t) $('#market').insertAdjacentHTML('beforeend', `<br>${t}`); });
  $('#filters').innerHTML = FILTERS.map(f => `<button data-f="${f[0]}" title="${esc(f[3])}">${f[1]}</button>`).join('');
  $('#filters').onclick = e => { const f = e.target.dataset.f; if (f) { filter = f; $('#q').value = ''; draw(); top0(); } };
  $('#sort').onchange = draw; $('#q').oninput = () => { if (location.hash === '' || location.hash === '#' || location.hash === '#/portfolios' || location.hash.startsWith('#/lists')) location.hash = '/stocks'; draw(); top0(); };
  $('#q').onkeydown = e => { if (e.key === 'Enter' && view[0]) { location.hash = encodeURIComponent(view[0].s); e.target.blur(); } };
  draw(); new IntersectionObserver(x => x[0].isIntersecting && more(), {root: phone.matches ? null : $('#list'), rootMargin: '600px'}).observe($('#more'));
  route();
});
})();
