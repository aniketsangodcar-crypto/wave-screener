"""Static dashboard for GitHub Pages: actions first, full table one click away."""
import json
import os
from html import escape as e

import re

from . import config as C

_ROW = re.compile(r"<div class='row'>.*?</div>")
_KV = re.compile(r"([A-Za-z0-9/%&;]+) <b>([^<]*)</b>((?: \([^)]*\))?)")

CSS = """
:root{--bg:#0e0f11;--card:#16181c;--line:#262a30;--tx:#e6e6e6;--mut:#8a9099;--amb:#f5a524;
--grn:#3ccf91;--red:#ff5d5d;--yel:#f5d24a}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);
font:13px/1.5 'JetBrains Mono',ui-monospace,Menlo,monospace}
.wrap{max-width:1180px;margin:0 auto;padding:24px 16px 60px}
h1{font-size:20px;margin:0;color:var(--amb);letter-spacing:.5px}
h2{font-size:13px;text-transform:uppercase;letter-spacing:1.5px;color:var(--mut);margin:28px 0 10px;
border-bottom:1px solid var(--line);padding-bottom:6px}
.sub{color:var(--mut);margin-top:4px}.mood{margin-top:10px;color:var(--amb)}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-top:18px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:10px 12px}
.kpi b{display:block;font-size:18px}.kpi>span{color:var(--mut);font-size:11px}.kpi b span{font-size:inherit}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:10px}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:12px 14px}
.card .top{display:flex;justify-content:space-between;align-items:baseline}
.sym{font-size:15px;font-weight:700}.tag{font-size:11px;padding:2px 7px;border-radius:4px;border:1px solid}
.buy{color:var(--grn);border-color:var(--grn)}.watch{color:var(--yel);border-color:var(--yel)}
.avoid,.exit{color:var(--red);border-color:var(--red)}.review{color:var(--yel);border-color:var(--yel)}
.hold{color:var(--mut);border-color:var(--mut)}
.row span{white-space:nowrap}.row{display:flex;gap:4px 14px;flex-wrap:wrap;color:var(--mut);margin-top:6px}.row b{color:var(--tx);font-weight:500}
.ai{margin-top:8px;padding-top:8px;border-top:1px dashed var(--line);color:#cfd3d8}
.news{margin:6px 0 0;padding-left:16px;color:var(--mut)}.news a{color:var(--mut)}
.empty{color:var(--mut);padding:10px 0}
table{width:100%;border-collapse:collapse;font-size:12px}th,td{padding:6px 8px;border-bottom:1px solid var(--line);
text-align:right}th:first-child,td:first-child{text-align:left}th{color:var(--mut);cursor:pointer;position:sticky;top:0;
background:var(--bg)}details summary{cursor:pointer;color:var(--amb);margin:24px 0 8px}
.pos{color:var(--grn)}.neg{color:var(--red)}.foot{color:var(--mut);margin-top:30px;font-size:11px}
.tabs{position:sticky;top:0;z-index:5;background:var(--bg);display:flex;gap:4px;overflow-x:auto;margin:18px 0 0;
border-bottom:1px solid var(--line)}.tabs a{padding:10px 14px;color:var(--mut);text-decoration:none;white-space:nowrap;
border-bottom:2px solid transparent}.tabs a.on{color:var(--amb);border-bottom-color:var(--amb)}
.pane{display:none}.pane.on{display:block}.lock{max-width:360px;margin:40px auto;text-align:center}
.lock input{width:100%;padding:10px;background:var(--card);border:1px solid var(--line);color:var(--tx);border-radius:6px;
font:inherit;margin:10px 0}.lock button{padding:9px 18px;background:var(--amb);border:0;border-radius:6px;font:inherit;
font-weight:700;cursor:pointer}.err{color:var(--red);min-height:18px}
"""

