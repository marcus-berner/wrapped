# Wrapped

A month of the Brain as a Spotify Wrapped style page. Built Dec 6 2026.

## Run it
- `python -I wrapped.py` makes last month's page
- `python -I wrapped.py 2026-11` makes a given month
- Add `--png` to also save the last card as `out/<month>.png`, 1080x1350, ready to post on LinkedIn. Drawn by Edge in the background, nothing opens.
- The page lands in `out/<month>.html`. Double click it, scroll one card at a time.

## What it counts
- Tasks done, from `01 Brain/Archive/Tasks Archive <month>.md`, by area heading
- Claude chats and messages, from `01 Brain/Transcripts/Index.md` (journal chats left out)
- Days logged and Log lines, from the daily notes
- Meetings, from `01 Brain/Meetings`
- Journal days and longest streak, from the file names in `05 Personal/Journal/Entries` only. The entries are never opened.
- Tokens, from the notch (`%LOCALAPPDATA%\notch\tokens.json`)
- Laptop hours, from the notch week tracker (from Dec 2026 on)

## Safe to share
The page shows counts and area names only. No people, no note text, no titles. It only reads, it never writes to the Brain.

## Tests
`..\notch\.venv\Scripts\python -m pytest tests` runs it against a made-up Brain.
