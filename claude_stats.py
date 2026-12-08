"""Claude Code stats for one period, read from the local logs (Dec 8 2026).

Reads only. Counts things, never keeps prompt text. Sources:
  <config>/projects/**/*.jsonl     every Claude Code session, one line per event
  <config>/history.jsonl           typed prompts, used for days the logs no longer cover
  <config>/stats-cache.json        daily token totals, if Claude Code wrote one
  <config>/settings.json           cleanupPeriodDays, to warn when old logs are gone
  %LOCALAPPDATA%/notch/tokens2.json   all-time token ledger kept by the notch (optional)
<config> is CLAUDE_CONFIG_DIR when set (comma separated for several), else ~/.claude.

Also reads a claude.ai data export (zip or conversations.json) for chat counts.
"""
from __future__ import annotations

import json
import os
import re
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path

GAP = 10                      # minutes, a longer pause ends a stretch of active time
WORDS_PER_NOVEL = 90_000
WORDS_PER_PAGE = 250

# API list prices per million tokens, input and output, same table as the notch
# (claude-api skill, Nov 2026). Cache write is 1.25x input, cache read 0.05x input.
PRICES = {"fable": (8.0, 40.0), "mythos": (8.0, 40.0), "opus": (4.0, 20.0),
          "sonnet": (2.0, 10.0), "haiku": (0.10, 0.50)}

WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
READ_TOOLS = {"Read", "Grep", "Glob", "WebFetch", "WebSearch", "LS"}
AGENT_TOOLS = {"Agent", "Task"}
SKIP_TAGS = ("<task-notification", "<local-command", "<bash-", "<system-reminder", "<browser_instruction",
             "<user-prompt-submit-hook", "<command-stdout", "Caveat:", "<artifact-", "<scheduled-task")

PLEASE = re.compile(r"\b(please|pls|plz)\b", re.I)
THANKS = re.compile(r"\b(thanks|thank you|thank u|thx|ty|cheers)\b", re.I)
RIGHT = re.compile(r"you(?:'|’)?re absolutely right", re.I)
COMMAND = re.compile(r"<command-name>/?([^<\s]+)</command-name>")
ARGS = re.compile(r"<command-args>(.*?)</command-args>", re.S)


def config_dirs() -> list[Path]:
    env = os.environ.get("CLAUDE_CONFIG_DIR", "").strip()
    if env:
        return [Path(p.strip()).expanduser() for p in env.split(",") if p.strip()]
    return [Path.home() / ".claude"]


def notch_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "notch"


def price(model: str | None, u: dict) -> float:
    m = (model or "").lower()
    inp, out = next((v for k, v in PRICES.items() if k in m), PRICES["opus"])
    return (int(u.get("input_tokens") or 0) * inp + int(u.get("output_tokens") or 0) * out
            + int(u.get("cache_creation_input_tokens") or 0) * inp * 1.25
            + int(u.get("cache_read_input_tokens") or 0) * inp * 0.05) / 1e6


def model_name(mid: str) -> str:
    """claude-opus-5-5 -> Opus 5.5, claude-haiku-4-5-20251001 -> Haiku 4.5"""
    parts = [p for p in re.sub(r"-\d{8}$", "", mid.lower()).split("-") if p and p != "claude"]
    words = [p for p in parts if not p.isdigit()]
    nums = [p for p in parts if p.isdigit()]
    if not words:
        return mid
    return " ".join(w.capitalize() for w in words) + (" " + ".".join(nums) if nums else "")


def tool_name(name: str) -> str:
    """mcp__claude_ai_Gmail__search_threads -> Gmail search threads"""
    if name.startswith("mcp__"):
        bits = name.split("__")
        server = re.sub(r"^claude[_-]ai[_-]", "", bits[1] if len(bits) > 1 else "").replace("_", " ")
        tool = bits[-1].replace("_", " ")
        return f"{server} {tool}".strip()
    return name


# built in commands, left out of the skills slide
BUILTIN = {"clear", "compact", "model", "exit", "quit", "resume", "continue", "config", "settings", "login",
           "logout", "help", "cost", "status", "reload-plugins", "plugin", "plugins", "mcp", "memory",
           "permissions", "hooks", "ide", "context", "usage", "doctor", "effort", "fast", "rewind", "add-dir",
           "agents", "theme", "vim", "terminal-setup", "export", "bug", "feedback", "release-notes", "upgrade",
           "statusline", "output-style", "privacy-settings", "todos", "install-github-app", "init", "stats",
           "keybindings", "rename", "branch", "fork", "remote-control", "sandbox", "extra-usage", "ultrareview"}