JS = """
function show(t){document.querySelectorAll('.pane').forEach(p=>p.classList.toggle('on',p.id==='p-'+t));
document.querySelectorAll('.tabs a').forEach(a=>a.classList.toggle('on',a.dataset.t===t));}
document.querySelectorAll('.tabs a').forEach(a=>a.onclick=ev=>{ev.preventDefault();show(a.dataset.t);
try{history.replaceState(null,'','#'+a.dataset.t)}catch(e){}});
show((location.hash||'#overview').slice(1));
async function unlock(pw){const P=window.PRIV;if(!P)return false;const enc=new TextEncoder();
const b=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
const km=await crypto.subtle.importKey('raw',enc.encode(pw),'PBKDF2',false,['deriveKey']);
const key=await crypto.subtle.deriveKey({name:'PBKDF2',salt:b(P.s),iterations:P.n,hash:'SHA-256'},km,
{name:'AES-GCM',length:256},false,['decrypt']);
try{const pt=await crypto.subtle.decrypt({name:'AES-GCM',iv:b(P.i)},key,b(P.c));
document.getElementById('priv-body').innerHTML=new TextDecoder().decode(pt);
document.getElementById('priv-lock').style.display='none';try{sessionStorage.setItem('wpw',pw)}catch(e){}return true}
catch(e){return false}}
const f=document.getElementById('priv-form');if(f){f.onsubmit=async ev=>{ev.preventDefault();
const ok=await unlock(document.getElementById('priv-pw').value);
document.getElementById('priv-err').textContent=ok?'':'Wrong password';};
try{const s=sessionStorage.getItem('wpw');if(s)unlock(s)}catch(e){}}
document.querySelectorAll('th').forEach((th,i)=>th.onclick=()=>{const tb=th.closest('table').tBodies[0];
const rows=[...tb.rows];const asc=th.dataset.asc!=='1';th.dataset.asc=asc?'1':'0';
rows.sort((a,b)=>{const x=a.cells[i].dataset.v??a.cells[i].innerText,y=b.cells[i].dataset.v??b.cells[i].innerText;
const nx=parseFloat(x),ny=parseFloat(y);return (isNaN(nx)||isNaN(ny)?x.localeCompare(y):nx-ny)*(asc?1:-1)});
rows.forEach(r=>tb.appendChild(r))});
"""


def _cls(sig):
    s = sig.split()[0].lower()
    return {"buy": "buy", "watch": "watch", "avoid": "avoid", "extended": "hold"}.get(s, "hold")


def _inr(x):
    return f"₹{x:,.0f}"


def _ai_html(r):
    a = r.get("ai")
    if not a:
        return ""
    s = a.get("sentiment", 0)
    dot = "🟢" if s > 0 else "🔴" if s < 0 else "⚪"
    bits = [f"{dot} {e(a.get('one_line', ''))}"]
    if a.get("catalyst"):
        bits.append(f"<br>Catalyst: {e(a['catalyst'])}")
    if a.get("red_flag"):
        bits.append(f"<br><span class='neg'>⚠ {e(a.get('flag_reason', ''))}</span>")
    return f"<div class='ai'>{''.join(bits)}</div>"


def _news_html(r):
    n = r.get("news") or []
    if not n:
        return ""
    items = "".join(f"<li><a href='{e(x['link'] or '#')}' target='_blank'>{e(x['date'])} · {e(x['title'][:110])}</a></li>"
                    for x in n[:3])
    return f"<ul class='news'>{items}</ul>"


def _mom_card(r):
    t, p = r["tech"], r.get("plan", {})
    plan = (f"<div class='row'>Entry <b>{p.get('entry')}</b> Stop <b>{p.get('stop')}</b> (-{p.get('stop_pct')}%) "
            f"2R <b>{p.get('target_2r')}</b></div><div class='row'>Qty <b>{p.get('qty')}</b> "
            f"Value <b>{_inr(p.get('value', 0))}</b> Max loss <b>{_inr(p.get('max_loss', 0))}</b></div>") if p else ""
    return (f"<div class='card'><div class='top'><span class='sym'>{e(r['symbol'])}</span>"
            f"<span class='tag {_cls(r['signal'])}'>{e(r['signal'])}</span></div>"
            f"<div class='sub'>{e(str(r.get('name', ''))[:40])} · {e(str(r.get('industry', '') or ''))}</div>"
            f"<div class='row'>RS <b>{t['rs']}</b> 52wH <b>{t['from_high']}%</b> 3m <b>{t['ret_3m']}%</b> "
            f"Vol <b>{t['vol_x']}x</b> vs50DMA <b>+{t['ext50']}%</b></div>{plan}{_ai_html(r)}{_news_html(r)}</div>")


def _core_card(r):
    t, f, p = r["tech"], r["fund"], r["plan_core"]
    roe = f.get("returnOnEquity") or 0
    de = f.get("debtToEquity")
    pe = f.get("trailingPE")
    return (f"<div class='card'><div class='top'><span class='sym'>{e(r['symbol'])}</span>"
            f"<span class='tag buy'>Quality {r['qscore']}</span></div>"
            f"<div class='sub'>{e(str(r.get('name', ''))[:40])}</div>"
            f"<div class='row'>ROE <b>{roe:.0%}</b> D/E <b>{'-' if de is None else f'{de / 100:.2f}x'}</b> "
            f"PE <b>{'-' if not pe else f'{pe:.0f}'}</b> RS <b>{t['rs']}</b></div>"
            f"<div class='row'>Price <b>{t['close']}</b> Qty <b>{p['qty']}</b> ({_inr(p['value'])}) "
            f"Review if &lt; <b>{p['review_below']}</b> (200DMA)</div>{_ai_html(r)}{_news_html(r)}</div>")


