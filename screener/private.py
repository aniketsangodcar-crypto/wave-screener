"""Private portfolio: deep-dive on your own holdings, AI verdicts, switch ideas.

- Holdings come from the PORTFOLIO_CSV secret: symbol,qty,buy_price,buy_date[,bucket]
- The dashboard tab is AES-256 encrypted with the PRIVATE_PASSWORD secret (decrypted in your browser).
- An email goes to EMAIL_TO via SMTP (SMTP_HOST/SMTP_PORT/SMTP_USER/SMTP_PASS secrets).
"""
import base64
import json
import math
import os
import smtplib
from datetime import date, datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from html import escape as e

from . import ai, news

AI_PROMPT = """You are a sober, sceptical Indian equity advisor reviewing a private investor's holdings.
Use ONLY the data given (numbers + headlines). Do not invent facts or numbers. If something is unknown, say so.

For each holding give:
- verdict: one of HOLD, ADD, TRIM, EXIT
- summary: 2-3 sentences on where the stock is heading and why (trend, valuation vs fair value/targets, news)
- institutions: one line on FII/DII/institutional activity IF the headlines or ownership numbers say anything, else "no fresh data"
- risks: one short line
- switch: if a listed alternative is clearly better (quality + trend), name it and why in one line, else ""

Also give portfolio_note: 2-3 sentences on the portfolio as a whole (concentration, sector tilt, what to do next).

Return JSON only:
{{"portfolio_note": "...", "holdings": {{"SYMBOL": {{"verdict": "", "summary": "", "institutions": "", "risks": "", "switch": ""}}}}}}

HOLDINGS:
{holdings}
"""


def _f(x, nd=1, pct=False):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "n/a"
    return f"{x * 100:.{nd}f}%" if pct else f"{x:,.{nd}f}"


def analyse(port, by_sym, candidates, base_review, books=None):
    """port: DataFrame of holdings. candidates: buyable screener rows. base_review: holdings.review output."""
    rules = {h["symbol"]: h for h in base_review}
    owned = {str(s).strip().upper() for s in port.get("symbol", [])}
    out = []
    for _, h in port.iterrows():
        sym = str(h["symbol"]).strip().upper()
        r = by_sym.get(sym)
        if not r or not r.get("tech"):
            out.append({"symbol": sym, "missing": True})
            continue
        t, f = r["tech"], r.get("fund") or {}
        qty, buy = float(h["qty"]), float(h["buy_price"])
        px = t["close"]
        try:
            bdate = datetime.strptime(str(h.get("buy_date", "")), "%Y-%m-%d").date()
            held = (date.today() - bdate).days
        except Exception:  # noqa: BLE001
            bdate, held = None, None
        eps, bv = f.get("trailingEps"), f.get("bookValue")
        graham = math.sqrt(22.5 * eps * bv) if eps and bv and eps > 0 and bv > 0 else None
        tgt = f.get("targetMeanPrice")
        div = f.get("dividendRate")
        exd = f.get("exDividendDate")
        try:
            exd = datetime.utcfromtimestamp(int(exd)).strftime("%d %b %Y") if exd else None
        except Exception:  # noqa: BLE001
            exd = None
        weak = (not r["gate"]) or t.get("rs", 50) < 50 or t["close"] < t["s200"]
        alts = []
        if weak:
            same = [c for c in candidates if c["symbol"] not in owned and c.get("industry") == r.get("industry")]
            rest = [c for c in candidates if c["symbol"] not in owned and c not in same]
            alts = [{"symbol": c["symbol"], "name": c.get("name", ""), "rs": c["tech"]["rs"],
                     "roe": (c.get("fund") or {}).get("returnOnEquity"), "why": c.get("signal", "")}
                    for c in (same + rest)[:3]]
        out.append({
            "symbol": sym, "name": r.get("name", sym), "industry": r.get("industry", ""),
            "qty": qty, "buy": buy, "buy_date": str(bdate or ""), "held_days": held,
            "ltcg": held is not None and held > 365,
            "price": px, "value": round(qty * px), "cost": round(qty * buy),
            "pnl": round(qty * (px - buy)), "pnl_pct": round((px / buy - 1) * 100, 1),
            "chg_1d": t["chg_1d"], "ret_1w": t.get("ret_1w"), "ret_1m": t.get("ret_1m"), "ret_3m": t["ret_3m"],
            "rs": t.get("rs"), "above_50": px > t["s50"], "above_200": px > t["s200"],
            "from_high": t["from_high"], "s50": round(t["s50"], 1), "s200": round(t["s200"], 1),
            "pe": f.get("trailingPE"), "roe": f.get("returnOnEquity"), "de": f.get("debtToEquity"),
            "graham": round(graham, 1) if graham else None,
            "target": tgt, "target_hi": f.get("targetHighPrice"), "target_lo": f.get("targetLowPrice"),
            "upside": round((tgt / px - 1) * 100, 1) if tgt else None,
            "analysts": f.get("numberOfAnalystOpinions"), "rating": f.get("recommendationKey"),
            "promoter": f.get("heldPercentInsiders"), "institutions": f.get("heldPercentInstitutions"),
            "div_rate": div, "div_yield": round(div / px * 100, 2) if div else None, "ex_div": exd,
            "gate": r["gate"], "gate_fails": r.get("gate_fails", []),
            "rule_action": rules.get(sym, {}).get("action"), "rule_why": rules.get(sym, {}).get("why"),
            "news": r.get("news") or [], "alts": alts, "books": (books or {}).get(sym) or {},
        })
    return out


