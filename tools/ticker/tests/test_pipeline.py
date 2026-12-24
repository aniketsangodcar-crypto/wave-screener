"""End-to-end run of analyse_one with all network calls mocked. Also writes the DEMO page data."""
import json

from src import config, data, nse, run
from tests.test_core import INFO, fake_fin, make_box_series

def test_pipeline(tmp_path, monkeypatch):
    hist = make_box_series()
    hist = __import__("pandas").concat([hist] * 3)  # >250 rows
    hist.index = __import__("pandas").bdate_range("2023-01-02", periods=len(hist))
    hist[["Open", "High", "Low", "Close"]] *= 4.85  # align with INFO price ~750
    fin = fake_fin()
    monkeypatch.setattr(data, "fetch", lambda s: {"info": dict(INFO, name="Demo Cement Ltd" if s == "DEMO" else f"{s} Ltd"),
                                                   "fin": fin, "quarterly": fin, "history": hist, "calendar": {}})
    monkeypatch.setattr(nse, "announcements", lambda s, days=30: [
        {"id": "1", "date": "2026-12-01", "subject": "Resignation of Statutory Auditor", "text": "", "url": "",
         "investor_doc": False, "red_flags": ["Auditor resigned"]}])
    monkeypatch.setattr(nse, "insider_trades", lambda s: {"buy_cr": 0.5, "sell_cr": 4.2, "days": 90})
    monkeypatch.setattr(nse, "pledge", lambda s: 0.0)
    monkeypatch.setattr(nse, "next_results_date", lambda s: {"date": "2027-01-20", "purpose": "Financial Results", "days_away": 39})
    monkeypatch.setattr(nse, "news", lambda n, s: [{"id": "n1", "title": "DEMO headline: capacity expansion approved", "link": "https://example.com", "date": "Fri, 11 Dec 2026", "source": "Demo"}])
    monkeypatch.setattr(nse, "pdf_text", lambda u: "")
    sent = []
    monkeypatch.setattr(run, "send", lambda t: sent.append(t))
    monkeypatch.setattr(config, "STOCK_DIR", tmp_path)

    st = {"sent": {}, "seen_news": [], "seen_docs": [], "status": {}, "tg_offset": 0}
    row = run.analyse_one({"symbol": "TEST", "peers": ["PEER1"]}, st)  # no AI key -> fallback text
    rec = json.loads((tmp_path / "TEST.json").read_text())
    assert rec["answers"]["q4"].startswith("Revenue CAGR")
    types = {f["type"] for f in rec["red_flags"]}
    assert {"Auditor resigned", "Insider selling"} <= types
    assert row["darvas"] and sent and "TEST" in sent[0]

    # index is rebuilt from the watchlist, never from a test
    monkeypatch.setattr(config, "DOCS_DATA", tmp_path)
    monkeypatch.setattr(config, "WATCHLIST", tmp_path / "wl.json")
    (tmp_path / "wl.json").write_text(json.dumps({"tickers": [{"symbol": "TEST"}]}))
    run.write_index()
    idx = json.loads((tmp_path / "watchlist.json").read_text())
    assert [s["symbol"] for s in idx["stocks"]] == ["TEST"]
