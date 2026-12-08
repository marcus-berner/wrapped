# Wrapped

A month or a year of Claude Code and the Brain as a Spotify Wrapped style story. Built Dec 6 2026, made a tap-through story with Claude Code stats Dec 8 2026.

## Run it
- `python -I wrapped.py` makes last month's story
- `python -I wrapped.py 2026-11` makes a given month, `python -I wrapped.py 2026` makes the year
- Add `--png` to also save two share cards, `out/<period>.png` (1080x1350, LinkedIn) and `out/<period>-story.png` (1080x1920, phone stories). Drawn by Edge in the background, nothing opens.
- The page lands in `out/<period>.html`. Double click it. Tap right or press the right arrow to go on, left to go back, hold or Space to pause, R to replay.
- `--demo` makes `out/demo-<period>.html` with made-up numbers, for README screenshots.
- Other flags, `--notes PATH`, `--name NAME`, `--chat <claude.ai export zip>`, `--theme violet|green|sunset|ocean`, `--no-claude`, `--out DIR`.

## Files
- `wrapped.py` the command, periods and the notes folder counts
- `claude_stats.py` the Claude Code counts from `~/.claude/projects/**/*.jsonl`, history.jsonl, stats-cache.json and the notch token ledger, plus the claude.ai export reader
- `story.py` the story page, slides and share cards, one self-contained HTML file
- `demo.py` made-up numbers
- `SKILL.md` lets friends install it as a `/wrapped` skill

## Slides
Cover, first prompt (date, time, word count only), days active calendar and streak, guess the hours quiz, hours with Claude (pauses over 10 minutes cut, parallel sessions once), prompts and words as a shelf of books, Claude clock with peak hour label, biggest day, top model, toolbox, top skills and commands, receipts (please, thanks, "You're absolutely right", stops), tokens and API value, Claude app chats (with `--chat`), the notes slides (tasks, chat index, meetings, days logged, journal, laptop hours, top area), personality type, and the card. Slides with no data are skipped.

## What the notes slides count
- Tasks done, from `01 Brain/Archive/Tasks Archive <month>.md`, by area heading
- Claude chats and messages, from `01 Brain/Transcripts/Index.md` (journal chats left out)
- Days logged and Log lines, from the daily notes
- Meetings, from `01 Brain/Meetings`
- Journal days and longest streak, from the file names in `05 Personal/Journal/Entries` only. The entries are never opened.
- Laptop hours, from the notch week tracker (from Dec 2026 on)

Tokens come from the Claude Code logs. For days whose logs are gone the notch ledger (`%LOCALAPPDATA%\notch\tokens2.json`) fills in, since it keeps all-time totals.

## Safe to share
The page shows counts, area names, tool names and skill names. No prompt text, no people, no note text, no titles. The share cards show counts only. It only reads, it never writes to the Brain.

## Tests
`..\notch\.venv\Scripts\python -m pytest tests` runs it against a made-up Brain and made-up Claude logs.