def skill_name(name: str) -> str:
    return "/" + name.split(":")[-1].lstrip("/")


def parse_ts(s, tz=None) -> datetime | None:
    try:
        if isinstance(s, (int, float)):
            dt = datetime.fromtimestamp(s / 1000 if s > 1e11 else s).astimezone()
        else:
            dt = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.astimezone()
        return dt.astimezone(tz) if tz else dt.astimezone()
    except (ValueError, OSError, OverflowError):
        return None


def text_of(content) -> tuple[str, bool]:
    """User message text and whether it holds only tool results."""
    if isinstance(content, str):
        return content, False
    if not isinstance(content, list):
        return "", True
    texts, tool_only = [], True
    for b in content:
        if not isinstance(b, dict):
            continue
        if b.get("type") == "text":
            texts.append(b.get("text") or "")
            tool_only = False
        elif b.get("type") != "tool_result":
            tool_only = False
    return "\n".join(texts), tool_only and not texts


def streak(days) -> int:
    best = run = 0
    prev = None
    for d in sorted(days):
        run = run + 1 if prev and d - prev == timedelta(days=1) else 1
        best, prev = max(best, run), d
    return best


def active_minutes(minutes) -> tuple[int, dict]:
    """Minutes with Claude from a set of event minutes. Gaps over GAP minutes are cut,
    and parallel sessions count once because all events share one timeline.
    Returns the total and minutes per local day (as epoch minute -> day by caller)."""
    total, per_start = 0, {}
    ms = sorted(minutes)
    for i, m in enumerate(ms):
        step = 1
        if i + 1 < len(ms) and ms[i + 1] - m <= GAP:
            step = ms[i + 1] - m
        total += step
        per_start[m] = step
    return total, per_start


def empty() -> dict:
    return {"prompts": 0, "words": 0, "sessions": 0, "days": {}, "hours": [0] * 24, "weekdays": [0] * 7,
            "active_minutes": 0, "day_minutes": {}, "first_prompt": None, "models": {}, "tools": {},
            "skills": {}, "subagents": 0, "reads": 0, "writes": 0, "tool_calls": 0,
            "receipts": {"please": 0, "thanks": 0, "right": 0, "interrupts": 0},
            "tokens": {"total": 0, "input": 0, "output": 0, "cache_write": 0, "cache_read": 0},
            "cost": 0.0, "token_days": {}, "token_source": "logs", "session_minutes": [],
            "streak": 0, "files": 0, "oldest_log": None, "cleanup_days": None, "from_history": 0}