def ai_review(items):
    good = [x for x in items if not x.get("missing")]
    for x in good:
        if not x["news"]:
            x["news"] = news.headlines(f'"{x["name"].replace("Limited", "").strip()}" share', days=7)
    blocks = []
    for x in good:
        heads = "\n".join(f"   - {n['date']}: {n['title']}" for n in x["news"][:6]) or "   - (no recent news)"
        alts = "; ".join(f"{a['symbol']} (RS {a['rs']}, ROE {_f(a['roe'], 0, True)})" for a in x["alts"]) or "none"
        blocks.append(
            f"{x['symbol']} ({x['name']}, {x['industry']}): bought {x['buy']} on {x['buy_date']}, now {x['price']} "
            f"(P&L {x['pnl_pct']}%, held {x['held_days']}d). Moves 1d {x['chg_1d']}% 1w {x['ret_1w']}% 1m {x['ret_1m']}% "
            f"3m {x['ret_3m']}%. RS {x['rs']}, above50DMA {x['above_50']}, above200DMA {x['above_200']}, "
            f"{x['from_high']}% from 52w high. PE {x['pe']}, ROE {x['roe']}, D/E {x['de']}. Graham value {x['graham']}, "
            f"analyst target {x['target']} ({x['analysts']} analysts, rating {x['rating']}). Promoter/insider {x['promoter']}, "
            f"institutions {x['institutions']}. Dividend {x['div_rate']} (yield {x['div_yield']}%), ex-date {x['ex_div']}. "
            f"Quality gate pass {x['gate']}. Rule engine says {x['rule_action']}: {x['rule_why']}. Alternatives: {alts}\n{heads}")
    out = ai.call_json(AI_PROMPT.format(holdings="\n\n".join(blocks))) if good else None
    out = out or {"portfolio_note": "", "holdings": {}}
    for x in good:
        x["ai"] = out.get("holdings", {}).get(x["symbol"], {})
    return out.get("portfolio_note", "")


def totals(items):
    g = [x for x in items if not x.get("missing")]
    cost, val = sum(x["cost"] for x in g), sum(x["value"] for x in g)
    day = sum(x["value"] - x["value"] / (1 + x["chg_1d"] / 100) for x in g)
    return {"cost": cost, "value": val, "pnl": val - cost, "pnl_pct": round((val / cost - 1) * 100, 2) if cost else 0,
            "day": round(day), "n": len(g)}


# ---------- HTML (shared by dashboard tab and email) ----------
VCOL = {"HOLD": "#8a9099", "ADD": "#3ccf91", "TRIM": "#f5d24a", "EXIT": "#ff5d5d"}


def _money(x):
    return f"{'-' if x < 0 else ''}₹{abs(x):,.0f}"


def _pc(x):
    if x is None:
        return "n/a"
    col = "#3ccf91" if x >= 0 else "#ff5d5d"
    return f"<span style='color:{col}'>{x:+.1f}%</span>"