def _hold_card(h):
    pnl = h.get("pnl_pct")
    pc = "" if pnl is None else f"<b class='{'pos' if pnl >= 0 else 'neg'}'>{pnl:+.1f}%</b>"
    return (f"<div class='card'><div class='top'><span class='sym'>{e(h['symbol'])}</span>"
            f"<span class='tag {h['action'].lower()}'>{h['action']}</span></div>"
            f"<div class='row'>{e(h.get('bucket', ''))} · P&amp;L {pc} · {_inr(h.get('value', 0))}</div>"
            f"<div class='ai'>{e(h['why'])}</div></div>")


def _cards(items, fn, empty):
    return f"<div class='cards'>{''.join(fn(x) for x in items)}</div>" if items else f"<div class='empty'>{empty}</div>"


def _table(rows):
    head = ["Symbol", "Gate", "Trend", "RS", "52wH%", "3m%", "1d%", "Vol x", "ROE", "D/E", "Signal"]
    body = []
    for r in rows:
        t, f = r["tech"], r["fund"] or {}
        roe = f.get("returnOnEquity")
        de = f.get("debtToEquity")
        body.append(
            f"<tr><td>{e(r['symbol'])}</td><td>{'✓' if r['gate'] else '✗'}</td><td>{'✓' if t['trend_ok'] else '·'}</td>"
            f"<td>{t['rs']}</td><td>{t['from_high']}</td><td>{t['ret_3m']}</td>"
            f"<td class='{'pos' if t['chg_1d'] >= 0 else 'neg'}'>{t['chg_1d']}</td><td>{t['vol_x']}</td>"
            f"<td data-v='{roe or -1}'>{'-' if roe is None else f'{roe:.0%}'}</td>"
            f"<td data-v='{de if de is not None else 999}'>{'-' if de is None else f'{de / 100:.2f}'}</td>"
            f"<td>{e(r.get('signal', ''))}</td></tr>")
    return (f"<table><thead><tr>{''.join(f'<th>{h}</th>' for h in head)}</tr></thead>"
            f"<tbody>{''.join(body)}</tbody></table>")


def _curve(hist):
    """Tiny SVG: portfolio P&L % vs Nifty % since the first snapshot."""
    if len(hist) < 2:
        return "<div class='empty'>Chart appears after 2+ days of history.</div>"
    n0 = hist[0]["nifty"] or 1
    port = [(h["total_pnl"] / max(h["invested"] + 1e-9, 1)) * 100 if h["invested"] else 0 for h in hist]
    nif = [((h["nifty"] or n0) / n0 - 1) * 100 for h in hist]
    lo, hi = min(port + nif + [0]), max(port + nif + [0])
    rng = (hi - lo) or 1
    W, H = 700, 140
    def pts(v):
        return " ".join(f"{i * W / (len(v) - 1):.1f},{H - (x - lo) / rng * H:.1f}" for i, x in enumerate(v))
    zero = H - (0 - lo) / rng * H
    return (f"<svg viewBox='0 0 {W} {H}' preserveAspectRatio='none' style='width:100%;height:140px;background:var(--card);border:1px solid var(--line);"
            f"border-radius:8px'><line x1='0' x2='{W}' y1='{zero:.1f}' y2='{zero:.1f}' stroke='#333' stroke-dasharray='4'/>"
            f"<polyline fill='none' stroke='#8a9099' stroke-width='1.5' points='{pts(nif)}'/>"
            f"<polyline fill='none' stroke='#f5a524' stroke-width='2' points='{pts(port)}'/></svg>"
            f"<div class='sub'><span style='color:var(--amb)'>━ Paper book</span> &nbsp; <span>━ Nifty 50</span> "
            f"&nbsp; {e(hist[0]['date'])} → {e(hist[-1]['date'])}</div>")


def _sgn(x, suf="%"):
    if x is None:
        return "-"
    if not suf:
        x = round(x)
        if x == 0:
            return "₹0"
    return f"<span class='{'pos' if x >= 0 else 'neg'}'>{x:+,.2f}{suf}</span>" if suf else \
        f"<span class='{'pos' if x >= 0 else 'neg'}'>{'+' if x >= 0 else '-'}₹{abs(x):,.0f}</span>"


