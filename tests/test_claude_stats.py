"""Claude Code stats, the story page and the CLI, against made-up logs in a temp folder."""
import importlib.util
import json
import sys
import zipfile
from datetime import date, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location("wrapped", ROOT / "wrapped.py")
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)
import claude_stats as cs  # noqa: E402

UTC = timezone.utc
SECRET = "rename the quarterly budget file for the acme project"


def line(**kw):
    return json.dumps(kw, separators=(",", ":"))


def user(uid, ts, content, sid="s1", **kw):
    return line(type="user", uuid=uid, timestamp=ts, sessionId=sid, message={"role": "user", "content": content}, **kw)


def asst(uid, ts, mid, blocks, model="claude-opus-5-5", usage=None, sid="s1", **kw):
    msg = {"id": mid, "model": model, "role": "assistant", "content": blocks}
    if usage:
        msg["usage"] = usage
    return line(type="assistant", uuid=uid, timestamp=ts, sessionId=sid, requestId="r" + mid, message=msg, **kw)


U = {"input_tokens": 10, "output_tokens": 100, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": 10_000}


def fake_claude(tmp: Path) -> Path:
    root = tmp / ".claude"
    proj = root / "projects" / "p1"
    proj.mkdir(parents=True)
    rows = [
        user("u1", "2026-11-03T20:00:00Z", SECRET + " please, thanks"),
        asst("a1", "2026-11-03T20:00:30Z", "m1", [{"type": "text", "text": "You're absolutely right."}], usage=U),
        asst("a2", "2026-11-03T20:00:31Z", "m1", [{"type": "tool_use", "id": "t1", "name": "Edit", "input": {}}], usage=U),
        asst("a3", "2026-11-03T20:01:00Z", "m2", [{"type": "tool_use", "id": "t2", "name": "Read", "input": {}},
                                                  ], model="claude-sonnet-5-5", usage=U),
        user("u2", "2026-11-03T20:05:00Z", [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]),
        user("u3", "2026-11-03T20:08:00Z", [{"type": "text", "text": "[Request interrupted by user]"}]),
        user("u4", "2026-11-03T20:09:00Z", "<command-message>wrap</command-message>\n<command-name>/wrap</command-name>\n<command-args>quick one</command-args>"),
        user("u5", "2026-11-03T20:09:01Z", "<command-name>/clear</command-name>"),
        user("u6", "2026-11-03T20:09:02Z", "<task-notification>done</task-notification>"),
        user("u7", "2026-11-03T20:09:03Z", "skill text", isMeta=True),
        asst("a4", "2026-11-03T20:10:00Z", "m3", [{"type": "tool_use", "id": "t3", "name": "Agent", "input": {}},
                                                  {"type": "tool_use", "id": "t4", "name": "Skill", "input": {"skill": "anthropic-skills:docx"}},
                                                  {"type": "tool_use", "id": "t5", "name": "mcp__claude_ai_Gmail__search_threads", "input": {}}]),
        user("u8", "2026-11-03T20:11:00Z", "helper prompt", isSidechain=True),
        user("u1", "2026-11-03T20:00:00Z", "duplicate line from a resumed session"),
        user("u9", "2026-11-04T09:00:00Z", "second day"),
        user("u10", "2026-10-31T09:00:00Z", "outside the month"),
        "not json at all",
    ]
    (proj / "a.jsonl").write_text("\n".join(rows) + "\n", "utf-8")
    # a parallel session, its minutes overlap the first and must count once
    (proj / "b.jsonl").write_text("\n".join([
        user("v1", "2026-11-03T20:02:00Z", "parallel thing", sid="s2"),
        asst("v2", "2026-11-03T20:04:00Z", "m9", [{"type": "text", "text": "ok"}], sid="s2"),
    ]) + "\n", "utf-8")
    (root / "settings.json").write_text(json.dumps({"cleanupPeriodDays": 99}), "utf-8")
    return root


def scan(tmp, notch=None):
    return cs.scan(date(2026, 11, 1), date(2026, 12, 1), dirs=[fake_claude(tmp)], notch=notch or tmp / "none", tz=UTC)


def test_prompts_and_receipts(tmp_path):
    s = scan(tmp_path)
    assert s["prompts"] == 4                       # u1, /wrap, parallel, second day
    assert s["words"] == len((SECRET + " please, thanks").split()) + 2 + 2 + 2
    assert s["receipts"] == {"please": 1, "thanks": 1, "right": 1, "interrupts": 1}
    assert s["skills"] == {"/wrap": 1, "/docx": 1}            # /clear is built in, left out
    assert s["days"] == {"2026-11-03": 3, "2026-11-04": 1}
    assert s["hours"][20] == 3 and s["hours"][9] == 1
    assert s["first_prompt"]["words"] == 11 and s["first_prompt"]["when"].startswith("2026-11-03T20:00")
    assert s["streak"] == 2 and s["sessions"] == 2 and s["cleanup_days"] == 99


def test_tools_models_tokens(tmp_path):
    s = scan(tmp_path)
    assert s["tools"] == {"Edit": 1, "Read": 1, "Agent": 1, "Skill": 1, "Gmail search threads": 1}
    assert s["tool_calls"] == 5 and s["writes"] == 1 and s["reads"] == 1 and s["subagents"] == 1
    assert s["models"] == {"Opus 5.5": 3, "Sonnet 5.5": 1}
    assert s["tokens"]["total"] == 2 * 11_110      # m1 usage counted once, plus m2
    assert s["tokens"]["cache_read"] == 20_000
    assert round(s["cost"], 6) == round(cs.price("opus", U) + cs.price("sonnet", U), 6)


def test_active_minutes_cut_gaps_and_overlap():
    total, _ = cs.active_minutes({0, 2, 4, 30, 31})
    assert total == 4 + 1 + 1 + 1                  # 0..4 runs, a 26 minute pause is cut
    s = cs.empty()
    assert cs.active_minutes(set())[0] == 0 and s["active_minutes"] == 0


def test_active_time_counts_parallel_once(tmp_path):
    s = scan(tmp_path)
    # events on Nov 3 run 20:00 to 20:11 with no gap over 10 minutes, the second session sits inside
    assert s["day_minutes"]["2026-11-03"] == 12
    assert s["active_minutes"] == 13               # plus one minute on Nov 4


def test_ledger_fills_deleted_days(tmp_path):
    notch = tmp_path / "notch"
    notch.mkdir()
    (notch / "tokens2.json").write_text(json.dumps({"days": {
        "2026-11-03": {"t": 5, "c": 0.01, "o": 1},           # smaller than the logs, ignored
        "2026-11-20": {"t": 1_000_000, "c": 2.5, "o": 9},    # logs gone, ledger fills in
        "2026-12-02": {"t": 7, "c": 1.0, "o": 1}}}), "utf-8")
    s = scan(tmp_path, notch)
    assert s["tokens"]["total"] == 2 * 11_110 + 1_000_000
    assert s["token_days"]["2026-11-20"] == 1_000_000 and s["token_source"] == "ledger"
    assert round(s["cost"], 4) == round(cs.price("opus", U) + cs.price("sonnet", U) + 2.5, 4)


def test_history_only_for_days_before_logs(tmp_path):
    root = fake_claude(tmp_path)
    ms = lambda iso: int(__import__("datetime").datetime.fromisoformat(iso).timestamp() * 1000)  # noqa: E731
    (root / "history.jsonl").write_text("\n".join([
        json.dumps({"display": "/start work", "timestamp": ms("2026-10-02T12:00:00+00:00")}),
        json.dumps({"display": "covered by logs", "timestamp": ms("2026-11-03T20:00:00+00:00")}),
    ]), "utf-8")
    s = cs.scan(date(2026, 1, 1), date(2027, 1, 1), dirs=[root], notch=tmp_path / "x", tz=UTC)
    assert s["from_history"] == 1 and s["skills"]["/start"] == 1
    assert "2026-10-02" in s["days"]


def test_chat_export(tmp_path):
    convs = [{"uuid": "1", "name": SECRET, "created_at": "2026-11-02T10:00:00Z", "chat_messages": [
        {"sender": "human", "text": "hello there", "created_at": "2026-11-02T10:00:00Z"},
        {"sender": "assistant", "text": "hi", "created_at": "2026-11-02T10:00:05Z"}]},
        {"uuid": "2", "created_at": "2026-09-02T10:00:00Z", "chat_messages": [
            {"sender": "human", "text": "old", "created_at": "2026-09-02T10:00:00Z"}]},
        "junk"]
    z = tmp_path / "export.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("data/conversations.json", json.dumps(convs))
    c = cs.chat_stats(cs.load_chat_export(z), date(2026, 11, 1), date(2026, 12, 1), tz=UTC)
    assert c == {"chats": 1, "messages": 2, "sent": 1, "days": 1, "words": 2}
    bad = tmp_path / "bad.json"
    bad.write_text("{nope", "utf-8")
    assert cs.load_chat_export(bad) == [] and cs.load_chat_export(tmp_path / "missing.zip") == []


def test_names_and_labels():
    assert cs.model_name("claude-opus-5-5") == "Opus 5.5"
    assert cs.model_name("claude-haiku-4-5-20251001") == "Haiku 4.5"
    assert cs.tool_name("mcp__claude_ai_Gmail__search_threads") == "Gmail search threads"
    assert cs.peak_label(23) == "Night Owl" and cs.peak_label(6) == "Early Bird"
    assert cs.peak_label(10) == "Morning Builder" and cs.peak_label(14) == "Afternoon Grinder"
    assert cs.peak_label(19) == "Evening Shipper" and cs.peak_label(2) == "Night Owl"
    assert w.first_name("marcus-berner") == "Marcus" and w.first_name("") == ""


def test_personality():
    s = cs.empty()
    s.update(prompts=100, writes=50, reads=50, subagents=10, session_minutes=[40, 50, 60])
    s["hours"][22] = 60
    s["hours"][9] = 40
    p = cs.personality(s)
    assert p["code"] == "BDOM" and p["name"] == "The Midnight Architect"
    s.update(writes=1, subagents=0, session_minutes=[3, 5])
    s["hours"][9] = 90
    assert cs.personality(s)["code"] == "RSLQ"


def test_periods():
    today = date(2026, 12, 8)
    assert w.period(None, today)["key"] == "2026-11"
    m = w.period("2026-12")
    assert m["start"] == date(2026, 12, 1) and m["end"] == date(2027, 1, 1) and m["span"] == 31
    y = w.period("2026", today)
    assert y["kind"] == "year" and y["end"] == date(2027, 1, 1) and y["span"] == 342
    assert w.period("2025", today)["span"] == 365


def test_page_is_share_safe(tmp_path):
    s = scan(tmp_path)
    p = w.period("2026-11")
    out = w.page(None, claude=s, p=p, name="Alex")
    assert SECRET not in out and "parallel thing" not in out and "second day" not in out
    assert "acme" not in out and "p1" not in out and "a.jsonl" not in out
    assert "Alex, this is your" in out and "The receipts" in out and "Claude's toolbox" in out
    assert 'class="card share"' in out and 'class="card story"' in out
    assert chr(0x2014) not in out                     # no em dashes
    cards = out.split('<div id="cards">', 1)[1]
    assert "/wrap" not in cards and "Opus" not in cards and "Gmail" not in cards   # counts only on the card


def test_year_notes_and_demo(tmp_path, monkeypatch):
    import test_wrapped as tw
    tw.fake_brain(tmp_path, monkeypatch)
    for k in ("BRAIN", "JOURNAL", "NOTCH"):
        monkeypatch.setattr(w, k, getattr(tw.w, k))
    d = w.collect_notes(w.period("2026"))
    assert d["tasks"] == 3 and d["chats"] == 3 and d["journal"] == 4 and d["meetings"] == 1
    import demo
    W = demo.build(w.period("2026"))
    html = w.story.render(W)
    assert "Alex" in html and "The year in one card" in html and html.count('class="slide') >= 18


def test_cli_end_to_end(tmp_path, monkeypatch, capsys):
    root = fake_claude(tmp_path)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(root))
    monkeypatch.setattr(w, "BRAIN", tmp_path / "no notes")
    assert w.main(["2026-11", "--out", str(tmp_path / "o"), "--name", "Sam Lee", "--theme", "green"]) == 0
    out = (tmp_path / "o" / "2026-11.html").read_text("utf-8")
    assert "Sam, this is your" in out and "From your notes" not in out and 'data-theme="green"' in out
    assert w.main(["2026", "--demo", "--out", str(tmp_path / "o")]) == 0
    assert (tmp_path / "o" / "demo-2026.html").exists()
