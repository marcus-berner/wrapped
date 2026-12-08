"""The Wrapped story page. One self-contained HTML file, data inlined, works offline.

Tap right or press the right arrow to go on, tap left or the left arrow to go back,
hold to pause. Slides with no data are left out.

Hash modes (used for the PNGs and for screenshots)
  #all            every slide stacked, no animation
  #s=5            open at slide 5
  #still          no animation, no autoplay
  #share          the 1080x1350 card alone
  #story          the 1080x1920 card alone
  #theme=green    card theme (violet, green, sunset, ocean)
"""
from __future__ import annotations

import html
import json
import math
from datetime import date, datetime

from claude_stats import WORDS_PER_NOVEL, WORDS_PER_PAGE, peak_label

THEMES = {"violet": ("#7c5cff", "#ff4fa3"), "green": ("#1ed760", "#2fb7ff"),
          "sunset": ("#ff6b4a", "#ffb020"), "ocean": ("#2fb7ff", "#7c5cff")}
PALETTE = ["#ff6b4a", "#7c5cff", "#1ed760", "#ffb020", "#ff4fa3", "#2fb7ff", "#b0e05a", "#f5c542"]


def esc(s) -> str:
    return html.escape(str(s))


def short(n: float) -> str:
    for size, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if n >= size:
            v = n / size
            return (f"{v:.1f}" if v < 100 else f"{v:.0f}").replace(".0", "") + suf
    return f"{n:.0f}"


def money(x: float) -> str:
    return f"${x:,.0f}" if x >= 10 else f"${x:,.2f}"


def hours_text(minutes: int) -> str:
    h = minutes / 60
    return f"{h:.1f}" if h < 10 else f"{h:,.0f}"


def num(value, fmt="int", text=None) -> str:
    """A number that counts up when its slide opens. The final value is in the HTML."""
    if text is None:
        text = {"int": f"{value:,.0f}", "short": short(value), "money": money(value),
                "dec": hours_text(value * 60)}[fmt]
    return f'<span class="num" data-to="{value}" data-f="{fmt}">{esc(text)}</span>'


def n_of(n: int, word: str) -> str:
    return f"{n:,} {word}" if n == 1 else f"{n:,} {word}s"


def clock(h: int) -> str:
    return f"{(h % 12) or 12} {'am' if h < 12 else 'pm'}"


def nice_day(d: date) -> str:
    return f"{d:%A}, {d:%b} {d.day}"


def r(i: int) -> str:
    """Reveal order, as a style attribute."""
    return f' style="--d:{i * 140}"'


# ---------- slides ----------

def slide(color: str, body: str, cls: str = "") -> str:
    return f'<section class="slide {cls}" style="--c:{color}"><div class="in">{body}</div></section>'


def s_cover(W):
    who = f"{esc(W['name'])}, this is your" if W["name"] else "This is your"
    return slide("#7c5cff",
                 f'<p class="k r"{r(0)}>{who}</p><h1 class="mega r"{r(1)}>{esc(W["label"])}</h1>'
                 f'<h1 class="mega grad r"{r(2)}>Wrapped</h1>'
                 f'<p class="u r"{r(4)}>{esc(W["lead"])}</p>'
                 f'<p class="hint r"{r(6)}>Tap the right side or press the right arrow to start. Hold to pause.</p>',
                 "cover")


def s_first(W, c):
    fp = c.get("first_prompt")
    if not fp:
        return None
    dt = datetime.fromisoformat(fp["when"])
    when = "of the year" if W["kind"] == "year" else f"of {W['label'].split()[0]}"
    words = "a single word" if fp["words"] == 1 else ("just a slash command" if fp["words"] == 0 else f"{fp['words']} words long")
    return slide("#2fb7ff",
                 f'<p class="k r"{r(0)}>Your first prompt {esc(when)}</p>'
                 f'<h1 class="r"{r(1)}>{esc(nice_day(dt.date()))}</h1>'
                 f'<p class="big r"{r(2)}>at {esc(clock(dt.hour))}</p>'
                 f'<p class="u r"{r(4)}>It was {esc(words)}. We keep the words to ourselves.</p>')


def calendar(start: date, end: date, days: dict, mini=False) -> str:
    top = max(days.values(), default=1) or 1
    out = []
    y, m = start.year, start.month
    while date(y, m, 1) < end:
        first = date(y, m, 1)
        cells = ['<i class="e"></i>'] * first.weekday()
        d = first
        while d.month == m:
            n = days.get(d.isoformat(), 0)
            lvl = 0 if not n else 1 + min(3, int(n / top * 4))
            cells.append(f'<i class="l{lvl}" style="--j:{d.day}">{"" if mini else d.day}</i>')
            d = date.fromordinal(d.toordinal() + 1)
        head = "" if mini else "".join(f"<b>{x}</b>" for x in "MTWTFSS")
        out.append(f'<div class="cal{" mini" if mini else ""}"><p>{first:%b}</p><div class="g">{head}{"".join(cells)}</div></div>')
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return f'<div class="cals{" year" if mini else ""}">{"".join(out)}</div>'


def s_days(W, c):
    n = len(c["days"])
    if not n:
        return None
    cal = calendar(W["start"], W["end"], c["days"], mini=W["kind"] == "year")
    return slide("#1ed760",
                 f'<p class="k r"{r(0)}>You showed up</p>'
                 f'<h1 class="r"{r(1)}>{num(n)} <small>of {W["span"]} days</small></h1>'
                 f'<p class="u r"{r(2)}>Longest streak {n_of(c["streak"], "day")} in a row.</p>'
                 f'<div class="r"{r(3)}>{cal}</div>', "wide")


