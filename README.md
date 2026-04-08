# InkNote for Linux

Markdown note-taking app for Linux phones (Phosh/GTK4). Port of the Android InkNote app.

## Features

- Markdown notes with live wikilinks (`[[links]]`) and `#tags`
- Full-text search
- ABCDE task planner (Brian Tracy's "Eat That Frog")
- Daily notes and templates (daily plan, journal, weekly review, brain dump)
- AI chat — ask questions about your notes (Claude API)
- Adaptive UI for mobile (libadwaita)

Notes are plain `.md` files in `~/Documents/InkNote/` — compatible with the Android version.

## Install

```bash
pip install -e .
```

## Run

```bash
inknote
# or: python -m inknote
```

## Requirements

- Python 3.11+
- GTK4 + libadwaita (system packages)
- httpx (`pip install httpx`)

## AI Chat

Set your Anthropic API key in Settings, or:

```bash
export ANTHROPIC_API_KEY=sk-ant-...
```
