# Wrapped

Your Claude Code month or year, Spotify Wrapped style.

Wrapped reads the logs Claude Code already keeps on your computer and turns a month or a whole year into a full-screen story you tap through, like stories on a phone. It ends with a share card you can post. Counts only, your prompts never leave the logs.

![Cover](docs/cover.png)

## Quick start

You need Python 3.10 or newer. Nothing to install, it is standard library only.

```
git clone https://github.com/marcus-berner/wrapped
cd wrapped
python wrapped.py 2026 --png
```

Then open `out/2026.html` in your browser.

```
python wrapped.py                last full month
python wrapped.py 2026-11        a given month
python wrapped.py 2026           a whole year
python wrapped.py 2026 --png     also save the share cards as PNG
```

### Install it as a Claude Code skill

Clone it into your skills folder, then type `/wrapped` in Claude Code.

macOS or Linux

```
git clone https://github.com/marcus-berner/wrapped ~/.claude/skills/wrapped
```

Windows (PowerShell)

```
git clone https://github.com/marcus-berner/wrapped "$HOME\.claude\skills\wrapped"
```

## The slides

Slides with no data are skipped.

1. Cover
2. Your first prompt of the period, the date, the time and how many words. Never the text.
3. Days active, as a calendar (twelve small ones for a year), with your longest streak
4. A quiz, guess how many hours you spent with Claude
5. Hours with Claude. Pauses over 10 minutes are cut and sessions running side by side count once.
6. Prompts and words, drawn as a shelf of books
7. Your Claude clock, prompts per hour of the day, with a label like Night Owl, Early Bird, Morning Builder, Afternoon Grinder or Evening Shipper
8. Your biggest day
9. Your model of choice
10. Claude's toolbox, the tools it reached for most
11. Your most used skills and slash commands
12. The receipts, how often you said please and thanks, how often Claude said "You're absolutely right", and how often you hit stop
13. Tokens, and what they would cost at API list prices. An estimate, not what you paid.
14. Claude app chats, if you pass your claude.ai export
15. Notes slides, if you point it at a notes folder
16. Your Claude personality, a four letter type
17. The card, in four color themes

![Clock](docs/clock.png)
![Receipts](docs/receipts.png)
![Personality](docs/personality.png)

### Your Claude personality

Four traits, one letter each.

- **B**uilder or **R**eader, do you write files more or read and research more
- **D**elegator or **S**olo, how often you send out helper agents
- Night **O**wl or **L**ark, most prompts after 6 pm or before noon
- **M**arathoner or **Q**uick sprinter, how long your sessions run

## Share cards

`--png` saves two cards next to the page, drawn by headless Edge or Chrome so nothing opens on screen.

- `out/<period>.png`, 1080x1350, for LinkedIn and Instagram posts
- `out/<period>-story.png`, 1080x1920, for stories

Pick the color with `--theme violet`, `green`, `sunset` or `ocean`. The last slide of the page has the same four colors to try.

<img src="docs/share-card.png" width="45%"> <img src="docs/story-card.png" width="34%">

*Screenshots use made-up data from `--demo`.*

## Options

```
--name NAME     name on the cover and card, else the first word of your git user.name
--chat PATH     your claude.ai data export (the zip, or conversations.json inside it) for app chat counts
--notes PATH    a notes folder for the notes slides, see below
--theme NAME    card color for the PNGs
--demo          made-up numbers, handy for screenshots
--no-claude     leave out the Claude Code slides
--out DIR       where the files go, default out/
```

To get your claude.ai export, go to Settings, Privacy, Export data. The reader is forgiving, it skips anything it does not understand.

## Where the numbers come from

- `~/.claude/projects/**/*.jsonl`, one file per Claude Code session
- `~/.claude/history.jsonl`, for days whose session logs are already gone
- `~/.claude/stats-cache.json` and a saved token ledger, if you have them, so tokens for old days still count
- `CLAUDE_CONFIG_DIR` is honored when you keep Claude Code's folder somewhere else

## Keep a full year of logs

Claude Code clears session logs after 30 days by default, so a year-end Wrapped only sees the last month. Add this to `~/.claude/settings.json` now and December will thank you.

```
{
  "cleanupPeriodDays": 365
}
```

Wrapped warns you on the last slide when part of the period is missing.

## The notes slides

I run my week out of a folder of Markdown notes, so the first version of Wrapped counted those. They are still here as extra slides when you pass `--notes PATH` or set `NOTES_DIR`. It counts ticked tasks in monthly task archives, chats in a chat index, daily notes with a Log section, meeting notes and journal days by file name. The layout it expects is in the docstring at the top of `wrapped.py`. No folder, no notes slides.

## Safe to share by design

- The page never holds prompt text, file names or project names. The first prompt slide shows only its date, time and word count.
- The share cards hold counts only.
- Everything stays on your computer. The script reads the logs and writes one HTML file and two PNGs, nothing else.

## How it's built

Plain Python, standard library only. `claude_stats.py` streams the session logs, skips any line that is not a prompt or a reply before parsing it, and dedupes by message id so resumed sessions do not count twice. `story.py` writes one self-contained HTML file with the CSS, the slides and a small script inline, so it works offline. Tap the right side or press the right arrow to go on, the left side or left arrow to go back, hold or press Space to pause, R to replay.

## Tests

```
pip install pytest
python -m pytest tests
```

The tests build fake Claude logs and a fake notes folder, then check the counts, the dedupe, the gap rule for active time, the token ledger fallback, the chat export reader, and that no prompt text ends up in the page.

## Built with Claude Code

I came up with the idea and the design and built it with Claude Code. The slide ideas were inspired by [claude-wrapped](https://github.com/nateherkai/claude-wrapped).