def s_quiz(W, c):
    h = round(c["active_minutes"] / 60)
    if h < 3:
        return None
    opts = sorted({max(1, round(h * 0.45)), h, round(h * 1.9)})
    if len(opts) < 3:
        return None
    rot = h % 3
    opts = opts[rot:] + opts[:rot]
    btn = "".join(f'<button class="opt" data-ok="{int(o == h)}">{o:,} hours</button>' for o in opts)
    per = "this year" if W["kind"] == "year" else "this month"
    return slide("#ffb020",
                 f'<p class="k r"{r(0)}>Quick quiz</p>'
                 f'<h2 class="r"{r(1)}>How many hours did you spend working with Claude {per}?</h2>'
                 f'<div class="opts r"{r(2)}>{btn}</div>'
                 f'<p class="u reveal">Answer below. Next slide has the full story.</p>', "quiz")


def s_hours(W, c):
    m = c["active_minutes"]
    if m < 30:
        return None
    work = m / 60 / 8
    sess = f" across {n_of(c['sessions'], 'session')}" if c.get("sessions") else ""
    return slide("#ff6b4a",
                 f'<p class="k r"{r(0)}>Time with Claude</p>'
                 f'<h1 class="r"{r(1)}>{num(m / 60, "dec")} <small>hours</small></h1>'
                 f'<p class="u r"{r(2)}>Actively working together{esc(sess)}. That is about '
                 f'{work:,.0f} full {"workday" if round(work) == 1 else "workdays"}.</p>'
                 f'<p class="note r"{r(4)}>Pauses over 10 minutes are cut. Sessions running at the same time count once.</p>')


def s_words(W, c):
    if not c["prompts"]:
        return None
    novels = c["words"] / WORDS_PER_NOVEL
    pages = c["words"] / WORDS_PER_PAGE
    per = 5_000 if c["words"] < 200_000 else 25_000       # one book on the shelf
    n_books = max(1, min(40, round(c["words"] / per)))
    hues = ["#ff6b4a", "#7c5cff", "#1ed760", "#ffb020", "#2fb7ff", "#ff4fa3", "#b0e05a", "#f5f0e6"]
    books = "".join(f'<i style="--j:{i};height:{62 + (i * 37) % 38}%;width:{16 + (i * 13) % 12}px;'
                    f'background:{hues[(i * 5) % len(hues)]}"></i>' for i in range(n_books))
    line = (f"That is about {novels:,.1f} novels" if novels >= 1.05 else
            f"That is {pages:,.0f} pages, about {novels * 100:,.0f} percent of a novel") +         f" of instructions. Each book on the shelf is {per:,} words."
    return slide("#7c5cff",
                 f'<p class="k r"{r(0)}>You typed</p>'
                 f'<h1 class="r"{r(1)}>{num(c["prompts"])} <small>prompts</small></h1>'
                 f'<p class="big r"{r(2)}>{num(c["words"])} words</p>'
                 f'<div class="shelf r"{r(3)}>{books}</div>'
                 f'<p class="u r"{r(4)}>{esc(line)}</p>')


def clock_svg(hours: list, peak: int, size=360) -> str:
    top = max(hours) or 1
    cx = cy = size / 2
    r0, r1 = size * 0.26, size * 0.49
    parts = [f'<circle cx="{cx}" cy="{cy}" r="{r0 - 6}" class="face"/>']
    for h, n in enumerate(hours):
        a = (h / 24) * 2 * math.pi - math.pi / 2
        ln = r0 + (r1 - r0) * (0.04 + 0.96 * n / top)
        x0, y0 = cx + r0 * math.cos(a), cy + r0 * math.sin(a)
        x1, y1 = cx + ln * math.cos(a), cy + ln * math.sin(a)
        parts.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" '
                     f'class="{"pk" if h == peak else "hb"}" style="--j:{h}"/>')
    for h, t in ((0, "12a"), (6, "6a"), (12, "12p"), (18, "6p")):
        a = (h / 24) * 2 * math.pi - math.pi / 2
        rr = r0 - 20
        parts.append(f'<text x="{cx + rr * math.cos(a):.1f}" y="{cy + rr * math.sin(a) + 5:.1f}">{t}</text>')
    parts.append(f'<text x="{cx}" y="{cy + 10}" class="ct">{clock(peak).replace(" ", "")}</text>')
    return f'<svg class="clock" viewBox="0 0 {size} {size}">{"".join(parts)}</svg>'


def s_clock(W, c):
    if sum(c["hours"]) < 5:
        return None
    peak = max(range(24), key=lambda h: c["hours"][h])
    return slide("#ff4fa3",
                 f'<div class="split"><div><p class="k r"{r(0)}>Your Claude clock peaks at {esc(clock(peak))}</p>'
                 f'<h1 class="r"{r(1)}>{esc(peak_label(peak))}</h1>'
                 f'<p class="u r"{r(2)}>{c["hours"][peak]:,} prompts landed in that hour. '
                 f'Each bar is one hour of the day.</p></div>'
                 f'<div class="r"{r(3)}>{clock_svg(c["hours"], peak)}</div></div>', "wide")


def s_bigday(W, c):
    if not c["days"]:
        return None
    k, n = max(c["days"].items(), key=lambda kv: (kv[1], kv[0]))
    bits = [n_of(n, "prompt")]
    if c["day_minutes"].get(k):
        bits.append(f"{hours_text(c['day_minutes'][k])} hours with Claude")
    if c["token_days"].get(k):
        bits.append(f"{short(c['token_days'][k])} tokens")
    return slide("#2fb7ff",
                 f'<p class="k r"{r(0)}>Your biggest day</p>'
                 f'<h1 class="r"{r(1)}>{esc(nice_day(date.fromisoformat(k)))}</h1>'
                 f'<p class="u r"{r(2)}>{esc(", ".join(bits))}.</p>')


def bars(rows, color_of=None) -> str:
    top = max((n for _, n in rows), default=1) or 1
    out = []
    for i, (name, n) in enumerate(rows):
        col = color_of(name) if color_of else "var(--c)"
        out.append(f'<div class="bar" style="--j:{i}"><span>{esc(name)}</span>'
                   f'<i style="width:{max(2, n / top * 100):.0f}%;background:{col}"></i><b>{n:,}</b></div>')
    return f'<div class="bars">{"".join(out)}</div>'