def scan(start: date, end: date, dirs: list[Path] | None = None, notch: Path | None = None, tz=None) -> dict:
    """Claude Code stats for local days start <= day < end."""
    dirs = config_dirs() if dirs is None else dirs
    notch = notch_dir() if notch is None else notch
    s = empty()
    seen, msg_seen, usage_seen, tool_seen = set(), set(), set(), set()
    minutes, sess_minutes, sessions = set(), {}, set()
    cost_days: dict[str, float] = {}
    oldest = None
    t0 = datetime.combine(start, datetime.min.time()).timestamp() - 86400   # a day of slack for time zones

    for root in dirs:
        for f in sorted((root / "projects").rglob("*.jsonl")) if (root / "projects").is_dir() else []:
            try:
                st = f.stat()
                if st.st_mtime < t0:
                    oldest = min(oldest or date.max, date.fromtimestamp(st.st_mtime))
                    continue
                fh = open(f, "rb")
            except OSError:
                continue
            s["files"] += 1
            with fh:
                for raw in fh:
                    is_user = b'"type":"user"' in raw
                    if not is_user and b'"type":"assistant"' not in raw:
                        continue
                    try:
                        o = json.loads(raw)
                    except ValueError:
                        continue
                    kind = o.get("type")
                    if kind not in ("user", "assistant"):
                        continue
                    uid = o.get("uuid")
                    if uid:
                        if uid in seen:
                            continue
                        seen.add(uid)
                    dt = parse_ts(o.get("timestamp"), tz)
                    if not dt:
                        continue
                    day = dt.date()
                    oldest = min(oldest or date.max, day)
                    if not (start <= day < end):
                        continue
                    minute = int(dt.timestamp() // 60)
                    minutes.add(minute)
                    side = bool(o.get("isSidechain"))
                    sid = o.get("sessionId") or str(f)
                    if not side:
                        sess_minutes.setdefault(sid, set()).add(minute)
                    msg = o.get("message") if isinstance(o.get("message"), dict) else {}
                    if kind == "user":
                        if side or o.get("isMeta") or o.get("isCompactSummary"):
                            continue
                        _user(s, msg.get("content"), dt, sid, sessions)
                    else:
                        _assistant(s, o, msg, day, msg_seen, usage_seen, tool_seen, cost_days)

    _history(s, dirs, start, end, oldest, tz, minutes)
    total, steps = active_minutes(minutes)
    s["active_minutes"] = total
    for m, step in steps.items():
        k = datetime.fromtimestamp(m * 60, tz).date().isoformat()
        s["day_minutes"][k] = s["day_minutes"].get(k, 0) + step
    s["session_minutes"] = sorted(active_minutes(v)[0] for k, v in sess_minutes.items() if k in sessions)
    s["sessions"] = len(sessions) or len(sess_minutes)
    s["streak"] = streak(date.fromisoformat(k) for k in s["days"])
    s["oldest_log"] = oldest.isoformat() if oldest and oldest != date.max else None
    s["cleanup_days"] = cleanup_days(dirs)
    _token_fallbacks(s, dirs, notch, start, end, cost_days)
    return s


def _user(s, content, dt, sid, sessions):
    text, tool_only = text_of(content)
    if tool_only:
        return
    t = text.strip()
    if not t:
        if isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "image" for b in content):
            t = ""            # an image on its own still counts as a prompt
        else:
            return
    if t.startswith("[Request interrupted"):
        s["receipts"]["interrupts"] += 1
        return
    cmd = COMMAND.search(t)
    if cmd:
        if skill_name(cmd.group(1))[1:] in BUILTIN:      # /clear and friends are not prompts
            return
        _skill(s, cmd.group(1))
        a = ARGS.search(t)
        t = a.group(1).strip() if a else ""
    elif t.startswith(SKIP_TAGS):
        return
    words = len(t.split())
    s["prompts"] += 1
    s["words"] += words
    sessions.add(sid)
    k = dt.date().isoformat()
    s["days"][k] = s["days"].get(k, 0) + 1
    s["hours"][dt.hour] += 1
    s["weekdays"][dt.weekday()] += 1
    s["receipts"]["please"] += len(PLEASE.findall(t))
    s["receipts"]["thanks"] += len(THANKS.findall(t))
    if not s["first_prompt"] or dt.isoformat() < s["first_prompt"]["when"]:
        s["first_prompt"] = {"when": dt.isoformat(), "words": words}


def _skill(s, raw):
    name = skill_name(raw)
    if name[1:] not in BUILTIN:
        s["skills"][name] = s["skills"].get(name, 0) + 1


def _assistant(s, o, msg, day, msg_seen, usage_seen, tool_seen, cost_days):
    model = msg.get("model") or ""
    mid = msg.get("id")
    if model and not model.startswith("<") and mid and mid not in msg_seen:
        msg_seen.add(mid)
        name = model_name(model)
        s["models"][name] = s["models"].get(name, 0) + 1
    u = msg.get("usage")
    if isinstance(u, dict):
        key = f"{mid}:{o.get('requestId')}"
        if key not in usage_seen:
            usage_seen.add(key)
            parts = {"input": int(u.get("input_tokens") or 0), "output": int(u.get("output_tokens") or 0),
                     "cache_write": int(u.get("cache_creation_input_tokens") or 0),
                     "cache_read": int(u.get("cache_read_input_tokens") or 0)}
            n = sum(parts.values())
            for k, v in parts.items():
                s["tokens"][k] += v
            s["tokens"]["total"] += n
            k = day.isoformat()
            s["token_days"][k] = s["token_days"].get(k, 0) + n
            c = price(model, u)
            s["cost"] += c
            cost_days[k] = cost_days.get(k, 0.0) + c
    for b in msg.get("content") or []:
        if not isinstance(b, dict):
            continue
        if b.get("type") == "text" and not o.get("isSidechain"):
            s["receipts"]["right"] += len(RIGHT.findall(b.get("text") or ""))
        elif b.get("type") == "tool_use":
            bid = b.get("id")
            if bid in tool_seen:
                continue
            tool_seen.add(bid)
            raw = b.get("name") or "?"
            s["tool_calls"] += 1
            name = tool_name(raw)
            s["tools"][name] = s["tools"].get(name, 0) + 1
            if raw in WRITE_TOOLS:
                s["writes"] += 1
            elif raw in READ_TOOLS:
                s["reads"] += 1
            elif raw in AGENT_TOOLS:
                s["subagents"] += 1
            elif raw == "Skill":
                sk = (b.get("input") or {}).get("skill") or (b.get("input") or {}).get("command")
                if sk:
                    _skill(s, str(sk))


