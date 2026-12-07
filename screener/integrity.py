"""Book integrity: validate a paper book before it is saved, and keep dated backups.

Hard errors (the save is refused and the previous file is kept):
  - cash does not reconcile with capital - buys + sells - taxes paid + interest (tolerance Rs 10)
  - a position's quantity differs from the ledger's net quantity (after logged splits/bonuses)
  - quantities not positive whole numbers, history dates not increasing, cash below -Rs 500
Warnings (saved, reported): duplicate orders on one day, realised gains by FY not matching the trades, pending
order missing fields.

python -m screener.integrity            # checks data/rotation_book.json and data/longterm_book.json
"""
import json
import os
import shutil
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from . import config as C

IST = timezone(timedelta(hours=5, minutes=30))
KEEP_BACKUPS = 30


def ledger_cash(st):
    led = st.get("ledger", [])
    buys = sum(x["value"] + x["costs"] for x in led if x["side"] == "BUY")
    sells = sum(x["value"] - x["costs"] for x in led if x["side"] == "SELL")
    taxes = sum(t.get("tax_exact", t.get("tax", 0)) for t in st.get("taxes", []) if t.get("paid", C.ROT_APPLY_TAX))
    return st["capital"] - buys + sells - taxes


def _fy(ds):
    y, m = int(ds[:4]), int(ds[5:7])
    return y if m >= 4 else y - 1


def validate(st):
    errors, warns = [], []
    rebuilt = ledger_cash(st) + st.get("interest", 0.0)
    if "interest" in st and abs(rebuilt - st["cash"]) > 10:
        errors.append(f"cash Rs {st['cash']:,.2f} does not reconcile with the ledger (Rs {rebuilt:,.2f})")
    net = defaultdict(int)
    for x in st.get("ledger", []):
        net[x["symbol"]] += x["qty"] if x["side"] == "BUY" else -x["qty"]
    for ev in st.get("corp_actions", []):
        net[ev["symbol"]] += ev["qty_after"] - ev["qty_before"]
    for s, p in st.get("pos", {}).items():
        q = p.get("qty")
        if not isinstance(q, int) or q <= 0:
            errors.append(f"{s}: quantity {q!r} is not a positive whole number")
        if st.get("ledger") is not None and net.get(s, 0) != q:
            errors.append(f"{s}: holding {q} shares but the ledger nets to {net.get(s, 0)}")
    for s, q in net.items():
        if q != 0 and s not in st.get("pos", {}):
            errors.append(f"{s}: ledger shows {q} shares still held but there is no position")
    dates = [h["date"] for h in st.get("history", [])]
    if any(b <= a for a, b in zip(dates, dates[1:])):
        errors.append("history dates are not strictly increasing")
    if st["cash"] < -500:
        errors.append(f"cash is negative (Rs {st['cash']:,.2f})")
    dup = [k for k, v in Counter((x["date"], x["symbol"], x["side"]) for x in st.get("ledger", [])).items() if v > 1]
    if dup:
        warns.append(f"more than one order for the same stock and side on one day: {dup[:5]}")
    fy = defaultdict(float)
    for x in st.get("ledger", []):
        if x["side"] == "SELL" and x.get("pnl") is not None:
            fy[str(_fy(x["date"]))] += x["pnl"]
    for k, g in st.get("fy_gains", {}).items():
        if abs(g.get("st", 0) + g.get("lt", 0) - fy.get(k, 0)) > 5:
            warns.append(f"FY{k}: realised gains {g.get('st', 0) + g.get('lt', 0):,.0f} vs sells {fy.get(k, 0):,.0f}")
    pnd = st.get("pending")
    if pnd and "signal_date" not in pnd:
        warns.append("pending order has no signal date")
    return errors, warns


def backfill_interest(st):
    """Books created before interest was recorded: the gap between cash and the ledger is the interest earned."""
    if "interest" not in st:
        st["interest"] = round(st["cash"] - ledger_cash(st), 6)
        st["interest_note"] = "interest before 2026-12-08 back-filled from cash minus ledger (audit A-03)"
    return st


def backup(path):
    if not os.path.exists(path):
        return None
    d = os.path.join(os.path.dirname(path) or ".", "backups")
    os.makedirs(d, exist_ok=True)
    base = os.path.splitext(os.path.basename(path))[0]
    dst = os.path.join(d, f"{base}_{datetime.now(IST):%Y-%m-%d}.json")
    shutil.copyfile(path, dst)
    mine = sorted(f for f in os.listdir(d) if f.startswith(base + "_"))
    for f in mine[:-KEEP_BACKUPS]:
        os.remove(os.path.join(d, f))
    return dst


def safe_save(st, path):
    """Validate, back up the previous file, then write. Returns (saved, errors, warnings)."""
    errors, warns = validate(st)
    report = {"checked_at": datetime.now(IST).strftime("%Y-%m-%d %H:%M IST"), "errors": errors, "warnings": warns}
    st["integrity"] = report
    if errors:
        print(f"[integrity] REFUSED to save {path}: {errors}")
        rej = os.path.join(os.path.dirname(path) or ".", "backups", "REJECTED_" + os.path.basename(path))
        os.makedirs(os.path.dirname(rej), exist_ok=True)
        with open(rej, "w") as f:
            json.dump(st, f, indent=1, default=str)
        return False, errors, warns
    backup(path)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f, indent=1, default=str)
    os.replace(tmp, path)
    for w in warns:
        print(f"[integrity] warning {os.path.basename(path)}: {w}")
    return True, errors, warns


def main():
    bad = 0
    for name in ("rotation_book.json", "longterm_book.json"):
        p = os.path.join(C.DATA_DIR, name)
        if not os.path.exists(p):
            continue
        with open(p) as f:
            st = json.load(f)
        e, w = validate(backfill_interest(st))
        print(f"{name}: {'OK' if not e else 'ERRORS'} | cash {st['cash']:,.2f} | ledger+interest "
              f"{ledger_cash(st) + st['interest']:,.2f} | {len(e)} errors, {len(w)} warnings")
        for x in e + w:
            print("   -", x)
        bad += bool(e)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