def s_model(W, c):
    if not c["models"]:
        return None
    total = sum(c["models"].values())
    ranked = sorted(c["models"].items(), key=lambda kv: -kv[1])
    top, n = ranked[0]
    rest = ", ".join(f"{m} {v / total * 100:.0f}%" for m, v in ranked[1:4] if v / total >= 0.005)
    return slide("#b0e05a",
                 f'<p class="k r"{r(0)}>Your model of choice</p>'
                 f'<h1 class="r"{r(1)}>{esc(top)}</h1>'
                 f'<p class="big r"{r(2)}>{n / total * 100:.0f}% of replies</p>'
                 + (f'<p class="u r"{r(3)}>Also in the mix {esc(rest)}.</p>' if rest else ""))


def s_tools(W, c):
    if not c["tools"]:
        return None
    ranked = sorted(c["tools"].items(), key=lambda kv: -kv[1])[:6]
    return slide("#ffb020",
                 f'<p class="k r"{r(0)}>Claude\'s toolbox</p>'
                 f'<h1 class="r"{r(1)}>{num(c["tool_calls"])} <small>tool calls</small></h1>'
                 f'<p class="u r"{r(2)}>The go-to was {esc(ranked[0][0])}.</p>'
                 f'<div class="r"{r(3)}>{bars(ranked)}</div>', "wide")


def s_skills(W, c):
    if not c["skills"]:
        return None
    ranked = sorted(c["skills"].items(), key=lambda kv: -kv[1])[:6]
    chips = "".join(f'<li style="--j:{i}"><b>{i + 1}</b><span>{esc(k)}</span><em>{v:,}</em></li>'
                    for i, (k, v) in enumerate(ranked))
    return slide("#7c5cff",
                 f'<p class="k r"{r(0)}>Your most used skills and commands</p>'
                 f'<h1 class="r"{r(1)}>{esc(ranked[0][0])}</h1>'
                 f'<ol class="rank r"{r(2)}>{chips}</ol>', "wide")


def s_receipts(W, c):
    rc = c["receipts"]
    if not c["prompts"]:
        return None
    polite = (rc["please"] + rc["thanks"]) / max(1, c["prompts"]) * 100
    right = (f"{rc['right']:,}" if rc["right"] else "0")
    rows = [("Please", f"{rc['please']:,}"), ("Thank you", f"{rc['thanks']:,}"),
            ("You're absolutely right", right), ("Times you hit stop", f"{rc['interrupts']:,}")]
    lines = "".join(f'<div class="rl" style="--j:{i}"><span>{esc(a)}</span><b>{esc(b)}</b></div>'
                    for i, (a, b) in enumerate(rows))
    sub = ("Claude never once told you that you were absolutely right." if not rc["right"]
           else "Claude agreed with you, absolutely.")
    return slide("#1ed760",
                 f'<p class="k r"{r(0)}>The receipts</p>'
                 f'<div class="receipt r"{r(1)}><p class="rh">{esc(W["label"].upper())}</p>{lines}'
                 f'<div class="rl tot"><span>Manners per 100 prompts</span><b>{polite:.0f}</b></div>'
                 f'<p class="rf">Thank you for prompting</p></div>'
                 f'<p class="u r"{r(3)}>{esc(sub)}</p>')


def s_tokens(W, c):
    t = c["tokens"]["total"]
    if not t:
        return None
    reads = c["tokens"]["cache_read"] / t * 100 if t else 0
    extra = f" {reads:.0f}% of them were cache reads, the cheap kind." if reads >= 20 else ""
    src = (" Older days come from your saved token ledger, since Claude Code clears old logs."
           if c.get("token_source") == "ledger" else "")
    return slide("#ff6b4a",
                 f'<p class="k r"{r(0)}>Tokens through the pipes</p>'
                 f'<h1 class="r"{r(1)}>{num(t, "short")}</h1>'
                 f'<p class="big r"{r(2)}>worth about {num(c["cost"], "money")}</p>'
                 f'<p class="u r"{r(3)}>At API list prices.{esc(extra)}</p>'
                 f'<p class="note r"{r(4)}>An estimate, not what you paid.{esc(src)}</p>')


def s_chat(W, ch):
    if not ch or not ch.get("chats"):
        return None
    return slide("#ff4fa3",
                 f'<p class="k r"{r(0)}>In the Claude app</p>'
                 f'<h1 class="r"{r(1)}>{num(ch["chats"])} <small>chats</small></h1>'
                 f'<p class="u r"{r(2)}>{ch["sent"]:,} messages from you, {ch["messages"]:,} in all, '
                 f'on {n_of(ch["days"], "day")}.</p>')


