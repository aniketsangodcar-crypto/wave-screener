"""Paper-book valuation must add up: sum(qty x mark) + cash = stated equity (defect 1, 19 Dec 2026).
Marks come from the same carried-forward close everywhere, so the holdings table and the chart agree."""
import pandas as pd

TOL_RS = 1.0


class BookMismatch(AssertionError):
    pass


def marks(close_panel, ffill_days):
    """Latest close per symbol, carrying a missing day forward for up to ffill_days sessions.
    The raw last row is wrong when only some stocks have today's candle (it is mostly NaN)."""
    if close_panel is None or not len(close_panel):
        return pd.Series(dtype=float)
    return close_panel.ffill(limit=ffill_days).iloc[-1]


def value(holdings, mark_row, cash):
    """holdings: {symbol: qty}. Returns (equity, per-symbol rows, symbols with no mark)."""
    rows, unmarked, total = [], [], float(cash)
    for s, q in holdings.items():
        px = mark_row.get(s) if hasattr(mark_row, "get") else None
        if px is None or pd.isna(px):
            unmarked.append(s)
            continue
        total += q * float(px)
        rows.append({"symbol": s, "qty": q, "mark": float(px), "value": q * float(px)})
    return total, rows, unmarked


def assert_balanced(stated_equity, holdings, mark_row, cash, book="book"):
    eq, _, unmarked = value(holdings, mark_row, cash)
    if unmarked:
        raise BookMismatch(f"{book}: no price to mark {', '.join(unmarked)}")
    if abs(eq - stated_equity) > TOL_RS:
        raise BookMismatch(f"{book}: holdings x price + cash = Rs {eq:,.2f} but stated equity is Rs {stated_equity:,.2f}")
    return eq
