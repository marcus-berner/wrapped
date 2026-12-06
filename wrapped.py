"""Wrapped. A month of the Brain as a Spotify Wrapped style page (Dec 5 2026).

    python -I wrapped.py              last full month
    python -I wrapped.py 2026-11      a given month
    python -I wrapped.py 2026-11 --png   also save the last card as a 1080x1350 PNG to post

Reads only, never writes to the Brain. The page lands in out/<month>.html and
shows counts and area names only (no people, no note text), so it is safe to
screenshot and share.

Sources
  01 Brain/Archive/Tasks Archive <month>.md   ticked tasks, by area heading
  01 Brain/Transcripts/Index.md               Claude chats and their message counts
  01 Brain/Daily/<date>.md                    days logged and Log lines
  01 Brain/Meetings/<date> *.md               meeting notes
  05 Personal/Journal/Entries/<date>*         journal days (file names only)
  %LOCALAPPDATA%/notch/tokens.json            tokens per day
  %LOCALAPPDATA%/notch/week/<date>.json       laptop hours per area
"""
from __future__ import annotations

import html
import json
import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path

HOME = Path(os.environ.get("NOTES_DIR", Path.home() / "Notes"))
BRAIN = HOME / "01 Brain"
JOURNAL = HOME / "05 Personal" / "Journal" / "Entries"
NOTCH = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "notch"
OUT = Path(__file__).resolve().parent / "out"

# area, label, words that point at it in a heading or chat title
AREAS = [
    ("pega", "Pega", r"\bpega\b"),
    ("rcig", "RCIG", r"\brcig\b|bootcamp|ctrl build|networking night"),
    ("career", "Career", r"career|\bjobs?\b|interview|resume|offer"),
    ("school", "School and CFA", r"\bcfa\b|course|\beco\b|\brsm\b|exam|midterm|test \d|study"),
    ("events", "Events", r"events"),
    ("ai", "AI builds", r"\bai\b|notch|tv remote|claude|skill|brain"),
    ("life", "Life", r"\blife\b|journal|flight|gmail"),
]
COLORS = {"pega": "#ff6b4a", "rcig": "#7c5cff", "career": "#1ed760", "school": "#ffb020",
          "events": "#ff4fa3", "ai": "#2fb7ff", "life": "#b0e05a", "other": "#8a8f98"}
LABEL = {a: l for a, l, _ in AREAS} | {"other": "Other"}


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
    best = run = 0
    for d in sorted(days):
        run = run + 1 if d - timedelta(days=1) in days else 1
        best = max(best, run)
    return best


def short(n: float) -> str:
    for size, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if n >= size:
            v = n / size
            return (f"{v:.1f}" if v < 100 else f"{v:.0f}").replace(".0", "") + suf
    return f"{n:.0f}"


def collect(y: int, m: int) -> dict:
    key = f"{y}-{m:02d}"
    days = month_days(y, m)
    d: dict = {"key": key, "name": date(y, m, 1).strftime("%B %Y"), "areas": {}}

    def bump(area, n=1):
        d["areas"][area] = d["areas"].get(area, 0) + n

    # tasks done, counted under each area heading of the month's archive
    area, done, by_area = "other", 0, {}
    for line in read(BRAIN / "Archive" / f"Tasks Archive {key}.md").splitlines():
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
        mt = re.match(rf"- ({key}-\d\d) \[\[[^|\]]*\|([^\]]*)\]\], (\d+) messages", line)
        if not mt or "journal session" in mt.group(2):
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
    d["days_logged"], d["log_lines"], d["month_len"] = logged, lines, len(days)

    d["meetings"] = sum(1 for f in (BRAIN / "Meetings").glob(f"{key}-* *.md")
                        if "email history" not in f.name.lower())

    jdays = set()
    if JOURNAL.exists():
        for f in JOURNAL.iterdir():
            mt = re.match(rf"({key}-\d\d)", f.name)
            if mt:
                jdays.add(date.fromisoformat(mt.group(1)))
    d["journal"], d["journal_streak"] = len(jdays), streak(jdays)

    toks = {}
    try:
        all_days = json.loads(read(NOTCH / "tokens.json")).get("days", {})
        toks = {k: v for k, v in all_days.items() if k.startswith(key)}
    except ValueError:
        pass
    d["tokens"] = sum(toks.values())
    d["token_day"] = max(toks.items(), key=lambda kv: kv[1]) if toks else None

    hours = {}
    for day in days:
        try:
            for a, s in json.loads(read(NOTCH / "week" / f"{day.isoformat()}.json"))["areas"].items():
                hours[a] = hours.get(a, 0) + s
        except (ValueError, KeyError):
            pass
    d["laptop_hours"] = sum(hours.values()) / 3600

    ranked = sorted(((a, n) for a, n in d["areas"].items() if a != "other"), key=lambda kv: -kv[1])
    d["ranked"] = ranked
    d["top"] = ranked[0][0] if ranked else "other"
    return d