def s_notes(W, d) -> list:
    """The notes folder slides, the same counts as the first Wrapped."""
    LABEL = W["labels"]
    out = []
    per = "year" if W["kind"] == "year" else "month"
    k = f'<p class="k r"{r(0)}>From your notes</p>'
    if d["tasks"]:
        top = max(d["tasks_by_area"].items(), key=lambda kv: kv[1])
        out.append(slide("#1ed760", k + f'<p class="big r"{r(1)}>You finished</p><h1 class="r"{r(2)}>{esc(n_of(d["tasks"], "task"))}</h1>'
                         f'<p class="u r"{r(3)}>{top[1]} of them for {esc(LABEL[top[0]])}.</p>'))
    if d["chats"]:
        sub = f"{d['messages']:,} messages back and forth."
        if d["chat_day"]:
            sub += f" Busiest was {nice_day(date.fromisoformat(d['chat_day'][0]))}, {d['chat_day'][1]} chats."
        out.append(slide("#2fb7ff", k + f'<p class="big r"{r(1)}>You ran</p><h1 class="r"{r(2)}>{esc(n_of(d["chats"], "Claude chat"))}</h1>'
                         f'<p class="u r"{r(3)}>{esc(sub)}</p>'))
    if d["meetings"]:
        out.append(slide("#ffb020", k + f'<p class="big r"{r(1)}>You sat in</p><h1 class="r"{r(2)}>{esc(n_of(d["meetings"], "meeting"))}</h1>'
                         f'<p class="u r"{r(3)}>Every one written up.</p>'))
    if d["days_logged"]:
        out.append(slide("#ff4fa3", k + f'<p class="big r"{r(1)}>You logged</p><h1 class="r"{r(2)}>{d["days_logged"]} <small>of {d["month_len"]} days</small></h1>'
                         f'<p class="u r"{r(3)}>{d["log_lines"]:,} Log lines in the daily notes.</p>'))
    if d["journal"] >= 3:
        out.append(slide("#b0e05a", k + f'<p class="big r"{r(1)}>You journaled</p><h1 class="r"{r(2)}>{esc(n_of(d["journal"], "day"))}</h1>'
                         f'<p class="u r"{r(3)}>Longest streak {esc(n_of(d["journal_streak"], "day"))} in a row.</p>'))
    if d["laptop_hours"] >= 1:
        out.append(slide("#2fb7ff", k + f'<p class="big r"{r(1)}>Tracked at the laptop</p><h1 class="r"{r(2)}>{d["laptop_hours"]:,.0f} hours</h1>'
                         f'<p class="u r"{r(3)}>By the week tracker.</p>'))
    if d["ranked"]:
        rows = [(LABEL[a], n) for a, n in d["ranked"][:6]]
        colors = W.get("colors", {})
        out.append(slide(colors.get(d["top"], "#7c5cff"),
                         k + f'<p class="big r"{r(1)}>Your top area</p><h1 class="r"{r(2)}>{esc(LABEL[d["top"]])}</h1>'
                         f'<p class="u r"{r(3)}>Most tasks and chats this {per}.</p>'
                         f'<div class="r"{r(4)}>{bars(rows, lambda nm: colors.get(next((a for a, l in LABEL.items() if l == nm), "other"), "#8a8f98"))}</div>',
                         "wide"))
    return out


def s_persona(W, p):
    if not p:
        return None
    cols = "".join(f'<div class="tr" style="--j:{i}"><b>{esc(l)}</b><p>{esc(t)}</p><span>{esc(why)}</span></div>'
                   for i, (l, t, why) in enumerate(p["traits"]))
    return slide("#7c5cff",
                 f'<p class="k r"{r(0)}>Your Claude personality</p>'
                 f'<h1 class="r"{r(1)}>{esc(p["name"])}</h1>'
                 f'<div class="traits r"{r(2)}>{cols}</div>', "wide")


# ---------- the share card ----------

def tiles(W, kind) -> list[tuple[str, str]]:
    c, d = W.get("claude"), W.get("notes")
    t = []
    if c and c["prompts"]:
        t += [(f"{c['prompts']:,}", "Prompts"), (hours_text(c["active_minutes"]), "Hours with Claude"),
              (f"{len(c['days'])}", "Days active"), (short(c["tokens"]["total"]), "Tokens"),
              (f"{c['tool_calls']:,}", "Tool calls"), (f"{c['streak']}", "Day streak")]
    if d:
        t += [(f"{d['tasks']:,}", "Tasks done"), (f"{d['meetings']:,}", "Meetings")]
        if d["journal"] >= 3:
            t.append((f"{d['journal']}", "Journal days"))
    ch = W.get("chat")
    if ch and ch.get("chats"):
        t.append((f"{ch['chats']:,}", "App chats"))
    if c and c["prompts"]:
        t += [(short(c["words"]), "Words typed"), (f"{c['subagents']:,}", "Helper agents")]
    t = [x for x in t if x[0] not in ("0", "0.0")]
    n = 9 if kind == "share" else 8
    t = t[:n]
    if kind == "share" and len(t) > 6:
        t = t[:6] if len(t) < 9 else t                # keep full rows of three
    if kind == "story" and len(t) % 2:
        t = t[:-1]
    return t


def card(W, kind: str) -> str:
    c, p = W.get("claude"), W.get("persona")
    who = f"{esc(W['name'])}'s " if W["name"] else ""
    head = (f'<div class="ch"><p>{who}{esc(W["label"])}</p><h2>Wrapped</h2></div>')
    grid = "".join(f"<div><b>{esc(v)}</b><span>{esc(k)}</span></div>" for v, k in tiles(W, kind))
    persona = ""
    if p:
        letters = "".join(f"<i>{esc(l)}</i>" for l in p["code"])
        persona = f'<div class="cp"><div class="code">{letters}</div><p>{esc(p["name"])}</p></div>'
    clk = ""
    if c and sum(c["hours"]) >= 5:
        top = max(c["hours"]) or 1
        peak = max(range(24), key=lambda h: c["hours"][h])
        hb = "".join(f'<i class="{"pk" if h == peak else ""}" style="height:{6 + 94 * n / top:.0f}%"></i>'
                     for h, n in enumerate(c["hours"]))
        clk = (f'<div class="cc"><div class="hist">{hb}</div><div class="ax"><span>12a</span><span>6a</span>'
               f'<span>12p</span><span>6p</span><span>12a</span></div>'
               f'<p>Peak hour {esc(clock(peak))}, {esc(peak_label(peak))}</p></div>')
    foot = '<p class="cf">Made with Wrapped for Claude Code</p>'
    mid = f'<div class="row">{persona}{clk}</div>' if kind == "share" else persona + clk
    return (f'<div class="card {kind}" data-theme="{esc(W["theme"])}"><div class="glow"></div>'
            f'{head}<div class="cg">{grid}</div>{mid}{foot}</div>')


