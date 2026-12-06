"""Rebalance-day email: exactly what to sell and buy at the next open."""
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from html import escape as e


def send(subject, html):
    host, user, pw, to = (os.getenv(k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASS", "EMAIL_TO"))
    if not (host and user and pw and to):
        print("[notify] skipped: SMTP_HOST/SMTP_USER/SMTP_PASS/EMAIL_TO not all set")
        return False
    port = int(os.getenv("SMTP_PORT") or 587)
    msg = MIMEMultipart("alternative")
    msg["Subject"], msg["From"], msg["To"] = subject, user, to
    msg.attach(MIMEText(html, "html", "utf-8"))
    try:
        s = smtplib.SMTP_SSL(host, port, timeout=30) if port == 465 else smtplib.SMTP(host, port, timeout=30)
        if port != 465:
            s.starttls()
        s.login(user, pw)
        s.sendmail(user, [to], msg.as_string())
        s.quit()
        print(f"[notify] email sent: {subject}")
        return True
    except Exception as ex:  # noqa: BLE001
        print(f"[notify] failed: {ex}")
        return False


def _rows(items, cols):
    if not items:
        return "<tr><td colspan='9' style='color:#8a9099'>none</td></tr>"
    return "".join("<tr>" + "".join(f"<td style='padding:3px 10px 3px 0'>{e(str(it.get(c, '')))}</td>" for c in cols) + "</tr>"
                   for it in items)


def rebalance_email(pending, summary, names, url=""):
    o = pending.get("orders") or {}
    nm = lambda lst: [{**x, "name": names.get(x["symbol"], "")[:28]} for x in lst]  # noqa: E731
    th = "style='text-align:left;color:#8a9099;padding-right:10px'"
    head = lambda *h: "<tr>" + "".join(f"<th {th}>{x}</th>" for x in h) + "</tr>"  # noqa: E731
    mood = "Nifty below its 200-day average: 50% invested, rest in a liquid fund" if pending.get("bear") else "Nifty above its 200-day average: fully invested"
    html = f"""<html><body style='background:#0e0f11;color:#e6e6e6;font:13px/1.5 Menlo,monospace;padding:16px'>
<h2 style='color:#f5a524;margin:0'>Momentum rotation · orders for the next open</h2>
<p style='color:#8a9099'>Signal {e(pending['signal_date'])} · {e(mood)} · book value Rs {summary.get('equity', 0):,} ({summary.get('return_pct', 0):+.2f}% since {e(str(summary.get('since')))})</p>
<h3 style='color:#ff5d5d'>SELL ({len(o.get('sell', []))})</h3><table>{head('Stock', 'Name', 'Qty', 'Last close', 'Why')}{_rows(nm(o.get('sell', [])), ['symbol', 'name', 'qty', 'est_price', 'why'])}</table>
{f"<h3 style='color:#f5a524'>TRIM ({len(o['trim'])})</h3><table>{head('Stock', 'Name', 'Qty', 'Last close')}{_rows(nm(o['trim']), ['symbol', 'name', 'qty', 'est_price'])}</table>" if o.get('trim') else ''}
<h3 style='color:#3ccf91'>BUY ({len(o.get('buy', []))})</h3><table>{head('Stock', 'Name', 'Qty', 'Last close', 'Amount Rs')}{_rows(nm(o.get('buy', [])), ['symbol', 'name', 'qty', 'est_price', 'amount'])}</table>
<p>Keep unchanged: {e(', '.join(o.get('keep', [])) or 'none')}</p>
<p style='color:#8a9099'>Place sells first, then buys, as after-market or opening orders. Quantities assume about Rs {o.get('slot', 0):,} per stock at today's close; adjust slightly to the actual open.</p>
{f"<p><a href='{e(url)}#rot' style='color:#f5a524'>Open the Rotation tab</a></p>" if url else ''}
<p style='color:#8a9099;font-size:11px'>Rules-based paper strategy on free data. Not investment advice.</p></body></html>"""
    n_s, n_b = len(o.get("sell", [])), len(o.get("buy", []))
    return send(f"Rotation: sell {n_s}, buy {n_b} at next open ({pending['signal_date']})", html)