def n_of(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def nice_day(iso: str) -> str:
    x = date.fromisoformat(iso)
    return f"{x:%A}, {x:%b} {x.day}"


def cards(d: dict) -> list[tuple[str, str, str, str]]:
    """(colour, small line, big text, line under). Cards with no data are skipped."""
    c = []
    c.append(("#7c5cff", "Your", d["name"].split()[0], "Wrapped. Scroll down."))
    if d["tasks"]:
        top = max(d["tasks_by_area"].items(), key=lambda kv: kv[1])
        c.append(("#1ed760", "You finished", n_of(d["tasks"], "task"),
                  f"{top[1]} of them for {LABEL[top[0]]}."))
    if d["chats"]:
        sub = f"{d['messages']:,} messages back and forth."
        if d["chat_day"]:
            sub += f" Busiest was {nice_day(d['chat_day'][0])}, {d['chat_day'][1]} chats."
        c.append(("#2fb7ff", "You ran", n_of(d["chats"], "Claude chat"), sub))
    if d["tokens"]:
        sub = (f"Biggest day {nice_day(d['token_day'][0])}, {short(d['token_day'][1])}."
               if d["token_day"] else "")
        c.append(("#ff6b4a", "Tokens used", short(d["tokens"]), sub))
    if d["meetings"]:
        c.append(("#ffb020", "You sat in", n_of(d["meetings"], "meeting"), "Every one written up in the Brain."))
    if d["days_logged"]:
        c.append(("#ff4fa3", "You logged", f"{d['days_logged']} of {d['month_len']} days",
                  f"{d['log_lines']} Log lines in the daily notes."))
    if d["journal"] >= 3:                                  # one or two entries reads as a low score
        c.append(("#b0e05a", "You journaled", n_of(d["journal"], "day"),
                  f"Longest streak {n_of(d['journal_streak'], 'day')} in a row."))
    if d["laptop_hours"] >= 1:
        c.append(("#2fb7ff", "Tracked at the laptop", f"{d['laptop_hours']:.0f} hours", "By the notch week tracker."))
    if d["ranked"]:
        c.append((COLORS.get(d["top"], "#7c5cff"), "Your top area", LABEL[d["top"]],
                  "Most tasks and chats this month."))
    return c


def bars(d: dict) -> str:
    top = max((n for _, n in d["ranked"]), default=1) or 1   # longest bar is the top area
    rows = []
    for a, n in d["ranked"][:6]:
        rows.append(f'<div class="bar"><span>{html.escape(LABEL[a])}</span>'
                    f'<i style="width:{n / top * 100:.0f}%;background:{COLORS[a]}"></i><b>{n}</b></div>')
    return "".join(rows)


def page(d: dict) -> str:
    sections = []
    for i, (col, small, big, sub) in enumerate(cards(d)):
        sections.append(
            f'<section style="--c:{col}"><div class="in"><p class="s">{html.escape(small)}</p>'
            f'<h1>{html.escape(big)}</h1><p class="u">{html.escape(sub)}</p></div>'
            f'<div class="n">{i + 1:02d}</div></section>')
    stats = [("Tasks", d["tasks"]), ("Chats", d["chats"]), ("Tokens", short(d["tokens"])),
             ("Meetings", d["meetings"]), ("Days logged", d["days_logged"])] + ([("Journal", d["journal"])] if d["journal"] >= 3 else [])
    grid = "".join(f"<div><b>{v}</b><span>{k}</span></div>" for k, v in stats if v not in (0, "0"))
    sections.append(
        f'<section class="end" style="--c:#7c5cff"><div class="in"><p class="s">{html.escape(d["name"])}</p>'
        f'<h2>The month in one card</h2><div class="grid">{grid}</div>'
        f'<div class="bars">{bars(d)}</div><p class="foot">Made from my own notes with a script I built with Claude Code.</p>'
        f'</div></section>')
    return TEMPLATE.replace("{{title}}", html.escape(d["name"] + " Wrapped")).replace("{{body}}", "".join(sections))


TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{title}}</title>
<style>
*{box-sizing:border-box;margin:0}
html,body{height:100%;background:#0b0b0f;color:#fff;font-family:"Segoe UI Variable Display","Segoe UI",system-ui,sans-serif}
body{overflow-y:scroll;scroll-snap-type:y mandatory}
section{height:100vh;scroll-snap-align:start;position:relative;display:flex;align-items:center;
  padding:8vw;overflow:hidden;background:radial-gradient(120% 90% at 85% 10%,var(--c) 0%,#0b0b0f 62%)}
section::after{content:"";position:absolute;width:70vmin;height:70vmin;border-radius:50%;right:-18vmin;bottom:-22vmin;
  background:var(--c);opacity:.22;filter:blur(2px)}
.in{position:relative;z-index:1;max-width:900px}
.s{font-size:clamp(18px,3vw,28px);font-weight:600;opacity:.85;letter-spacing:.02em}
h1{font-size:clamp(56px,12vw,150px);line-height:.95;font-weight:800;letter-spacing:-.04em;margin:.12em 0 .2em}
h2{font-size:clamp(34px,6vw,64px);font-weight:800;letter-spacing:-.03em;margin:.2em 0 .6em}
.u{font-size:clamp(17px,2.4vw,24px);opacity:.8;max-width:34em;line-height:1.35}
.n{position:absolute;left:8vw;bottom:6vh;font-weight:700;opacity:.4;letter-spacing:.2em;font-size:14px}
.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin-bottom:26px}
.grid div{background:#ffffff14;border-radius:16px;padding:16px 18px}
.grid b{display:block;font-size:clamp(28px,4.5vw,44px);font-weight:800;letter-spacing:-.02em}
.grid span{opacity:.7;font-size:14px}
.bar{display:grid;grid-template-columns:130px 1fr 42px;align-items:center;gap:12px;margin:9px 0;font-size:15px}
.bar i{display:block;height:12px;border-radius:6px;min-width:6px}
.bar b{text-align:right;opacity:.85}
.foot{margin-top:26px;opacity:.55;font-size:14px}
body.all{overflow:visible}body.all section{height:640px}body.all .n{bottom:36px}
body.share{overflow:hidden}body.share section{display:none}body.share section.end{display:flex;height:1350px;padding:96px}
body.share .s{font-size:34px}body.share h2{font-size:84px}body.share .grid{gap:22px;margin-bottom:48px}
body.share .grid div{padding:26px 28px;border-radius:24px}body.share .grid b{font-size:68px}body.share .grid span{font-size:22px}
body.share .bar{grid-template-columns:240px 1fr 70px;font-size:26px;margin:16px 0}body.share .bar i{height:18px;border-radius:9px}
body.share .foot{font-size:22px;margin-top:44px}
@media (max-width:640px){.grid{grid-template-columns:repeat(2,1fr)}.bar{grid-template-columns:96px 1fr 34px}}
</style></head><body>{{body}}
<script>var h=location.hash.slice(1);if(h=="all"||h=="share")document.body.classList.add(h)</script></body></html>
"""


def edge() -> str | None:
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if base and (Path(base) / "Microsoft/Edge/Application/msedge.exe").exists():
            return str(Path(base) / "Microsoft/Edge/Application/msedge.exe")
    return None


def share_png(html_file: Path) -> Path | None:
    """The last card as a 1080x1350 PNG (LinkedIn portrait), drawn by headless Edge.
    Nothing opens on screen."""
    import subprocess
    import tempfile
    exe = edge()
    if not exe:
        print("Edge not found, no PNG made")
        return None
    png = html_file.with_suffix(".png")
    with tempfile.TemporaryDirectory() as prof:
        subprocess.run([exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={prof}",
                        "--timeout=4000", "--window-size=1080,1350", f"--screenshot={png}",
                        html_file.resolve().as_uri() + "#share"], timeout=60, capture_output=True)
    return png if png.exists() else None


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if args:
        y, m = map(int, args[0].split("-"))
    else:
        first = date.today().replace(day=1) - timedelta(days=1)
        y, m = first.year, first.month
    d = collect(y, m)
    OUT.mkdir(exist_ok=True)
    out = OUT / f"{d['key']}.html"
    out.write_text(page(d), "utf-8")
    print(f"{d['name']}: {d['tasks']} tasks, {d['chats']} chats, {short(d['tokens'])} tokens, "
          f"{d['meetings']} meetings, {d['days_logged']} days logged, {d['journal']} journal days, "
          f"top area {LABEL[d['top']]}")
    print(out)
    if "--png" in sys.argv:
        png = share_png(out)
        if png:
            print(png)
    return 0


if __name__ == "__main__":
    sys.exit(main())