def s_end(W):
    themes = "".join(f'<button class="th" data-t="{k}" style="background:linear-gradient(135deg,{a},{b})" '
                     f'aria-label="{k} theme"></button>' for k, (a, b) in THEMES.items())
    per = "year" if W["kind"] == "year" else "month"
    warn = f'<p class="note">{esc(W["warn"])}</p>' if W.get("warn") else ""
    return slide("#7c5cff",
                 f'<div class="split end"><div><p class="k r"{r(0)}>{esc(W["label"])}</p>'
                 f'<h2 class="r"{r(1)}>The {per} in one card</h2>'
                 f'<p class="u r"{r(2)}>Counts only. No prompts, no project or file names. '
                 f'Pick a color, then grab the PNG from the out folder.</p>'
                 f'<div class="themes r"{r(3)}>{themes}</div>{warn}'
                 f'<p class="note r"{r(4)}>Press R to watch again.</p></div>'
                 f'<div class="cardbox r"{r(2)}>{card(W, "story")}</div></div>', "wide last")


def render(W: dict) -> str:
    c = W.get("claude")
    slides = [s_cover(W)]
    if c and c["prompts"]:
        slides += [s_first(W, c), s_days(W, c), s_quiz(W, c), s_hours(W, c), s_words(W, c), s_clock(W, c),
                   s_bigday(W, c), s_model(W, c), s_tools(W, c), s_skills(W, c), s_receipts(W, c), s_tokens(W, c)]
    slides.append(s_chat(W, W.get("chat")))
    if W.get("notes"):
        slides += s_notes(W, W["notes"])
    slides.append(s_persona(W, W.get("persona")))
    slides.append(s_end(W))
    body = "".join(s for s in slides if s)
    cards = card(W, "share") + card(W, "story")
    title = f"{W['name'] + ' ' if W['name'] else ''}{W['label']} Wrapped"
    themes = json.dumps({k: list(v) for k, v in THEMES.items()})
    return (TEMPLATE.replace("{{title}}", esc(title)).replace("{{body}}", body)
            .replace("{{cards}}", cards).replace("{{themes}}", themes))


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{{title}}</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
html,body{height:100%;background:#0b0b0f;color:#fff;font-family:"Segoe UI Variable Display","Segoe UI",-apple-system,BlinkMacSystemFont,"Helvetica Neue",system-ui,sans-serif;-webkit-font-smoothing:antialiased}
body{overflow:hidden;user-select:none;-webkit-user-select:none;-webkit-tap-highlight-color:transparent}
.slide{position:fixed;inset:0;display:flex;align-items:center;justify-content:center;padding:9vh 7vw 8vh;overflow:hidden;
  background:radial-gradient(120% 90% at 85% 8%,var(--c) 0%,#0b0b0f 60%);opacity:0;visibility:hidden;transition:opacity .45s ease,visibility 0s .45s}
.slide::before{content:"";position:absolute;width:75vmin;height:75vmin;border-radius:50%;right:-20vmin;bottom:-26vmin;background:var(--c);opacity:.2;
  filter:blur(2px);transform:scale(.6);transition:transform 1.6s cubic-bezier(.2,.8,.2,1)}
.slide::after{content:"";position:absolute;inset:0;background:repeating-linear-gradient(115deg,#ffffff05 0 2px,transparent 2px 9px);pointer-events:none}
.slide.on{opacity:1;visibility:visible;transition:opacity .45s ease}
.slide.on::before{transform:scale(1)}
.in{position:relative;z-index:1;width:100%;max-width:980px;min-width:0}
.k{font-size:clamp(17px,2.6vw,26px);font-weight:600;opacity:.88;letter-spacing:.01em}
h1{font-size:clamp(50px,10.5vw,138px);line-height:.95;font-weight:800;letter-spacing:-.045em;margin:.14em 0 .22em}
h1 small{font-size:.38em;letter-spacing:-.02em;font-weight:700;opacity:.85}
h1.mega{font-size:clamp(60px,13vw,170px);margin:.02em 0}
h2{font-size:clamp(34px,5.6vw,66px);line-height:1.02;font-weight:800;letter-spacing:-.035em;margin:.25em 0 .5em}
.grad{background:linear-gradient(90deg,#fff,var(--c) 60%,#ff4fa3);-webkit-background-clip:text;background-clip:text;color:transparent}
.big{font-size:clamp(24px,4vw,44px);font-weight:700;letter-spacing:-.02em;margin-bottom:.4em}
.u{font-size:clamp(17px,2.3vw,24px);opacity:.82;max-width:34em;line-height:1.38}
.note{margin-top:22px;font-size:clamp(13px,1.6vw,16px);opacity:.6;max-width:44em;line-height:1.45}
.hint{margin-top:9vh;font-size:15px;opacity:.55}
.r{opacity:0}
.on .r{animation:rise .9s cubic-bezier(.2,.8,.2,1) both;animation-delay:calc(var(--d,0)*1ms + 150ms)}
@keyframes rise{from{opacity:0;transform:translateY(38px);filter:blur(8px)}to{opacity:1;transform:none;filter:none}}
@keyframes pop{from{opacity:0;transform:scale(.3)}to{opacity:1;transform:none}}
@keyframes grow{from{transform:scaleX(0)}to{transform:none}}
@keyframes up{from{transform:scaleY(0)}to{transform:none}}
/* progress */
#bars{position:fixed;top:0;left:0;right:0;z-index:5;display:flex;gap:4px;padding:14px 16px 0}
#bars div{flex:1;height:3px;border-radius:2px;background:#ffffff40;overflow:hidden}
#bars i{display:block;height:100%;width:0;background:#fff}
#count{position:fixed;left:18px;bottom:14px;z-index:5;font-size:12px;letter-spacing:.2em;font-weight:700;opacity:.45}
#pause{position:fixed;right:18px;bottom:12px;z-index:5;font-size:12px;letter-spacing:.15em;font-weight:700;opacity:0;transition:opacity .2s}
body.paused #pause{opacity:.6}
/* calendars */
.cals{display:flex;gap:28px;margin-top:22px}
.cal p{font-weight:700;opacity:.7;margin-bottom:8px;font-size:14px;letter-spacing:.08em;text-transform:uppercase}
.cal .g{display:grid;grid-template-columns:repeat(7,clamp(26px,4.4vw,46px));gap:6px}
.cal b{font-size:11px;opacity:.5;text-align:center;font-weight:600}
.cal i{display:flex;align-items:center;justify-content:center;aspect-ratio:1;border-radius:8px;font-style:normal;font-size:12px;
  font-weight:600;background:#ffffff12;color:#ffffff70}
.cal i.e{background:none}
.cal i.l1{background:color-mix(in srgb,var(--c) 35%,transparent);color:#fff}
.cal i.l2{background:color-mix(in srgb,var(--c) 60%,transparent);color:#fff}
.cal i.l3{background:color-mix(in srgb,var(--c) 85%,transparent);color:#0b0b0f}
.cal i.l4{background:var(--c);color:#0b0b0f;box-shadow:0 0 18px color-mix(in srgb,var(--c) 70%,transparent)}
.on .cal i{animation:pop .5s cubic-bezier(.3,1.5,.5,1) both;animation-delay:calc(var(--j)*22ms + 500ms)}
.cals.year{display:grid;grid-template-columns:repeat(6,1fr);gap:18px 22px}
.cal.mini .g{grid-template-columns:repeat(7,1fr);gap:3px}
.cal.mini i{border-radius:3px}
.cal.mini p{font-size:11px;margin-bottom:5px}
.on .cal.mini i{animation-delay:calc(var(--j)*12ms + 400ms)}
/* quiz */
.opts{display:flex;gap:14px;flex-wrap:wrap;margin:8px 0 22px}
.opt{font:inherit;font-size:clamp(20px,3vw,30px);font-weight:800;color:#fff;background:#ffffff14;border:2px solid #ffffff35;border-radius:999px;
  padding:16px 30px;cursor:pointer;transition:transform .2s,background .3s,border-color .3s}
.opt:hover{transform:translateY(-2px);border-color:#fff}
.quiz.done .opt[data-ok="1"]{background:#1ed760;border-color:#1ed760;color:#0b0b0f;transform:scale(1.08)}
.quiz.done .opt[data-ok="0"]{opacity:.35}
.quiz .reveal{opacity:.6}
/* shelf */
.shelf{display:flex;align-items:flex-end;gap:4px;height:clamp(90px,17vh,160px);margin:20px 0 22px;padding:0 6px;border-bottom:7px solid #ffffffb0;max-width:760px;flex-wrap:nowrap}
.shelf i{display:block;border-radius:4px 4px 1px 1px;transform-origin:bottom;box-shadow:inset -5px 0 0 #00000030,inset 0 10px 0 #ffffff25}
.on .shelf i{animation:up .6s cubic-bezier(.3,1.4,.5,1) both;animation-delay:calc(var(--j)*60ms + 600ms)}
/* bars */
.bars{margin-top:20px;max-width:820px}
.bar{display:grid;grid-template-columns:minmax(100px,240px) minmax(0,1fr) 64px;align-items:center;gap:14px;margin:11px 0;font-size:clamp(14px,1.9vw,19px)}
.bar span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-weight:600}
.bar i{display:block;height:14px;border-radius:7px;transform-origin:left}
.on .bar i{animation:grow 1s cubic-bezier(.2,.8,.2,1) both;animation-delay:calc(var(--j)*120ms + 600ms)}
.bar b{text-align:right;opacity:.85;font-variant-numeric:tabular-nums}
/* skills */
.rank{list-style:none;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;max-width:820px;margin-top:10px}
.rank li{display:flex;align-items:center;gap:14px;background:#ffffff12;border-radius:16px;padding:14px 18px}
.rank b{font-size:14px;opacity:.55;width:18px}
.rank span{flex:1;font-weight:700;font-size:clamp(16px,2.2vw,22px);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.rank em{font-style:normal;opacity:.7;font-variant-numeric:tabular-nums}
.rank li:first-child{background:var(--c);color:#0b0b0f}
/* clock */
.split{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:4vw;align-items:center}
.clock{width:min(40vw,62vh,520px);height:auto;display:block;margin:auto}
.clock .face{fill:#ffffff0d;stroke:#ffffff25}
.clock line{stroke-width:11;stroke-linecap:round;transform-origin:50% 50%;transform-box:view-box}
.clock .hb{stroke:#ffffff70}.clock .pk{stroke:var(--c);filter:drop-shadow(0 0 8px var(--c))}
.clock text{fill:#ffffff80;font-size:13px;font-weight:600;text-anchor:middle}
.clock .ct{fill:#fff;font-size:30px;font-weight:800}
.on .clock line{animation:pop .6s cubic-bezier(.3,1.4,.5,1) both;animation-delay:calc(var(--j)*35ms + 500ms)}
/* receipt */
.receipt{background:#fbfaf6;color:#18181b;width:100%;max-width:440px;padding:26px 26px 22px;margin:16px 0 22px;font-family:Consolas,"SF Mono",Menlo,monospace;
  font-size:15px;transform:rotate(-1.5deg);box-shadow:0 30px 60px #00000070;
  -webkit-mask:radial-gradient(circle 7px at 50% 100%,transparent 6px,#000 7px) 0 0/18px 100%;mask:radial-gradient(circle 7px at 50% 100%,transparent 6px,#000 7px) 0 0/18px 100% repeat-x;padding-bottom:30px}
.rh{text-align:center;letter-spacing:.25em;font-weight:700;padding-bottom:12px;border-bottom:2px dashed #18181b50;margin-bottom:10px}
.rl{display:flex;justify-content:space-between;gap:16px;padding:6px 0}
.rl.tot{border-top:2px dashed #18181b50;margin-top:8px;padding-top:12px;font-weight:700}
.rf{text-align:center;margin-top:14px;font-size:12px;letter-spacing:.2em;opacity:.6;text-transform:uppercase}
.on .rl{animation:rise .5s both;animation-delay:calc(var(--j)*180ms + 600ms)}
/* personality */
.traits{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;margin-top:10px}
.tr{background:#ffffff12;border-radius:20px;padding:20px 18px 18px;border:1px solid #ffffff20}
.tr b{display:block;font-size:clamp(48px,7vw,84px);font-weight:900;line-height:1;letter-spacing:-.04em;
  background:linear-gradient(160deg,#fff,var(--c));-webkit-background-clip:text;background-clip:text;color:transparent}
.tr p{font-weight:800;font-size:clamp(16px,2vw,21px);margin:10px 0 6px}
.tr span{font-size:14px;opacity:.7;line-height:1.35;display:block}
.on .tr{animation:pop .7s cubic-bezier(.3,1.4,.5,1) both;animation-delay:calc(var(--j)*200ms + 500ms)}
/* end */
.end{grid-template-columns:minmax(0,1fr) auto}
.cardbox{width:min(40vw,calc(78vh * 1080 / 1920));aspect-ratio:1080/1920;position:relative}
.cardbox .card{position:absolute;left:0;top:0;transform-origin:0 0;border-radius:36px;box-shadow:0 40px 80px #00000080}
.themes{display:flex;gap:12px;margin-top:22px}
.th{width:44px;height:44px;border-radius:50%;border:3px solid #ffffff40;cursor:pointer}
.th.sel{border-color:#fff;transform:scale(1.12)}
/* card */
.card{--a:#7c5cff;--b:#ff4fa3;width:1080px;position:relative;overflow:hidden;color:#fff;
  background:radial-gradient(110% 70% at 95% 0%,var(--a) 0%,#0d0c14 58%);padding:92px 88px;display:flex;flex-direction:column}
.card[data-theme=green]{--a:#1ed760;--b:#2fb7ff}.card[data-theme=sunset]{--a:#ff6b4a;--b:#ffb020}.card[data-theme=ocean]{--a:#2fb7ff;--b:#7c5cff}
.card .glow{position:absolute;width:1300px;height:1300px;right:-520px;bottom:-560px;background:radial-gradient(circle,var(--b) 0%,transparent 62%);opacity:.42}
.card>*{position:relative}
.card.share{height:1350px;padding:84px 84px 72px}.card.story{height:1920px;padding:104px 84px 84px}
.ch p{font-size:38px;font-weight:600;opacity:.88}
.ch h2{font-size:150px;line-height:.9;letter-spacing:-.05em;margin:.06em 0 0;background:linear-gradient(90deg,#fff 30%,var(--b));-webkit-background-clip:text;background-clip:text;color:transparent;padding-bottom:12px}
.cg{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin:44px 0 40px}
.story .cg{grid-template-columns:repeat(2,1fr);gap:20px;margin:56px 0 52px}
.cg div{background:#ffffff16;border:1px solid #ffffff22;border-radius:28px;padding:22px 28px;backdrop-filter:blur(6px)}
.cg b{display:block;font-size:62px;font-weight:800;letter-spacing:-.035em;line-height:1.08}
.story .cg b{font-size:76px}
.cg span{font-size:24px;opacity:.72;font-weight:600}
.row{display:grid;grid-template-columns:auto 1fr;gap:40px;align-items:end}
.cp .code{display:flex;gap:12px}
.cp i{font-style:normal;width:96px;height:112px;border-radius:22px;background:#fff;color:#0d0c14;display:flex;align-items:center;justify-content:center;
  font-size:72px;font-weight:900;letter-spacing:-.04em}
.cp i:nth-child(2n){background:var(--a);color:#0d0c14}
.cp p{font-size:34px;font-weight:800;margin-top:18px;letter-spacing:-.01em}
.story .cp i{width:150px;height:170px;font-size:112px;border-radius:30px}
.story .cp .code{gap:18px}.story .cp p{font-size:48px;margin-top:22px}
.cc .hist{display:flex;align-items:flex-end;gap:5px;height:150px}
.cc .hist i{flex:1;background:#ffffff55;border-radius:4px 4px 1px 1px;min-height:4px}
.cc .hist i.pk{background:var(--a);box-shadow:0 0 20px var(--a)}
.cc .ax{display:flex;justify-content:space-between;font-size:18px;opacity:.55;margin-top:8px}
.cc p{font-size:26px;font-weight:700;margin-top:12px;opacity:.9}
.story .cc{margin-top:56px}.story .cc .hist{height:170px;gap:8px}.story .cc p{font-size:34px}.story .cc .ax{font-size:22px}
.cf{margin-top:auto;font-size:24px;opacity:.55;font-weight:600}
#cards{display:none}
/* modes */
body.share,body.story{overflow:hidden;background:#0d0c14}
body.share #cards,body.story #cards{display:block}
body.share .story,body.story .share,body.share .slide,body.story .slide,body.share #bars,body.story #bars,body.share #count,body.story #count{display:none!important}
body.all{overflow:auto}body.all .slide{position:relative;opacity:1;visibility:visible;min-height:100vh}
body.all #bars,body.all #count{display:none}
body.still *,body.still *::before,body.all *,body.all *::before{animation:none!important;transition:none!important}
body.still .r,body.all .r{opacity:1}
body.still .slide::before,body.all .slide::before{transform:none}
@media (max-width:760px){
  .split,.end{grid-template-columns:minmax(0,1fr)}.clock{width:min(78vw,360px)}
  .traits{grid-template-columns:repeat(2,minmax(0,1fr))}.rank{grid-template-columns:minmax(0,1fr)}
  .tr{padding:16px 14px}.receipt{font-size:13px;padding:20px 18px 28px}
  .cals.year{grid-template-columns:repeat(3,1fr)}
  .cardbox{width:min(70vw,calc(46vh * 1080 / 1920));margin:auto}
  .bar{grid-template-columns:104px minmax(0,1fr) 52px;gap:10px}
}
@media (max-height:760px){h1{font-size:clamp(44px,8.5vw,110px)}.cal .g{grid-template-columns:repeat(7,clamp(22px,3.6vw,36px))}}
</style></head><body>
<div id="bars"></div><div id="count"></div><div id="pause">PAUSED</div>
{{body}}
<div id="cards">{{cards}}</div>
<script>
(function(){
var THEMES={{themes}};
var S=[].slice.call(document.querySelectorAll('.slide')),B=document.getElementById('bars'),C=document.getElementById('count');
var opts={};location.hash.slice(1).split('&').forEach(function(p){if(!p)return;var kv=p.split('=');opts[kv[0]]=kv.length>1?kv[1]:true});
var body=document.body;
['all','share','story','still'].forEach(function(m){if(opts[m])body.classList.add(m)});
function setTheme(t){if(!THEMES[t])return;[].forEach.call(document.querySelectorAll('.card'),function(c){c.setAttribute('data-theme',t)});
  [].forEach.call(document.querySelectorAll('.th'),function(b){b.classList.toggle('sel',b.getAttribute('data-t')==t)})}
setTheme(opts.theme||'violet');
[].forEach.call(document.querySelectorAll('.th'),function(b){b.addEventListener('click',function(e){e.stopPropagation();setTheme(b.getAttribute('data-t'))})});
function fit(){[].forEach.call(document.querySelectorAll('.cardbox'),function(box){var c=box.firstElementChild;c.style.transform='scale('+(box.clientWidth/1080)+')'})}
window.addEventListener('resize',fit);fit();
if(opts.share||opts.story||opts.all)return;
var still=!!opts.still,DUR=6500,QDUR=14000,idx=0,t0=0,paused=false,held=0,left=0;
S.forEach(function(){var d=document.createElement('div');d.appendChild(document.createElement('i'));B.appendChild(d)});
var fills=[].slice.call(B.querySelectorAll('i'));
function short(n){var u=[[1e9,'B'],[1e6,'M'],[1e3,'K']];for(var i=0;i<3;i++)if(n>=u[i][0]){var v=n/u[i][0];return (v<100?v.toFixed(1):v.toFixed(0)).replace('.0','')+u[i][1]}return Math.round(n)+''}
function fmt(v,f){if(f=='short')return short(v);if(f=='money')return '$'+(v>=10?Math.round(v).toLocaleString('en-US'):v.toFixed(2));
  if(f=='dec')return v<10?v.toFixed(1):Math.round(v).toLocaleString('en-US');return Math.round(v).toLocaleString('en-US')}
function count(sl){[].forEach.call(sl.querySelectorAll('.num'),function(el){var to=+el.getAttribute('data-to'),f=el.getAttribute('data-f'),st=null;
  if(still){el.textContent=fmt(to,f);return}
  function step(ts){if(!st)st=ts;var p=Math.min(1,(ts-st-350)/1500);if(p<0)p=0;var e=1-Math.pow(1-p,4);el.textContent=fmt(to*e,f);if(p<1)requestAnimationFrame(step)}
  el.textContent=fmt(0,f);requestAnimationFrame(step)})}
function dur(){return S[idx].classList.contains('quiz')&&!S[idx].classList.contains('done')?QDUR:DUR}
function show(i){i=Math.max(0,Math.min(S.length-1,i));S.forEach(function(s,j){s.classList.toggle('on',j==i)});
  fills.forEach(function(f,j){f.style.width=j<i?'100%':'0'});idx=i;left=0;t0=performance.now();
  C.textContent=(i<9?'0':'')+(i+1)+' / '+S.length;count(S[i]);if(S[i].classList.contains('last'))fit()}
function next(){if(idx<S.length-1)show(idx+1)}
function prev(){show(idx-1)}
function tick(now){if(!still&&!paused){var p=(left+now-t0)/dur();fills[idx].style.width=Math.min(100,p*100)+'%';if(p>=1&&idx<S.length-1)next()}
  else{t0=now}
  requestAnimationFrame(tick)}
function pause(on){if(on&&!paused){left+=performance.now()-t0}paused=on;body.classList.toggle('paused',on);t0=performance.now()}
document.addEventListener('pointerdown',function(e){if(e.target.closest('button'))return;held=Date.now();setTimeout(function(){if(held&&Date.now()-held>=220)pause(true)},230)});
document.addEventListener('pointerup',function(e){if(e.target.closest('button'))return;var long=held&&Date.now()-held>=220;held=0;
  if(long){pause(false);return}if(e.clientX<window.innerWidth*0.3)prev();else next()});
document.addEventListener('keydown',function(e){if(e.key=='ArrowRight'||e.key=='PageDown'){next()}else if(e.key=='ArrowLeft'||e.key=='PageUp'){prev()}
  else if(e.key==' '){e.preventDefault();pause(!paused)}else if(e.key=='r'||e.key=='R'){show(0)}});
[].forEach.call(document.querySelectorAll('.opt'),function(b){b.addEventListener('click',function(e){e.stopPropagation();var q=b.closest('.quiz');
  if(q.classList.contains('done'))return;q.classList.add('done');var ok=b.getAttribute('data-ok')=='1';
  q.querySelector('.reveal').textContent=ok?'Spot on.':'Not quite. The green one is right.';left=0;t0=performance.now()-DUR*0.4})});
if(still)S.forEach(function(s){if(s.classList.contains('quiz'))s.classList.add('done')});
show(Math.max(0,(+opts.s||1)-1));requestAnimationFrame(tick);
})();
</script></body></html>
"""
