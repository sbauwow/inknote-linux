"""Anthropic Claude API client for RAG-powered note queries."""

from __future__ import annotations

import json
import os
from pathlib import Path

import httpx

_CONFIG_DIR = Path.home() / ".config" / "inknote"
_KEY_FILE = _CONFIG_DIR / "api_key"

SYSTEM_PROMPT = """You are InkNote AI, a helpful assistant embedded in a markdown wiki note-taking app.
You have access to the user's notes as context below. Answer questions using this knowledge.
Be concise and direct. When referencing a note, mention its title.
If you don't know something from the notes, say so honestly.

--- USER'S NOTES ---
{context}"""


def get_api_key() -> str:
    key = os.environ.get("ANTHROPIC_API_KEY", "")
    if key:
        return key
    if _KEY_FILE.exists():
        return _KEY_FILE.read_text().strip()
    return ""


def set_api_key(key: str) -> None:
    _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    _KEY_FILE.write_text(key)
    _KEY_FILE.chmod(0o600)


def has_api_key() -> bool:
    return bool(get_api_key())


def ask(question: str, note_context: str) -> str:
    api_key = get_api_key()
    if not api_key:
        return "No API key configured. Set it in Settings."

    body = {
        "model": "claude-haiku-4-5-20251001",
        "max_tokens": 1024,
        "system": SYSTEM_PROMPT.format(context=note_context),
        "messages": [{"role": "user", "content": question}],
    }

    try:
        resp = httpx.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json=body,
            timeout=60,
        )
        if resp.status_code != 200:
            return f"API error {resp.status_code}: {resp.text[:200]}"

        data = resp.json()
        return "".join(
            block["text"] for block in data.get("content", []) if block.get("type") == "text"
        )
    except Exception as e:
        return f"Error: {e}"
