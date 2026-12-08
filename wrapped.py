"""Wrapped. Your Claude Code month or year as a Spotify Wrapped style story.

    python -I wrapped.py                 last full month
    python -I wrapped.py 2026-11         a given month
    python -I wrapped.py 2026            a whole year
    python -I wrapped.py 2026-11 --png   also save two share cards as PNG
                                         out/<period>.png        1080x1350, LinkedIn
                                         out/<period>-story.png  1080x1920, phone stories

Options
    --notes PATH     notes folder for the notes slides (else WRAPPED_NOTES or NOTES_DIR,
                     else ~/Notes when it exists). No folder, no notes slides.
    --name NAME      name on the cover and card (else WRAPPED_NAME, else git user.name)
    --chat PATH      claude.ai export, the zip or its conversations.json, for app chat counts
    --theme NAME     card color for the PNGs, violet, green, sunset or ocean
    --demo           made-up numbers, for screenshots
    --no-claude      leave out the Claude Code slides
    --out DIR        where the files go (default out next to this script)

Reads only, never writes to the notes or to Claude's folders. The page shows counts
only (no prompt text, no titles, no people), so it is safe to share.

Notes folder sources (the first Wrapped, Dec 5 2026)
  01 Brain/Archive/Tasks Archive <month>.md   ticked tasks, by area heading
  01 Brain/Transcripts/Index.md               Claude chats and their message counts
  01 Brain/Daily/<date>.md                    days logged and Log lines
  01 Brain/Meetings/<date> *.md               meeting notes
  05 Personal/Journal/Entries/<date>*         journal days (file names only)
  %LOCALAPPDATA%/notch/tokens.json            tokens per day
  %LOCALAPPDATA%/notch/week/<date>.json       laptop hours per area
Claude Code sources are listed in claude_stats.py.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # python -I leaves the script folder off the path

import claude_stats  # noqa: E402
import story  # noqa: E402
from story import short  # noqa: E402,F401

HOME = Path(os.environ.get("WRAPPED_NOTES") or os.environ.get("NOTES_DIR") or Path.home() / "Notes")
BRAIN = HOME / "01 Brain"
JOURNAL = HOME / "05 Personal" / "Journal" / "Entries"
NOTCH = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "notch"
OUT = Path(__file__).resolve().parent / "out"

# area, label, words that point at it in a heading or chat title. Your own areas go in
# config.json next to this file, {"areas": [{"key": "work", "label": "Work", "match": "regex"}]}
DEFAULT_AREAS = [
    ("work", "Work", r"\bwork\b|client|project|office"),
    ("school", "School", r"school|course|class|exam|midterm|study|homework|\bcfa\b"),
    ("career", "Career", r"career|\bjobs?\b|interview|resume|offer"),
    ("club", "Club", r"\bclub\b|events?\b|meetup|networking"),
    ("ai", "AI builds", r"\bai\b|claude|skill|notch|brain|\bbuild"),
    ("life", "Life", r"\blife\b|journal|flight|travel|health|gmail"),
]
CONFIG = Path(__file__).resolve().parent / "config.json"


def load_areas(path: Path = CONFIG) -> list[tuple[str, str, str]]:
    try:
        rows = json.loads(path.read_text("utf-8")).get("areas") or []
        areas = [(str(r["key"]), str(r["label"]), str(r["match"])) for r in rows]
        for _, _, pat in areas:
            re.compile(pat)
        return areas or DEFAULT_AREAS
    except (OSError, ValueError, KeyError, TypeError, AttributeError, re.error):
        return DEFAULT_AREAS


AREAS = load_areas()
LABEL = {a: l for a, l, _ in AREAS} | {"other": "Other"}
COLORS = {a: story.PALETTE[i % len(story.PALETTE)] for i, (a, _, _) in enumerate(AREAS)} | {"other": "#8a8f98"}


def set_notes(path: Path):
    """Point the notes slides at a folder. Takes the full layout (01 Brain inside)
    or a bare Brain folder."""
    global HOME, BRAIN, JOURNAL
    HOME = Path(path).expanduser()
    if (HOME / "01 Brain").is_dir():
        BRAIN, JOURNAL = HOME / "01 Brain", HOME / "05 Personal" / "Journal" / "Entries"
    else:
        BRAIN, JOURNAL = HOME, HOME / "Journal"


def area_of(text: str) -> str:
    low = text.lower()
    for a, _, pat in AREAS:
        if re.search(pat, low):
            return a
    return "other"


def read(p: Path) -> str:
    try:
        return p.read_text("utf-8", errors="replace")
    except OSError:
        return ""


def month_days(y: int, m: int) -> list[date]:
    d, out = date(y, m, 1), []
    while d.month == m:
        out.append(d)
        d += timedelta(days=1)
    return out


def streak(days: set[date]) -> int:
    return claude_stats.streak(days)


# ---------- periods ----------

def period(arg: str | None, today: date | None = None) -> dict:
    """'2026-11' a month, '2026' a year, None the last full month."""
    today = today or date.today()
    if not arg:
        last = today.replace(day=1) - timedelta(days=1)
        arg = f"{last.year}-{last.month:02d}"
    if re.fullmatch(r"\d{4}", arg):
        y = int(arg)
        start, end = date(y, 1, 1), date(y + 1, 1, 1)
        return {"kind": "year", "key": arg, "start": start, "end": end, "label": arg,
                "span": (min(end, today + timedelta(days=1)) - start).days if start <= today else 365}
    mt = re.fullmatch(r"(\d{4})-(\d{1,2})", arg)
    if not mt or not 1 <= int(mt.group(2)) <= 12:
        raise SystemExit(f"Period must look like 2026-11 or 2026, got {arg!r}")
    y, m = int(mt.group(1)), int(mt.group(2))
    start = date(y, m, 1)
    end = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
    return {"kind": "month", "key": f"{y}-{m:02d}", "start": start, "end": end,
            "label": start.strftime("%B %Y"), "span": (end - start).days}


# ---------- notes folder ----------

def collect(y: int, m: int) -> dict:
    """One month of the notes folder (kept for the weekly run and the tests)."""
    return collect_notes(period(f"{y}-{m:02d}"))


def collect_notes(p: dict) -> dict:
    start, end, key = p["start"], p["end"], p["key"]
    days = [start + timedelta(days=i) for i in range((end - start).days)]
    inside = lambda iso: start.isoformat() <= iso < end.isoformat()   # noqa: E731
    d: dict = {"key": key, "name": p["label"], "areas": {}}

    def bump(area, n=1):
        d["areas"][area] = d["areas"].get(area, 0) + n

    # tasks done, counted under each area heading of each month's archive
    done, by_area = 0, {}
    months = sorted({x.strftime("%Y-%m") for x in days})
    for mk in months:
        area = "other"
        for line in read(BRAIN / "Archive" / f"Tasks Archive {mk}.md").splitlines():
            if line.startswith("## "):
                area = "people" if "people" in line.lower() else area_of(line[3:])
            elif line.startswith("- [x]") and area != "people":
                done += 1
                by_area[area] = by_area.get(area, 0) + 1
                bump(area)
    d["tasks"], d["tasks_by_area"] = done, by_area

    # Claude chats from the transcript index
    chats, msgs, per_day = 0, 0, {}
    for line in read(BRAIN / "Transcripts" / "Index.md").splitlines():
        mt = re.match(r"- (\d{4}-\d\d-\d\d) \[\[[^|\]]*\|([^\]]*)\]\], (\d+) messages", line)
        if not mt or not inside(mt.group(1)) or "journal session" in mt.group(2):
            continue
        chats += 1
        msgs += int(mt.group(3))
        per_day[mt.group(1)] = per_day.get(mt.group(1), 0) + 1
        bump(area_of(mt.group(2)))
    d["chats"], d["messages"] = chats, msgs
    d["chat_day"] = max(per_day.items(), key=lambda kv: kv[1]) if per_day else None

    # daily notes and Log lines
    logged, lines = 0, 0
    for day in days:
        text = read(BRAIN / "Daily" / f"{day.isoformat()}.md")
        if not text:
            continue
        logged += 1
        log = text.split("## Log", 1)[-1].split("\n## ", 1)[0] if "## Log" in text else ""
        lines += sum(1 for l in log.splitlines() if l.startswith("- ") and len(l) > 3)
    d["days_logged"], d["log_lines"], d["month_len"] = logged, lines, p["span"]

    d["meetings"] = sum(1 for f in (BRAIN / "Meetings").glob(f"{key}-* *.md")
                        if "email history" not in f.name.lower())

    jdays = set()
    if JOURNAL.exists():
        for f in JOURNAL.iterdir():
            mt = re.match(r"(\d{4}-\d\d-\d\d)", f.name)
            if mt and inside(mt.group(1)):
                jdays.add(date.fromisoformat(mt.group(1)))
    d["journal"], d["journal_streak"] = len(jdays), streak(jdays)

    toks = {}
    try:
        all_days = json.loads(read(NOTCH / "tokens.json")).get("days", {})
        toks = {k: v for k, v in all_days.items() if k.startswith(key) and isinstance(v, (int, float))}
    except (ValueError, AttributeError):
        pass
    d["tokens"] = sum(toks.values())
    d["token_day"] = max(toks.items(), key=lambda kv: kv[1]) if toks else None

    hours = {}
    for day in days:
        try:
            for a, s in json.loads(read(NOTCH / "week" / f"{day.isoformat()}.json"))["areas"].items():
                hours[a] = hours.get(a, 0) + s
        except (ValueError, KeyError, TypeError):
            pass
    d["laptop_hours"] = sum(hours.values()) / 3600

    ranked = sorted(((a, n) for a, n in d["areas"].items() if a != "other"), key=lambda kv: -kv[1])
    d["ranked"] = ranked
    d["top"] = ranked[0][0] if ranked else "other"
    return d


def notes_empty(d: dict) -> bool:
    return not any(d[k] for k in ("tasks", "chats", "days_logged", "meetings", "journal")) and d["laptop_hours"] < 1


# ---------- the page ----------

def n_of(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def nice_day(iso: str) -> str:
    x = date.fromisoformat(iso)
    return f"{x:%A}, {x:%b} {x.day}"


def git_name() -> str:
    try:
        out = subprocess.run(["git", "config", "--global", "user.name"], capture_output=True, text=True, timeout=5)
        return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def first_name(full: str) -> str:
    """'marcus-berner' -> 'Marcus'. Only the first name goes on the card."""
    bits = re.split(r"[\s._-]+", full.strip())
    return bits[0][:1].upper() + bits[0][1:] if bits and bits[0] else ""


def retention_warning(c: dict | None, p: dict, today: date | None = None) -> str:
    if not c:
        return ""
    today = today or date.today()
    keep = c.get("cleanup_days")
    if keep and keep >= 365:
        return ""
    oldest = date.fromisoformat(c["oldest_log"]) if c.get("oldest_log") else None
    gone = oldest and oldest > p["start"]
    if not gone and p["start"] >= today - timedelta(days=keep or 30):
        return ""
    lead = (f"Your Claude Code logs start on {oldest:%b} {oldest.day}, so earlier days are missing. " if gone
            else "Claude Code clears chat logs after 30 days by default. ")
    return lead + 'Set "cleanupPeriodDays" to 365 in ~/.claude/settings.json to keep a full year.'


def build(p: dict, notes: dict | None = None, claude: dict | None = None, chat: dict | None = None,
          name: str = "", theme: str = "violet", warn: str = "") -> dict:
    has_claude = bool(claude and claude.get("prompts"))
    lead = ("Your Claude Code story" + (" and your notes" if notes else "")) if has_claude else \
        ("A look back at your notes" if notes else "A look back")
    return {"name": name, "label": p["label"], "kind": p["kind"], "key": p["key"], "start": p["start"],
            "end": p["end"], "span": p["span"], "lead": lead + ". Tap through.",
            "claude": claude if has_claude else None, "persona": claude_stats.personality(claude) if has_claude else None,
            "notes": notes, "chat": chat, "theme": theme if theme in story.THEMES else "violet",
            "warn": warn, "labels": LABEL, "colors": COLORS}


def page(d: dict | None, claude: dict | None = None, p: dict | None = None, **kw) -> str:
    """The story page. d is the notes dict from collect(), or None."""
    if p is None:
        p = period(d["key"]) if d else period(None)
    return story.render(build(p, notes=d, claude=claude, **kw))


def chrome() -> str | None:
    """Edge or Chrome, for drawing the PNGs headless. Nothing opens on screen."""
    import shutil
    cands = []
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        if base:
            cands += [Path(base) / "Microsoft/Edge/Application/msedge.exe", Path(base) / "Google/Chrome/Application/chrome.exe"]
    cands += [Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
              Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
              Path("/Applications/Chromium.app/Contents/MacOS/Chromium")]
    for c in cands:
        if c.exists():
            return str(c)
    for n in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge", "msedge"):
        if shutil.which(n):
            return shutil.which(n)
    return None


edge = chrome


def shot(html_file: Path, png: Path, w: int, h: int, hash_: str) -> Path | None:
    import tempfile
    exe = chrome()
    if not exe:
        print("No Edge or Chrome found, no PNG made")
        return None
    with tempfile.TemporaryDirectory() as prof:
        subprocess.run([exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={prof}",
                        "--timeout=4000", f"--window-size={w},{h}", f"--screenshot={png}",
                        html_file.resolve().as_uri() + "#" + hash_], timeout=90, capture_output=True)
    return png if png.exists() else None


def share_png(html_file: Path, theme: str = "violet") -> list[Path]:
    """The share cards, 1080x1350 (LinkedIn) and 1080x1920 (stories)."""
    out = []
    for w, h, mode, suffix in ((1080, 1350, "share", ""), (1080, 1920, "story", "-story")):
        png = shot(html_file, html_file.with_name(html_file.stem + suffix + ".png"), w, h, f"{mode}&theme={theme}")
        if png:
            out.append(png)
    return out


def arg_value(argv: list[str], flag: str) -> str | None:
    for i, a in enumerate(argv):
        if a == flag and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith(flag + "="):
            return a.split("=", 1)[1]
    return None


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    takes = {"--notes", "--name", "--chat", "--theme", "--out"}
    pos, skip = [], False
    for a in argv:
        if skip:
            skip = False
            continue
        if a in takes:
            skip = True
        elif not a.startswith("--"):
            pos.append(a)
    p = period(pos[0] if pos else None)
    theme = arg_value(argv, "--theme") or "violet"
    out_dir = Path(arg_value(argv, "--out") or OUT)
    out_dir.mkdir(parents=True, exist_ok=True)

    if "--demo" in argv:
        import demo
        W = demo.build(p, theme)
        out = out_dir / f"demo-{p['key']}.html"
        out.write_text(story.render(W), "utf-8")
        print(f"Demo {p['label']}, made-up numbers")
    else:
        notes_path = arg_value(argv, "--notes")
        if notes_path:
            set_notes(Path(notes_path))
        notes = collect_notes(p) if BRAIN.is_dir() else None
        if notes and notes_empty(notes):
            notes = None
        claude = None if "--no-claude" in argv else claude_stats.scan(p["start"], p["end"])
        chat = None
        if arg_value(argv, "--chat"):
            chat = claude_stats.chat_stats(claude_stats.load_chat_export(Path(arg_value(argv, "--chat"))), p["start"], p["end"])
        name = first_name(arg_value(argv, "--name") or os.environ.get("WRAPPED_NAME") or git_name())
        warn = retention_warning(claude, p)
        W = build(p, notes, claude, chat, name, theme, warn)
        out = out_dir / f"{p['key']}.html"
        out.write_text(story.render(W), "utf-8")
        c = W["claude"]
        bits = []
        if c:
            bits += [f"{c['prompts']:,} prompts", f"{c['active_minutes'] / 60:.0f} hours", f"{len(c['days'])} days active",
                     f"{short(c['tokens']['total'])} tokens", f"type {W['persona']['code']}"]
        if notes:
            bits += [f"{notes['tasks']} tasks", f"{notes['chats']} chats", f"{notes['meetings']} meetings",
                     f"{notes['days_logged']} days logged", f"{notes['journal']} journal days", f"top area {LABEL[notes['top']]}"]
        if chat:
            bits.append(f"{chat['chats']} app chats")
        print(f"{p['label']}: " + (", ".join(bits) or "no data found"))
        if warn:
            print("Note:", warn)
    print(out)
    if "--png" in argv:
        for png in share_png(out, W["theme"]):
            print(png)
    return 0


if __name__ == "__main__":
    sys.exit(main())
