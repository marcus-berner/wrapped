"""Wrapped against a made-up Brain in a temp folder."""
import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location("wrapped", Path(__file__).resolve().parents[1] / "wrapped.py")
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)


def fake_brain(tmp, monkeypatch):
    brain, journal, notch = tmp / "01 Brain", tmp / "05 Personal" / "Journal" / "Entries", tmp / "notch"
    for d in (brain / "Archive", brain / "Transcripts", brain / "Daily", brain / "Meetings", journal, notch / "week"):
        d.mkdir(parents=True)
    (brain / "Archive" / "Tasks Archive 2026-11.md").write_text(
        "# Tasks Archive\n\n## Work\n- [x] a\n- [x] b\n- [ ] not done\n## Club\n- [x] c\n"
        "## People\n- [x] people lines do not count\n", "utf-8")
    (brain / "Transcripts" / "Index.md").write_text(
        "- 2026-11-03 [[x|Club deck]], 10 messages. s\n"
        "- 2026-11-03 [[y|Work tools]], 5 messages. s\n"
        "- 2026-11-04 [[z|journal session kept private]], 1 messages. s\n"
        "- 2026-10-31 [[q|Club old]], 9 messages. s\n", "utf-8")
    (brain / "Daily" / "2026-11-03.md").write_text("# d\n\n## Log\nhow to\n- \n- Club, one\n- AI, two\n\n## Done today\n- x\n", "utf-8")
    (brain / "Meetings" / "2026-11-05 Kickoff.md").write_text("m", "utf-8")
    (brain / "Meetings" / "2026-09-21 Client email history.md").write_text("m", "utf-8")
    for n in ("2026-11-01.md", "2026-11-02.md", "2026-11-03 pm.md", "2026-11-09.md"):
        (journal / n).write_text("private, never read", "utf-8")
    (notch / "tokens.json").write_text(json.dumps({"days": {"2026-11-02": 1_500_000, "2026-11-03": 500_000,
                                                             "2026-12-01": 9}}), "utf-8")
    monkeypatch.setattr(w, "BRAIN", brain)
    monkeypatch.setattr(w, "JOURNAL", journal)
    monkeypatch.setattr(w, "NOTCH", notch)
    areas = [("work", "Work", "work"), ("club", "Club", "club"), ("ai", "AI builds", "claude")]
    monkeypatch.setattr(w, "AREAS", areas)                 # fixed areas, whatever config.json says
    monkeypatch.setattr(w, "LABEL", {a: l for a, l, _ in areas} | {"other": "Other"})


def test_load_areas(tmp_path):
    cfg = tmp_path / "config.json"
    cfg.write_text('{"areas": [{"key": "x", "label": "X", "match": "\\\\bx\\\\b"}]}', "utf-8")
    assert w.load_areas(cfg) == [("x", "X", r"\bx\b")]
    cfg.write_text('{"areas": [{"key": "x", "label": "X", "match": "("}]}', "utf-8")
    assert w.load_areas(cfg) == w.DEFAULT_AREAS
    assert w.load_areas(tmp_path / "missing.json") == w.DEFAULT_AREAS


def test_collect(tmp_path, monkeypatch):
    fake_brain(tmp_path, monkeypatch)
    d = w.collect(2026, 11)
    assert d["tasks"] == 3 and d["tasks_by_area"] == {"work": 2, "club": 1}
    assert d["chats"] == 2 and d["messages"] == 15 and d["chat_day"] == ("2026-11-03", 2)
    assert d["days_logged"] == 1 and d["log_lines"] == 2
    assert d["meetings"] == 1
    assert d["journal"] == 4 and d["journal_streak"] == 3
    assert d["tokens"] == 2_000_000 and d["token_day"] == ("2026-11-02", 1_500_000)
    assert d["top"] == "work"                     # 2 tasks + 1 chat beats Club's 1 + 1


def test_page_is_share_safe(tmp_path, monkeypatch):
    fake_brain(tmp_path, monkeypatch)
    out = w.page(w.collect(2026, 11))
    assert "private, never read" not in out          # journal files are counted, never opened
    assert "Kickoff" not in out and "Club deck" not in out
    assert "3 tasks" in out and "2 Claude chats" in out and "1 meeting<" in out
    assert "You journaled" in out and "4 days" in out


def test_empty_month(tmp_path, monkeypatch):
    fake_brain(tmp_path, monkeypatch)
    out = w.page(w.collect(2026, 1))
    assert "You finished" not in out and "The month in one card" in out


def test_short_and_streak():
    from datetime import date
    assert w.short(1_900_000_000) == "1.9B" and w.short(181_000_000) == "181M" and w.short(950) == "950"
    assert w.streak({date(2026, 11, 1), date(2026, 11, 2), date(2026, 11, 4)}) == 2
    assert w.n_of(1, "day") == "1 day" and w.n_of(2, "day") == "2 days"