def _history(s, dirs, start, end, oldest, tz, minutes):
    """Typed prompts from history.jsonl, only for days before the oldest log left on disk."""
    cut = oldest if oldest and oldest != date.max else date.max
    for root in dirs:
        try:
            lines = (root / "history.jsonl").read_text("utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            try:
                o = json.loads(line)
            except ValueError:
                continue
            dt = parse_ts(o.get("timestamp"), tz) if isinstance(o, dict) else None
            if not dt or not (start <= dt.date() < end) or dt.date() >= cut:
                continue
            t = str(o.get("display") or "").strip()
            if t.startswith("/"):
                _skill(s, t.split()[0])
                t = t.split(None, 1)[1] if " " in t else ""
            s["prompts"] += 1
            s["from_history"] += 1
            s["words"] += len(t.split())
            k = dt.date().isoformat()
            s["days"][k] = s["days"].get(k, 0) + 1
            s["hours"][dt.hour] += 1
            s["weekdays"][dt.weekday()] += 1
            minutes.add(int(dt.timestamp() // 60))
            if not s["first_prompt"] or dt.isoformat() < s["first_prompt"]["when"]:
                s["first_prompt"] = {"when": dt.isoformat(), "words": len(t.split())}


def cleanup_days(dirs) -> int | None:
    for root in dirs:
        try:
            v = json.loads((root / "settings.json").read_text("utf-8")).get("cleanupPeriodDays")
            if v is not None:
                return int(v)
        except (OSError, ValueError, TypeError, AttributeError):
            pass
    return None


def _token_fallbacks(s, dirs, notch, start, end, cost_days):
    """Per day, keep the larger of the logs and any saved ledger, since old logs get deleted."""
    others: list[dict] = []
    for name in ("tokens2.json", "tokens.json"):
        try:
            days = json.loads((notch / name).read_text("utf-8")).get("days", {})
        except (OSError, ValueError, AttributeError):
            continue
        rows = {}
        for k, v in days.items():
            if isinstance(v, dict):
                rows[k] = (int(v.get("t") or 0), float(v.get("c") or 0))
            elif isinstance(v, (int, float)):
                rows[k] = (int(v), None)
        others.append(rows)
        break                                  # tokens2 has cost too, the old file is only a fallback
    for root in dirs:
        try:
            cache = json.loads((root / "stats-cache.json").read_text("utf-8"))
        except (OSError, ValueError):
            continue
        rows = {}
        for row in cache.get("dailyModelTokens", []) if isinstance(cache, dict) else []:
            if isinstance(row, dict) and row.get("date"):
                by = row.get("tokensByModel") or {}
                if isinstance(by, dict):
                    rows[str(row["date"])[:10]] = (int(sum(v for v in by.values() if isinstance(v, (int, float)))), None)
        if rows:
            others.append(rows)
    used = False
    for rows in others:
        for k, (t, c) in rows.items():
            try:
                d = date.fromisoformat(k)
            except ValueError:
                continue
            if not (start <= d < end) or t <= s["token_days"].get(k, 0):
                continue
            extra = t - s["token_days"].get(k, 0)
            s["tokens"]["total"] += extra
            s["token_days"][k] = t
            if c is not None:
                s["cost"] += c - cost_days.get(k, 0.0)
            else:                                  # no cost saved, price the extra like the period average
                avg = s["cost"] / max(1, s["tokens"]["total"] - extra)
                s["cost"] += extra * avg
            used = True
    if used:
        s["token_source"] = "ledger"


# ---------- claude.ai chat export ----------

def load_chat_export(path: Path) -> list:
    """conversations.json from a claude.ai export, as a zip or the bare file. Tolerant."""
    path = Path(path)
    try:
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as z:
                names = [n for n in z.namelist() if n.lower().endswith("conversations.json")]
                if not names:
                    return []
                data = json.loads(z.read(names[0]).decode("utf-8", errors="replace"))
        else:
            data = json.loads(path.read_text("utf-8", errors="replace"))
    except (OSError, ValueError, zipfile.BadZipFile):
        return []
    if isinstance(data, dict):
        data = data.get("conversations") or data.get("chats") or []
    return data if isinstance(data, list) else []


def chat_stats(convs: list, start: date, end: date, tz=None) -> dict:
    out = {"chats": 0, "messages": 0, "sent": 0, "days": set(), "words": 0}
    for c in convs:
        if not isinstance(c, dict):
            continue
        msgs = c.get("chat_messages") or c.get("messages") or []
        in_period = False
        for m in msgs if isinstance(msgs, list) else []:
            if not isinstance(m, dict):
                continue
            dt = parse_ts(m.get("created_at") or m.get("timestamp") or m.get("create_time"), tz)
            if not dt or not (start <= dt.date() < end):
                continue
            in_period = True
            out["messages"] += 1
            if str(m.get("sender") or m.get("role") or "").lower() in ("human", "user"):
                out["sent"] += 1
                out["days"].add(dt.date())
                txt = m.get("text")
                if not isinstance(txt, str):
                    txt = " ".join(b.get("text", "") for b in m.get("content") or [] if isinstance(b, dict))
                out["words"] += len(txt.split())
        if not in_period and not msgs:
            dt = parse_ts(c.get("created_at") or c.get("create_time"), tz)
            in_period = bool(dt and start <= dt.date() < end)
        if in_period:
            out["chats"] += 1
    out["days"] = len(out["days"])
    return out


# ---------- derived ----------

HOUR_LABELS = [(range(0, 5), "Night Owl"), (range(5, 9), "Early Bird"), (range(9, 12), "Morning Builder"),
               (range(12, 17), "Afternoon Grinder"), (range(17, 21), "Evening Shipper"), (range(21, 24), "Night Owl")]


def peak_label(hour: int) -> str:
    return next(lbl for r, lbl in HOUR_LABELS if hour in r)


def personality(s: dict) -> dict:
    """Four traits, one letter each, like a type code."""
    rw = s["reads"] + s["writes"]
    builder = rw > 0 and s["writes"] / rw >= 0.25
    per100 = s["subagents"] / max(1, s["prompts"]) * 100
    delegator = per100 >= 4
    late = sum(s["hours"][h] for h in list(range(18, 24)) + list(range(0, 4)))
    early = sum(s["hours"][h] for h in range(4, 12))
    owl = late >= early
    sm = s["session_minutes"]
    median = round(sum(sm) / len(sm)) if sm else 0      # mean, many tiny sessions drag a true median down
    marathon = median >= 25
    code = ("B" if builder else "R") + ("D" if delegator else "S") + ("O" if owl else "L") + ("M" if marathon else "Q")
    adj = ("Midnight" if marathon else "Night Shift") if owl else ("Sunrise" if marathon else "Early")
    noun = {("B", "D"): "Architect", ("B", "S"): "Craftsperson", ("R", "D"): "Conductor",
            ("R", "S"): "Scholar"}[(code[0], code[1])]
    return {
        "code": code, "name": f"The {adj} {noun}",
        "traits": [
            ("B", "Builder", "You write more than you read.") if builder else
            ("R", "Reader", "You read and research before you touch a file."),
            ("D", "Delegator", f"{s['subagents']} helper agents sent out.") if delegator else
            ("S", "Solo", "You keep the work in one chat."),
            ("O", "Night Owl", "Most prompts after 6 pm.") if owl else
            ("L", "Lark", "Most prompts before noon."),
            ("M", "Marathoner", f"Sessions average {median} minutes.") if marathon else
            ("Q", "Sprinter", f"Sessions average a quick {median} minutes."),
        ],
    }
