"""Brian Tracy ABCDE task system — parse tasks from markdown notes."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from . import note_store

TASK_RE = re.compile(r"^(\s*)-\s+\[([ xX])]\s*(.+)$")
PRIORITY_RE = re.compile(r"^\(([A-E])\)\s*(.+)$")
FROG_RE = re.compile(r"^\[!]\s*(.+)$")


@dataclass
class TracyTask:
    text: str
    priority: str  # A-E
    done: bool
    is_frog: bool
    source_file: Path
    line_index: int


def parse_tasks(path: Path) -> list[TracyTask]:
    lines = path.read_text(errors="replace").splitlines()
    tasks = []
    for idx, line in enumerate(lines):
        m = TASK_RE.match(line)
        if not m:
            continue
        done = m.group(2).lower() == "x"
        content = m.group(3).strip()

        is_frog = False
        fm = FROG_RE.match(content)
        if fm:
            is_frog = True
            content = fm.group(1).strip()

        priority = "C"
        pm = PRIORITY_RE.match(content)
        if pm:
            priority = pm.group(1)
            content = pm.group(2).strip()

        tasks.append(TracyTask(content, priority, done, is_frog, path, idx))
    return tasks


def all_tasks() -> list[TracyTask]:
    d = note_store._notes_dir()
    return [t for f in d.glob("*.md") for t in parse_tasks(f)]


def tasks_by_priority() -> dict[str, list[TracyTask]]:
    undone = [t for t in all_tasks() if not t.done]
    return {p: [t for t in undone if t.priority == p] for p in "ABCDE"}


def todays_frog() -> TracyTask | None:
    undone = [t for t in all_tasks() if not t.done]
    return next((t for t in undone if t.is_frog), None) or next(
        (t for t in undone if t.priority == "A"), None
    )


def toggle_task(task: TracyTask) -> None:
    lines = task.source_file.read_text(errors="replace").splitlines()
    if task.line_index >= len(lines):
        return
    line = lines[task.line_index]
    if task.done:
        line = line.replace("[x]", "[ ]", 1).replace("[X]", "[ ]", 1)
    else:
        line = line.replace("[ ]", "[x]", 1)
    lines[task.line_index] = line
    task.source_file.write_text("\n".join(lines))


# ── Templates ────────────────────────────────────────────────────────────

def daily_plan_template() -> str:
    today = datetime.now().strftime("%A, %B %-d, %Y")
    return f"""# Daily Plan: {today}

## Eat That Frog
> Do your hardest, most important task FIRST before anything else.

- [ ] [!] (A) _Your frog here_

## ABCDE Priorities

### A — Must Do (serious consequences if not done)
- [ ] (A)
- [ ] (A)
- [ ] (A)

### B — Should Do (mild consequences)
- [ ] (B)
- [ ] (B)

### C — Nice to Do (no consequences)
- [ ] (C)
- [ ] (C)

### D — Delegate
- [ ] (D)

### E — Eliminate
- [ ] (E)

## Time Blocks
| Time | Block | Task |
|------|-------|------|
| 06:00-08:00 | Deep Work | Frog / A-tasks |
| 08:00-10:00 | Focus | A-tasks |
| 10:00-12:00 | Productive | B-tasks |
| 13:00-15:00 | Meetings | Calls / Collab |
| 15:00-17:00 | Admin | C-tasks / Email |

## Evening Review
- What did I accomplish today?
- What is my frog for tomorrow?
- Top 3 priorities for tomorrow:
  1.
  2.
  3.

#daily #plan
"""


def weekly_review_template() -> str:
    end = datetime.now()
    start = end - timedelta(days=6)
    return f"""# Weekly Review: {start:%Y-%m-%d} to {end:%Y-%m-%d}

## Wins This Week
-
-
-

## Incomplete / Carried Over
-
-

## Next Week's Top 3 Priorities
1.
2.
3.

## Next Week's Frog (Monday)
- [ ] [!] (A)

#weekly #review
"""


def journal_template() -> str:
    today = datetime.now().strftime("%A, %B %-d, %Y")
    return f"""# Journal: {today}

## Morning
**What am I grateful for today?**
1.
2.
3.

**My #1 priority today (the frog):**


## Evening
**3 wins today:**
1.
2.
3.

**What did I learn today?**


**Tomorrow's frog:**
- [ ] [!] (A)

#journal #daily
"""


def brain_dump_template() -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    return f"""# Brain Dump — {now}

> Get everything out of your head. Don't filter, don't organize. Just write.

## What's on my mind?


## Ideas


## Things I'm putting off


---

## Process (do this after dumping)
- [ ] Move actionable items to Daily Plan
- [ ] Star ideas worth exploring
- [ ] Let go of the rest

#braindump
"""


TEMPLATES = {
    "Daily Plan": daily_plan_template,
    "Weekly Review": weekly_review_template,
    "Journal": journal_template,
    "Brain Dump": brain_dump_template,
}
