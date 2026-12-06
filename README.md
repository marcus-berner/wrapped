# Wrapped

My month, Spotify Wrapped style, made from my own notes.

I run my week out of a folder of Markdown notes: daily logs, a task list, meeting notes and an index of every AI chat. That's a lot of signal sitting in plain text. Wrapped reads one month of it and turns it into a full-screen page you scroll one card at a time.

![Cover](docs/cover.png)

## What it shows

- Tasks finished, and which area got the most
- AI chats and messages, plus the busiest day
- Tokens used, from my [notch](https://github.com/marcus-berner/notch) token tracker
- Meetings written up, days logged, journal streak
- Laptop hours per area, from the notch week tracker
- A last card with the whole month in one view, ready to screenshot

![Chats](docs/chats.png)
![Summary](docs/summary.png)

*Screenshots use made-up data.*

## Safe to share by design

The page shows counts and area names only. No people, no note text, no titles. Journal entries are counted by file name and never opened. The script only reads, it never writes to the notes.

## How it's built

One Python file, standard library only, no install needed. It parses the notes with a few regexes (task checkboxes under area headings, `- date [[link|title]], N messages` lines in the chat index, the Log section of each daily note) and writes a single self-contained HTML page with inline CSS. Cards use CSS scroll snapping, so it feels like stories on a phone.

## Run it

```
python wrapped.py            last month
python wrapped.py 2026-11    a given month
python wrapped.py --png      also save the last card as a 1080x1350 PNG to post
```

The page lands in `out/<month>.html`. The PNG is drawn by headless Edge, so nothing opens on screen. Set `NOTES_DIR` to point it at your own notes folder. The folder layout it expects is in the docstring at the top of `wrapped.py`.

## Tests

```
pip install pytest
python -m pytest tests
```

The tests build a fake notes folder and check the counts, the empty-month case, and that no note text or titles leak into the page.

## Built with Claude Code

I came up with the idea and the card design, and built it with Claude Code in one evening.
