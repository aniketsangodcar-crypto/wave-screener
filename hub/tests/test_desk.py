import json
from datetime import datetime

from hub import bot, desk


def at(s):
    return datetime.fromisoformat(s).replace(tzinfo=desk.IST)


def names(when, ran=None):
    st = {"tools": {k: {"tried": v} for k, v in (ran or {}).items()}}
    return [t["name"] for t in desk.due(at(when), st)]


def test_late_run_catches_up_once():
    ran = {t["name"]: "2026-12-28T14:20+05:30" for t in desk.TOOLS}
    assert "darvas" in names("2026-12-28 18:40", ran)            # the 16:00 run arrived late
    ran["darvas"] = "2026-12-28T18:41+05:30"
    assert "darvas" not in names("2026-12-28 19:10", ran)


def test_full_wave_run_replaces_the_plain_one():
    got = names("2026-12-28 21:00")
    assert "wave_full" in got and "wave" not in got


def test_weekend_and_month_dates():
    assert set(names("2026-12-27 09:00")) == {"value", "wave_backtest", "darvas_backtest"}
    assert {"radar", "radar_v2"} <= set(names("2027-01-04 08:30"))
    assert not {"radar", "radar_v2"} & set(names("2026-12-28 08:30"))


def test_no_alert_claim_without_telegram(monkeypatch):
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    assert desk.can_alert() is False


def test_bot_parses_commands():
    assert bot.parse("/add@MyBot tcs.ns infy") == ("/add", ["TCS", "INFY"])
    assert bot.parse("") == ("", [])


def test_old_pages_forward_and_the_main_page_does_not():
    docs = desk.ROOT / "docs"
    assert all("desk-nav.js" in p.read_text(encoding="utf-8") for p in docs.glob("*/*.html"))
    assert "desk-nav.js" not in (docs / "index.html").read_text()


def test_database_is_complete():
    db = desk.ROOT / "docs/db"
    d = json.loads((db / "list.json").read_text())
    assert len(d["rows"]) > 2000
    for r in d["rows"]:
        row = dict(zip(d["cols"], r))
        assert row["px"] > 0 and len(row["c"]) == 5 and (db / "s" / f"{row['s']}.json").exists()
        assert row["good"] == row["c"].count("+")
    one = json.loads((db / "s/MARICO.json").read_text())
    assert [c[0] for c in one["checks"]] == ["Trend", "Breakout", "Quality", "Value", "Early growth"] and one["num"]["mcap"]
    assert len(json.loads((db / "books.json").read_text())) >= 5


def test_reason_in_plain_words():
    from hub import build
    assert build.why({"caps": ["quality veto: fails gate: ROE 11% < 15%"]}, {}) == "Fails the basic quality check: ROE 11% < 15%."
    assert build.quality({"fundamentals_approved": "YES"}, {"gate_fails": ["ROE 11% < 15%"]})[0] == 0
    assert build.levels({}, {"plan": {"entry": 5}}, None, {}, "Avoid") == {}
