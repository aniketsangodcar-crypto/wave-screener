"""The live book's benchmark must come from one source for its whole life."""
import pandas as pd

from screener import config as C
from screener import rotation


def _st(*prices, **kw):
    return {"history": [{"date": f"2026-12-{4 + i:02d}", "mom30": p} for i, p in enumerate(prices)], **kw}


def test_new_book_may_try_every_source():
    st = _st()
    assert rotation.bench_tickers(st, C.MOM30_TICKERS) == C.MOM30_TICKERS and "mom30_source" not in st


def test_existing_book_is_pinned_to_the_source_it_started_with():
    st = _st(31.12, 31.07)
    assert rotation.bench_tickers(st, C.MOM30_TICKERS) == ["MOM30IETF.NS"] == [st["mom30_source"]]


def test_recorded_source_wins():
    assert rotation.bench_tickers(_st(30.0, mom30_source="MOMENTUM.NS"), C.MOM30_TICKERS) == ["MOMENTUM.NS"]


def test_a_different_index_is_never_a_fallback():
    assert "MOMENTUM50.NS" not in C.MOM30_TICKERS


def test_gaps_are_filled_later_and_recorded_prices_are_kept():
    st = _st(31.12, None, 31.0)
    b = pd.DataFrame({"Close": [99.0, 31.456, 99.0]}, index=pd.to_datetime(["2026-12-04", "2026-12-05", "2026-12-06"]))
    rotation.fill_bench(st, "mom30", b)
    assert [x["mom30"] for x in st["history"]] == [31.12, 31.46, 31.0]
    rotation.fill_bench(st, "mom30", None)