def holding_html(x):
    if x.get("missing"):
        return f"<div class='card'><b>{e(x['symbol'])}</b> — no price data (check the symbol)</div>"
    a = x.get("ai") or {}
    v = a.get("verdict") or x.get("rule_action") or "-"
    vc = VCOL.get(v, "#8a9099")
    news_li = "".join(f"<li><a href='{e(n.get('link') or '#')}' style='color:#8a9099'>{e(n['date'])} · {e(n['title'][:110])}</a></li>"
                      for n in x["news"][:3])
    alts = ", ".join(f"{e(a2['symbol'])} (RS {a2['rs']})" for a2 in x["alts"])
    ltcg = "LTCG ✓" if x["ltcg"] else (f"LTCG in {366 - x['held_days']}d" if x["held_days"] is not None else "")
    return f"""<div class='card' style='background:#16181c;border:1px solid #262a30;border-radius:8px;padding:12px 14px;margin-bottom:10px'>
<div style='display:flex;justify-content:space-between'><span style='font-size:15px;font-weight:700'>{e(x['symbol'])}</span>
<span style='color:{vc};border:1px solid {vc};border-radius:4px;padding:1px 8px;font-size:12px'>{e(v)}</span></div>
<div style='color:#8a9099'>{e(x['name'][:45])} · {e(x['industry'] or '')}</div>
<div style='margin-top:6px'>Qty <b>{x['qty']:g}</b> @ <b>{x['buy']}</b> ({e(x['buy_date'])}) → <b>{x['price']}</b> ·
P&amp;L <b>{_money(x['pnl'])}</b> {_pc(x['pnl_pct'])} · {e(ltcg)}</div>
<div style='color:#8a9099;margin-top:4px'>Moves: 1d {_pc(x['chg_1d'])} · 1w {_pc(x['ret_1w'])} · 1m {_pc(x['ret_1m'])} · 3m {_pc(x['ret_3m'])}
· RS {x['rs']} · {'above' if x['above_200'] else 'BELOW'} 200DMA ({x['s200']}) · {x['from_high']}% from 52w high</div>
<div style='color:#8a9099;margin-top:4px'>Fair value (Graham) <b style='color:#e6e6e6'>{_f(x['graham'])}</b> ·
Analyst target <b style='color:#e6e6e6'>{_f(x['target'])}</b> ({_pc(x['upside'])}, {x['analysts'] or 0} analysts, {e(str(x['rating'] or 'n/a'))})
· PE {_f(x['pe'], 0)} · ROE {_f(x['roe'], 0, True)}</div>
<div style='color:#8a9099;margin-top:4px'>Ownership: promoter/insider {_f(x['promoter'], 1, True)} · institutions (FII+DII) {_f(x['institutions'], 1, True)}
· Dividend {_f(x['div_rate'], 2)} ({x['div_yield'] if x['div_yield'] is not None else 'n/a'}% yield){', ex-date ' + e(x['ex_div']) if x['ex_div'] else ''}</div>
<div style='margin-top:8px;padding-top:8px;border-top:1px dashed #262a30'>{e(a.get('summary') or x.get('rule_why') or '')}
{f"<br><span style='color:#8a9099'>Institutions:</span> {e(a['institutions'])}" if a.get('institutions') else ''}
{f"<br><span style='color:#8a9099'>Risks:</span> {e(a['risks'])}" if a.get('risks') else ''}
{f"<br><span style='color:#f5a524'>Switch idea:</span> {e(a['switch'])}" if a.get('switch') else (f"<br><span style='color:#8a9099'>Stronger alternatives:</span> {alts}" if alts else '')}</div>
{_books_line(x.get('books') or {})}
<ul style='margin:6px 0 0;padding-left:16px;color:#8a9099'>{news_li}</ul></div>"""


def _books_line(b):
    """What the two paper books' rules say about a stock you own."""
    if not b:
        return ""
    rk = b.get("rot_rank")
    mom = (f"momentum rank <b>#{rk}</b> of {b.get('rot_eligible') or '?'}" + (" · held by the rotation" if b.get("in_rot") else
           " (rotation buys the top 20)" if rk <= 20 else " (inside the top 40 the rotation keeps)" if rk <= 40 else " (too weak for the rotation)")) \
        if rk else "not in the momentum ranking (below its 200-day average or illiquid)"
    lt = ("<span style='color:#3ccf91'>passes</span> the long-term \"great business at a fair price\" screen" + (" · held by the long-term book" if b.get("in_lt") else "")) \
        if b.get("lt_pass") else "long-term screen: <span style='color:#f5a524'>fails</span> (" + e(", ".join(b.get("lt_fails") or [])[:120]) + ")"
    return f"<div style='margin-top:6px;color:#8a9099'>Paper books' view: {mom} · {lt}</div>"



