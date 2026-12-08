---
name: wrapped
description: Make a Spotify Wrapped style story of the user's Claude Code use for a month or a year, plus share cards as PNG. Use when the user types /wrapped or asks for their Claude Code wrapped, year in review or month in review.
---

# Wrapped

Builds a tap-through story page from the local Claude Code logs, counts only, no prompt text.

## Steps

1. Work out the period from the user's words. A month is `2026-11`, a year is `2026`. No period means last full month.
2. Run the script that sits next to this SKILL.md (Python 3.10 or newer, standard library only):

   ```
   python "<this skill folder>/wrapped.py" <period> --png
   ```

   Useful extras, only when the user asks for them:
   - `--name "Sam"` name on the cover and card (default is the first word of git user.name)
   - `--chat <path to claude.ai export zip>` adds Claude app chat counts
   - `--notes <folder>` adds the notes slides, for a notes folder in the layout the README shows
   - `--theme green` card color, one of violet, green, sunset, ocean
   - `--demo` made-up numbers, nothing real
3. The script prints the HTML path and the two PNG paths. Open the HTML for the user in their browser
   (`start "" <file>` on Windows, `open <file>` on macOS). Do not paste numbers from it into chat unless asked.
4. If the script prints a note about missing logs, pass on the tip: Claude Code clears logs after 30 days
   unless `"cleanupPeriodDays": 365` is set in `~/.claude/settings.json`.

The PNGs need Edge or Chrome installed. Without one the page still works, the user can screenshot the last slide.