def _paper_html(pp):
    if not pp:
        return ""
    s = pp["summary"]
    if not s["open"] and not s["closed"]:
        return ("<h2>Paper track record · ₹10K per signal</h2><div class='empty'>Starts with the next after-close run: "
                "every new BUY / core pick gets a notional ₹10,000 ticket and is tracked to exit.</div>")
    kpis = f"""<div class="kpis">
<div class="kpi"><b>{_sgn(s['total_pnl'], '')}</b><span>total P&amp;L ({_sgn(s['total_ret'])})</span></div>
<div class="kpi"><b>{_sgn(s['unrealized'], '')}</b><span>open · {s['open']} positions</span></div>
<div class="kpi"><b>{_sgn(s['realized'], '')}</b><span>booked · {s['closed']} closed</span></div>
<div class="kpi"><b>{'-' if s['win_rate'] is None else str(s['win_rate']) + '%'}</b><span>win rate (avg W {s['avg_win'] or '-'}% / L {s['avg_loss'] or '-'}%)</span></div>
<div class="kpi"><b>{_sgn(s['avg_alpha'])}</b><span>avg edge vs Nifty, same days</span></div>
<div class="kpi"><b>{_sgn(s['wave']['ret'])} / {_sgn(s['core']['ret'])}</b><span>waves ({s['wave']['n']}) / core ({s['core']['n']})</span></div>
</div>"""
    head = ("<tr><th>Symbol</th><th>Type</th><th>Entry date</th><th>Qty</th><th>Entry</th><th>Invested</th><th>{px}</th>"
            "<th>Days</th><th>P&amp;L</th><th>P&amp;L %</th><th>Nifty %</th><th>Edge</th>{extra}</tr>")
    def row(p, closed):
        px = p.get("exit_price") if closed else p.get("last_price")
        extra = (f"<td>{p.get('exit_date', '')}</td><td>{e(p.get('reason', ''))}</td>" if closed else
                 f"<td>{p.get('target') or '-'}</td><td>{p.get('stop') or '-'}</td>")
        return (f"<tr><td>{e(p['symbol'])}</td><td>{p['strategy']}</td><td>{p['entry_date']}</td><td>{p['qty']:g}</td>"
                f"<td>{p['entry_price']}</td><td>{_inr(p['invested'])}</td>"
                f"<td>{px}</td><td>{p.get('days', 0)}</td><td data-v='{p.get('pnl', 0)}'>{_sgn(p.get('pnl', 0), '')}</td>"
                f"<td data-v='{p.get('pnl_pct', 0)}'>{_sgn(p.get('pnl_pct', 0))}</td><td>{_sgn(p.get('nifty_pct'))}</td>"
                f"<td data-v='{p.get('alpha', 0)}'>{_sgn(p.get('alpha'))}</td>{extra}</tr>")
    op = sorted(pp["open"], key=lambda p: -p.get("pnl_pct", 0))
    cl = sorted(pp["closed"], key=lambda p: p.get("exit_date", ""), reverse=True)
    open_t = (f"<table><thead>{head.format(px='Now', extra='<th>Target</th><th>Stop</th>')}</thead><tbody>"
              f"{''.join(row(p, False) for p in op)}</tbody></table>") if op else "<div class='empty'>No open positions.</div>"
    booked = sum(p.get("pnl", 0) for p in cl)
    closed_t = (f"<h2>Closed trades · booked {_sgn(booked, '')} on {len(cl)} trades</h2><table><thead>"
                f"{head.format(px='Exit', extra='<th>Exit date</th><th>Why</th>')}</thead><tbody>"
                f"{''.join(row(p, True) for p in cl)}</tbody></table>") if cl else \
        "<h2>Closed trades</h2><div class='empty'>None yet. Each trade exits at +5% target, its stop, or a trend break.</div>"
    return (f"<h2>Paper track record · ₹10K per stock · +5% target · since {e(s['since'] or '')}</h2>{kpis}"
            f"<div style='margin-top:12px'>{_curve(pp.get('history', []))}</div>"
            f"<h2>Open paper positions</h2>{open_t}{closed_t}")


