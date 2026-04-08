"""File-based note storage — markdown notes in ~/Documents/InkNote/."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

WIKILINK_RE = re.compile(r"\[\[([^\]]+)]]")
TAG_RE = re.compile(r"(?:^|\s)#([a-zA-Z][a-zA-Z0-9_/-]*)")
UNSAFE_RE = re.compile(r'[/\\:*?"<>|]')


@dataclass
class NoteMeta:
    path: Path
    title: str
    preview: str
    modified: float
    tags: list[str] = field(default_factory=list)
    link_count: int = 0


def _notes_dir() -> Path:
    d = Path.home() / "Documents" / "InkNote"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _sanitize(name: str) -> str:
    return UNSAFE_RE.sub("_", name)[:100]


def _extract_title(filename: str, content: str) -> str:
    for line in content.splitlines():
        if line.startswith("# "):
            return line.removeprefix("# ").strip()
    return filename


def _extract_preview(content: str) -> str:
    for line in content.splitlines():
        if line.strip() and not line.startswith("#"):
            return line.strip()[:120]
    return ""


def extract_tags(content: str) -> list[str]:
    return list(dict.fromkeys(TAG_RE.findall(content)))


def extract_wikilinks(content: str) -> list[str]:
    return list(dict.fromkeys(m.group(1) for m in WIKILINK_RE.finditer(content)))


def _build_meta(path: Path) -> NoteMeta:
    content = path.read_text(errors="replace")
    return NoteMeta(
        path=path,
        title=_extract_title(path.stem, content),
        preview=_extract_preview(content),
        modified=path.stat().st_mtime,
        tags=extract_tags(content),
        link_count=len(WIKILINK_RE.findall(content)),
    )


def list_notes() -> list[NoteMeta]:
    d = _notes_dir()
    notes = [_build_meta(f) for f in d.glob("*.md")]
    return sorted(notes, key=lambda n: n.modified, reverse=True)


def search(query: str) -> list[NoteMeta]:
    if not query.strip():
        return list_notes()
    q = query.lower()
    results = []
    for note in list_notes():
        if q in note.title.lower() or q in note.path.read_text(errors="replace").lower():
            results.append(note)
    return results


def find_by_tag(tag: str) -> list[NoteMeta]:
    return [n for n in list_notes() if tag in n.tags]


def all_tags() -> dict[str, int]:
    counts: dict[str, int] = {}
    for note in list_notes():
        for tag in note.tags:
            counts[tag] = counts.get(tag, 0) + 1
    return dict(sorted(counts.items()))


def read_note(path: Path) -> tuple[str, str]:
    return path.stem, path.read_text(errors="replace")


def save_note(title: str, body: str, existing: Path | None = None) -> Path:
    if existing and existing.stem != title:
        existing.unlink(missing_ok=True)
    safe = _sanitize(title or "Untitled")
    path = _notes_dir() / f"{safe}.md"
    path.write_text(body)
    return path


def delete_note(path: Path) -> None:
    path.unlink(missing_ok=True)


def get_backlinks(title: str) -> list[NoteMeta]:
    target = title.lower()
    results = []
    for f in _notes_dir().glob("*.md"):
        if f.stem.lower() == target:
            continue
        content = f.read_text(errors="replace")
        if any(m.group(1).lower() == target for m in WIKILINK_RE.finditer(content)):
            results.append(_build_meta(f))
    return sorted(results, key=lambda n: n.modified, reverse=True)


def resolve_wikilink(target: str) -> Path | None:
    path = _notes_dir() / f"{_sanitize(target)}.md"
    return path if path.exists() else None


def create_from_wikilink(target: str) -> Path:
    return save_note(target, f"# {target}\n\n")


def daily_note() -> Path:
    today = datetime.now().strftime("%Y-%m-%d")
    path = _notes_dir() / f"{today}.md"
    if not path.exists():
        day_str = datetime.now().strftime("%A, %B %-d, %Y")
        path.write_text(f"# {day_str}\n\n")
    return path


def gather_context(query: str, max_notes: int = 5) -> str:
    q = query.lower()
    scored = []
    for note in list_notes():
        content = note.path.read_text(errors="replace")
        lower = content.lower()
        title_match = 10 if q in note.title.lower() else 0
        word_hits = sum(1 for w in q.split() if w in lower)
        score = title_match + word_hits
        if score > 0:
            scored.append((note, content, score))
    scored.sort(key=lambda x: x[2], reverse=True)

    if not scored:
        notes = list_notes()[:max_notes]
        return "\n\n---\n\n".join(
            f"## {n.title}\n{n.path.read_text(errors='replace')[:500]}" for n in notes
        )

    return "\n\n---\n\n".join(
        f"## {n.title}\n{c[:1000]}" for n, c, _ in scored[:max_notes]
    )


def format_date(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp).strftime("%b %-d, %Y  %H:%M")
