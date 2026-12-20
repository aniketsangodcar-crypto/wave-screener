"""Telegram alerts, low-noise (Phase 6, 20 Dec 2026). Exactly four triggers, nothing else:

  1. verdict change for a stock you hold or plan to buy
  2. a NEW BUY backed by >= 4 positive pillars
  3. an invalidation level hit (held / planned / yesterday's BUY list)
  4. stale-data failure (the run could not get prices for the latest session)

Every alert says: stock, verdict, price, plan, why. Each alert is sent once per session (re-runs are silent).
Planned buys: rows in the portfolio CSV with bucket "planned", or the PLANNED_BUYS variable ("SYM1,SYM2").
"""
import json
import os

from . import config as C
from . import telegram

MIN_PILLARS_NEW_BUY = 4


def _sent_path():
    return os.path.join(C.DATA_DIR, "verdict_alerts_sent.json")


def _load_sent(session):
    try:
        with open(_sent_path()) as f:
            d = json.load(f)
        return set(d.get("keys", [])) if d.get("session") == session else set()
    except (OSError, ValueError):
        return set()


def _save_sent(session, keys):
    with open(_sent_path(), "w") as f:
        json.dump({"session": session, "keys": sorted(keys)}, f)


def watched(port):
    held, planned = set(), {s.strip().upper() for s in os.getenv("PLANNED_BUYS", "").split(",") if s.strip()}
    try:
        for s, b in zip(port.get("symbol", []), port.get("bucket", [None] * len(port.get("symbol", [])))):
            s = str(s).strip().upper()
            (planned if str(b).strip().lower() == "planned" else held).add(s)
    except Exception:                               # noqa: BLE001 - any portfolio shape: alert on nothing extra
        pass
    return held, planned


def _plan_txt(p):
    if not p:
        return "no plan (verdict does not allow a buy)"
    return (f"entry Rs {p['entry']:,} ({p['entry_type']}) · stop Rs {p['stop']:,} · T1 Rs {p['target1']:,} · "
            f"T2 Rs {p['target2']:,} · risk {p['risk_pct']}% · invalid below Rs {p['invalidation']:,}")


def _msg(head, s, v):
    px = v.get("price")
    why = v.get("reason", "")
    caps = ("\nCapped by: " + "; ".join(v["caps"][:2])) if v.get("caps") else ""
    pill = " ".join(("●" if x > 0 else "○" if x == 0 else "✕") for x in v.get("dots", []))
    return (f"<b>{head}: {s}</b> → <b>{v['verdict']}</b> at Rs {px:,.2f}\n{pill}  {why}{caps}\nPlan: {_plan_txt(v.get('plan'))}"
            if px else f"<b>{head}: {s}</b> → <b>{v['verdict']}</b>\n{why}")


def build(verdicts, chg, prev_doc, port, session, meta):
    """Returns [(key, text)] - pure function, tested offline."""
    out = []
    held, planned = watched(port)
    mine = held | planned
    if meta.get("stale"):
        out.append((f"stale:{session}", "⚠️ <b>Stale data</b>: this run did not get prices for the latest session. "
                                        f"All BUY/ACCUMULATE calls are blocked.\n{meta.get('freshness_message') or ''}"))
    for s, c in sorted(chg.items()):
        if s in mine and s in verdicts:
            arrow = "▲" if c["dir"] == "up" else "▼"
            tag = "Holding" if s in held else "Planned buy"
            out.append((f"chg:{s}:{c['from']}>{c['to']}", _msg(f"{arrow} {tag} verdict {c['from']} → {c['to']}", s,
                                                             verdicts[s])))
    base = (prev_doc.get("baseline") if prev_doc.get("session") == session else prev_doc.get("current")) or {}
    if not base:                                   # first run: nothing to compare with - seed silently, no flood of "new BUY"
        return out
    for s, v in verdicts.items():
        if v["verdict"] == "BUY" and v["positive"] >= MIN_PILLARS_NEW_BUY and (base.get(s) or {}).get("verdict") != "BUY":
            out.append((f"buy:{s}", _msg(f"🟢 New BUY ({v['positive']}/5 pillars)", s, v)))
    for s, b in base.items():
        if s not in verdicts or not b.get("invalidation"):
            continue
        if not (s in mine or b.get("verdict") == "BUY"):
            continue
        px = verdicts[s].get("price")
        if px is not None and px <= b["invalidation"]:
            out.append((f"inv:{s}:{b['invalidation']}", _msg(f"🔴 Invalidation hit (Rs {b['invalidation']:,})", s,
                                                           verdicts[s])))
    return out


def run(verdicts, chg, prev_doc, port, session, meta, url=""):
    msgs = build(verdicts, chg, prev_doc, port, session, meta)
    sent = _load_sent(session)
    new = [(k, t) for k, t in msgs if k not in sent]
    for k, t in new:
        telegram.send(t + (f"\n{url}" if url else ""))
        sent.add(k)
    _save_sent(session, sent)
    print(f"[verdict alerts] {len(new)} sent, {len(msgs) - len(new)} already sent this session")
    return new
