import json
from datetime import datetime

from hub import desk, digest


def at(s):
    return datetime.fromisoformat(s).replace(tzinfo=desk.IST)


def names(when, ran=None):
    st = {"tools": {k: {"tried": v, "ok": True} for k, v in (ran or {}).items()}}
    return [t["name"] for t in desk.due(at(when), st)]


DAILY = {"wave", "daily", "darvas", "radar_paper", "radar_v2_paper", "history", "brokers"}


def test_once_a_day_after_the_close():
    ran = {t["name"]: "2026-12-29T19:10+05:30" for t in desk.TOOLS}
    assert names("2026-12-30 14:00", ran) == []                                  # nothing during market hours
    assert set(names("2026-12-30 19:08", ran)) == DAILY | {"value"}              # Wednesday
    ran.update({k: "2026-12-30T19:10+05:30" for k in DAILY | {"value"}})
    assert names("2026-12-30 21:11", ran) == []                                  # second wake-up finds nothing to do


def test_missed_or_failed_evening_is_caught_up_next_morning():
    ran = {t["name"]: "2026-12-30T19:10+05:30" for t in desk.TOOLS}              # Thursday evening never ran
    assert DAILY <= set(names("2027-01-01 07:53", ran))
    st = {"tools": {"wave": {"tried": "2026-12-31T19:10+05:30", "ok": False}}}
    assert "wave" in [t["name"] for t in desk.due(at("2026-12-31 21:11"), st)]


def test_accounts_at_the_weekend_and_radar_twice_a_month():
    ran = {k: "2026-12-25T19:10+05:30" for k in DAILY}
    ran.update(value="2026-12-23T19:30+05:30")
    assert names("2026-12-26 19:09", ran) == ["value"]
    assert {"radar", "radar_v2"} <= set(names("2027-01-04 07:53")) and "radar" not in names("2026-12-28 19:30")


def test_tools_cannot_message_on_their_own():
    for t in desk.TOOLS:
        env = desk.environment(t, at("2026-12-28 19:10"))
        assert env["TELEGRAM_CHAT_ID"] == env["TELEGRAM_BOT_TOKEN"] == env["TELEGRAM_TOKEN"] == ""


def test_digest_reports_changes_only():
    rows = {s: {"n": s.title(), "v": v} for s, v in (("AAA", "Buy"), ("BBB", "Avoid"), ("CCC", "Hold"))}
    old = {"session": "2026-12-28", "best": ["BBB"], "watch": {"BBB": ["Buy", 0], "CCC": ["Hold", 0]}, "held": {"M": {"BBB": "Bbb"}}}
    new = {"session": "2026-12-29", "best": ["AAA"], "watch": {"BBB": ["Avoid", 0], "CCC": ["Hold", 1]}, "held": {"M": {"AAA": "A<b"}}}
    ch = digest.compare(old, new, rows)
    assert [x[0] for x in ch["added"]] == ["AAA"] and [x[0] for x in ch["dropped"]] == ["BBB"]
    assert ch["watch"] == [["BBB", "Bbb", "Buy to Avoid"], ["CCC", "Ccc", "new warning"]] and len(ch["trades"]) == 2
    text = digest.message(ch, new, [], {"nifty": 25000, "chg": 1}, [])
    assert "A&lt;b" in text and "New on the shortlist" in text
    assert digest.message(digest.compare(new, new, rows), new, [], {"nifty": 25000, "chg": 1}, []) == ""      # quiet day


def test_no_alert_claim_without_telegram(monkeypatch):
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    assert desk.can_alert() is False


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
    assert len(json.loads((db / "books.json").read_text())) == 4
    assert 5 < sum(dict(zip(d["cols"], r))["best"] for r in d["rows"]) < 150


def test_page_never_shrinks_because_a_source_broke(monkeypatch):
    import pytest
    from hub import build
    real, wrote = build.load, []

    def broken(path, default=None):
        d = real(path, default)
        return {**d, "rows": [r for r in d["rows"] if str(r[1]).isdigit()]} if path == "value/data/latest.json" else d
    monkeypatch.setattr(build, "load", broken)
    monkeypatch.setattr(build, "write", lambda p, d: wrote.append(p))
    with pytest.raises(SystemExit, match="source is broken"):
        build.main()
    assert not wrote


def test_reason_in_plain_words():
    from hub import build
    assert build.why({"caps": ["quality veto: fails gate: ROE 11% < 15%"]}, {}) == "Fails the basic quality check: ROE 11% < 15%."
    assert build.quality({"fundamentals_approved": "YES"}, {"gate_fails": ["ROE 11% < 15%"]})[0] == 0
    assert build.levels({}, {"plan": {"entry": 5}}, None, {}, "Avoid") == {}
