"""Made-up numbers for screenshots (--demo). Nothing here comes from real logs."""
from __future__ import annotations

from datetime import date, datetime, timedelta

import claude_stats
import story

# a gentle evening-heavy day shape, one number per hour
SHAPE = [14, 6, 2, 0, 0, 0, 1, 4, 10, 22, 34, 41, 38, 45, 52, 49, 44, 40, 37, 58, 71, 66, 48, 29]


def build(p: dict, theme: str = "violet") -> dict:
    start, end = p["start"], p["end"]
    n = (end - start).days
    days, mins, toks = {}, {}, {}
    for i in range(n):
        d = start + timedelta(days=i)
        if (i * 7) % 10 in (3, 6) and i % 9:          # a few days off
            continue
        v = 18 + (i * 37) % 61
        days[d.isoformat()] = v
        mins[d.isoformat()] = 90 + (i * 53) % 240
        toks[d.isoformat()] = 9_000_000 + (i * 7_919_000) % 60_000_000
    prompts = sum(days.values())
    total = sum(SHAPE)
    hours = [round(prompts * h / total) for h in SHAPE]
    words = prompts * 41
    tok = sum(toks.values())
    first = datetime.combine(start, datetime.min.time()) + timedelta(hours=9, minutes=14)
    c = claude_stats.empty()
    c.update({
        "prompts": prompts, "words": words, "sessions": max(1, prompts // 9), "days": days, "hours": hours,
        "active_minutes": sum(mins.values()), "day_minutes": mins,
        "first_prompt": {"when": first.astimezone().isoformat(), "words": 12},
        "models": {"Opus 5.5": prompts * 3, "Sonnet 5.5": prompts * 2, "Haiku 5.5": prompts // 3},
        "tools": {"Bash": prompts * 2, "Read": prompts * 2 - 140, "Edit": prompts + 210, "Grep": prompts // 2,
                  "Write": prompts // 4, "WebSearch": prompts // 7},
        "skills": {"/review": 64, "/deploy": 41, "/standup": 33, "/notes": 21, "/test": 17, "/explain": 9},
        "subagents": prompts // 18, "reads": prompts * 3, "writes": prompts * 2 // 3 + 400,
        "receipts": {"please": prompts // 6, "thanks": prompts // 9, "right": 7, "interrupts": 23},
        "tokens": {"total": tok, "input": tok // 900, "output": tok // 160, "cache_write": tok // 30,
                   "cache_read": tok - tok // 900 - tok // 160 - tok // 30},
        "cost": tok / 1e6 * 0.34, "token_days": toks, "session_minutes": [12, 18, 25, 31, 44, 52, 70],
    })
    c["tool_calls"] = sum(c["tools"].values())
    c["streak"] = claude_stats.streak(date.fromisoformat(k) for k in days)
    notes = {"key": p["key"], "name": p["label"], "tasks": 46, "tasks_by_area": {"work": 21, "school": 14, "life": 11},
             "chats": 0, "messages": 0, "chat_day": None, "days_logged": len(days), "log_lines": len(days) * 4,
             "month_len": p["span"], "meetings": 17, "journal": 19, "journal_streak": 8, "tokens": 0,
             "token_day": None, "laptop_hours": 0, "areas": {}, "ranked": [], "top": "other"}
    labels = {"work": "Work", "school": "School", "life": "Life", "other": "Other"}
    chat = {"chats": 38, "messages": 412, "sent": 206, "days": 21, "words": 7_900}
    if p["kind"] == "year":
        notes.update(tasks=512, meetings=164, journal=201, journal_streak=34)
        notes["tasks_by_area"] = {"work": 231, "school": 160, "life": 121}
        chat.update(chats=402, messages=4_380, sent=2_190, days=233)
    return {"name": "Alex", "label": p["label"], "kind": p["kind"], "key": p["key"], "start": start, "end": end,
            "span": p["span"], "lead": "Your Claude Code story and your notes. Tap through.", "claude": c,
            "persona": claude_stats.personality(c), "notes": notes, "chat": chat,
            "theme": theme if theme in story.THEMES else "violet", "warn": "", "labels": labels,
            "colors": {"work": story.PALETTE[0], "school": story.PALETTE[3], "life": story.PALETTE[6]}}