def _private_pane(result):
    st = result.get("private_state")
    if st == "no_holdings":
        return ("<div class='empty'>No holdings yet. Add them to the <b>PORTFOLIO_CSV</b> secret "
                "(symbol,qty,buy_price,buy_date) and run the workflow.</div>")
    if st != "ok":
        return "<div class='empty'>Private tab is locked until the <b>PRIVATE_PASSWORD</b> secret is set.</div>"
    blob = json.dumps(result["private_enc"])
    return (f"<script>window.PRIV={blob};</script><div id='priv-lock' class='lock'><div style='font-size:28px'>🔒</div>"
            "<div>Private portfolio</div><form id='priv-form'><input id='priv-pw' type='password' "
            "placeholder='Password' autocomplete='current-password'><button>Unlock</button></form>"
            "<div id='priv-err' class='err'></div><div class='sub'>Encrypted (AES-256). Decrypts only in your browser.</div></div>"
            "<div id='priv-body'></div>")


def _overview(result):
    k = result["stats"]
    pp = (result.get("paper") or {}).get("summary") or {}
    top = list({r["symbol"]: r for r in result["core"][:3] + result["momentum"][:3]}.values())
    quick = "".join(f"<li><b>{e(r['symbol'])}</b> · {e(r.get('signal') or 'core pick')} · RS {r['tech']['rs']}</li>" for r in top)
    paper_line = (f"<div class='kpi'><b>{_sgn(pp.get('total_ret'))}</b><span>paper book · {pp.get('open', 0)} open / "
                  f"{pp.get('closed', 0)} closed</span></div>") if pp else ""
    return f"""{f"<div class='mood'>{e(result['market_mood'])}</div>" if result.get('market_mood') else ''}
<div class="kpis">
<div class="kpi"><b>{k['universe']}</b><span>stocks scanned</span></div>
<div class="kpi"><b>{k['gate']}</b><span>pass Buffett gate</span></div>
<div class="kpi"><b>{k['trend']}</b><span>gate + uptrend</span></div>
<div class="kpi"><b>{len(result['momentum'])}</b><span>breakouts today</span></div>
{paper_line}
</div><h2>Today's shortlist</h2><ul>{quick or '<li>Nothing today.</li>'}</ul>
<div class='sub'>Details in the Signals tab. Paper results in Track record. Your own holdings in Private.</div>"""


def write(result, all_rows):
    os.makedirs(C.DOCS_DIR, exist_ok=True)
    hold_html = ""
    if C.PUBLISH_HOLDINGS and result.get("holdings"):
        hold_html = "<h2>Your holdings</h2>" + _cards(result["holdings"], _hold_card, "")
    signals = (f"{hold_html}<h2>Ride the wave · breakouts today</h2>"
               f"{_cards(result['momentum'], _mom_card, 'No clean breakouts this run. Patience is a position.')}"
               f"<h2>Buffett core · quality in a healthy trend</h2>{_cards(result['core'], _core_card, 'No core candidates.')}"
               f"<h2>On deck · uptrend, waiting for trigger</h2>{_cards(result['watch'], _mom_card, 'Nothing on deck.')}")
    tabs = [("overview", "Overview"), ("signals", "Signals"), ("paper", "Track record"),
            ("table", f"All stocks ({len(all_rows)})"), ("private", "🔒 Private")]
    panes = {"overview": _overview(result), "signals": signals,
             "paper": _paper_html(result.get("paper")) or "<div class='empty'>No paper trades yet.</div>",
             "table": _table(all_rows), "private": _private_pane(result)}
    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Wave Screener</title>
<link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;700&display=swap" rel="stylesheet">
<style>{CSS}</style></head><body><div class="wrap">
<h1>WAVE SCREENER</h1><div class="sub">Buffett gate → trend timing → AI veto · updated {e(result['run_at_ist'])}</div>
<nav class="tabs">{''.join(f"<a href='#{t}' data-t='{t}'>{lbl}</a>" for t, lbl in tabs)}</nav>
{''.join(f"<section class='pane' id='p-{t}'>{panes[t]}</section>" for t, _ in tabs)}
<div class="foot">Free data: NSE constituents, Yahoo Finance, Google News. AI: {e(result.get('ai_model') or 'off')}.
Rules-based screen, not investment advice. Sizing: risk {C.RISK_PCT:.0%} of capital per wave trade, stop ≤ {C.MAX_STOP:.0%}.</div>
</div><script>{JS}</script></body></html>"""
    html = _ROW.sub(lambda m: _KV.sub(r"<span>\1 <b>\2</b>\3</span>", m.group(0)), html)
    with open(os.path.join(C.DOCS_DIR, "index.html"), "w") as f:
        f.write(html)
    public = {k2: v for k2, v in result.items() if (C.PUBLISH_HOLDINGS or k2 != "holdings") and k2 != "private_enc"}
    with open(os.path.join(C.DOCS_DIR, "data.json"), "w") as f:
        json.dump(public, f, default=str)