def _vs_html(vs):
    if not vs:
        return ""
    rows = "".join(f"<tr><td style='padding:4px 12px 4px 0'>{e(v['book'])}</td><td>{e(v['since'])}</td>"
                   f"<td style='padding:0 12px'>{_pc(v['yours_pct'])}</td><td style='padding:0 12px'>{_pc(v['book_pct'])}</td>"
                   f"<td style='padding:0 12px'>{_pc(v['nifty_pct'])}</td></tr>" for v in vs)
    return ("<div style='margin-top:12px'><b>Your holdings vs the paper books</b> <span style='color:#8a9099'>(same start date, your current quantities, "
            "price change only)</span><table style='margin-top:6px;border-collapse:collapse'><tr style='color:#8a9099'><td>Compared with</td><td>Since</td>"
            f"<td style='padding:0 12px'>Your holdings</td><td style='padding:0 12px'>Book</td><td style='padding:0 12px'>Nifty 50</td></tr>{rows}</table></div>")


def section_html(items, note, run_at, vs=None):
    t = totals(items)
    if not items:
        return ("<div class='empty'>No holdings yet. Add them to the PORTFOLIO_CSV secret "
                "(symbol,qty,buy_price,buy_date) and run the workflow.</div>")
    head = f"""<div style='display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px'>
<div class='kpi'><b>{_money(t['value'])}</b><span>value · {t['n']} holdings</span></div>
<div class='kpi'><b>{_money(t['pnl'])}</b><span>total P&amp;L ({t['pnl_pct']:+.2f}%)</span></div>
<div class='kpi'><b>{_money(t['day'])}</b><span>last day's move</span></div>
<div class='kpi'><b>{_money(t['cost'])}</b><span>invested</span></div></div>"""
    note_html = f"<div class='mood' style='margin:12px 0'>{e(note)}</div>" if note else ""
    order = {"EXIT": 0, "TRIM": 1, "ADD": 2, "HOLD": 3}
    body = "".join(holding_html(x) for x in sorted(
        items, key=lambda x: order.get((x.get("ai") or {}).get("verdict") or x.get("rule_action"), 4)))
    return f"<div class='sub'>As of {e(run_at)}</div>{head}{_vs_html(vs)}{note_html}<div style='margin-top:12px'>{body}</div>"


# ---------- encryption (matches WebCrypto in the page) ----------
ITER = 250000


def encrypt(html, password):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    salt, iv = os.urandom(16), os.urandom(12)
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITER).derive(password.encode())
    ct = AESGCM(key).encrypt(iv, html.encode(), None)
    b = lambda x: base64.b64encode(x).decode()  # noqa: E731
    return {"s": b(salt), "i": b(iv), "c": b(ct), "n": ITER}


# ---------- email ----------
def should_email():
    return os.getenv("SEND_EMAIL") == "1"


def send_email(items, note, run_at, dashboard_url=""):
    host, user, pw, to = (os.getenv(k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASS", "EMAIL_TO"))
    if not (host and user and pw and to):
        print("[email] skipped: SMTP_HOST/SMTP_USER/SMTP_PASS/EMAIL_TO not all set")
        return False
    port = int(os.getenv("SMTP_PORT") or 587)
    t = totals(items)
    css = ".kpi{background:#16181c;border:1px solid #262a30;border-radius:8px;padding:10px 12px}.kpi b{display:block;font-size:18px}" \
          ".kpi span{color:#8a9099;font-size:11px}.mood{color:#f5a524}.sub{color:#8a9099}"
    html = f"""<html><head><style>{css}</style></head><body style='background:#0e0f11;color:#e6e6e6;
font:13px/1.5 Menlo,monospace;padding:16px'><h2 style='color:#f5a524;margin:0 0 6px'>Portfolio check · {e(run_at)}</h2>
{section_html(items, note, run_at)}
{f"<p><a href='{e(dashboard_url)}#private' style='color:#f5a524'>Open private dashboard</a></p>" if dashboard_url else ''}
<p style='color:#8a9099;font-size:11px'>Automated screen using free data and AI. Not investment advice.</p></body></html>"""
    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"Portfolio: {_money(t['pnl'])} ({t['pnl_pct']:+.1f}%) · {datetime.now().strftime('%d %b')}"
    msg["From"], msg["To"] = user, to
    msg.attach(MIMEText(html, "html", "utf-8"))
    try:
        if port == 465:
            s = smtplib.SMTP_SSL(host, port, timeout=30)
        else:
            s = smtplib.SMTP(host, port, timeout=30)
            s.starttls()
        s.login(user, pw)
        s.sendmail(user, [to], msg.as_string())
        s.quit()
        print(f"[email] sent to {to[:3]}***")
        return True
    except Exception as ex:  # noqa: BLE001
        print(f"[email] failed: {ex}")
        return False
