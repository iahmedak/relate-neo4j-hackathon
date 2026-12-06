"""Paths and connection helpers for the Memory Dial store."""

from __future__ import annotations

import os
import time
from pathlib import Path

import relate

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
STORE = DATA_DIR / "memory-dial.rl"
FIXTURE_DIR = ROOT / "fixture"
SESSIONS = FIXTURE_DIR / "sessions.jsonl"
BUNDLE = FIXTURE_DIR / "sample_repo.bundle"
SAMPLE_REPO = FIXTURE_DIR / ".work" / "sample-repo"
UI_DIR = ROOT / "ui"
QUERY_DIR = ROOT / "queries"

OPEN_RETRIES = 20
OPEN_DELAY = 0.05


def store_path() -> Path:
    """The store to open. MEMORY_DIAL_DB lets tests use a throwaway copy."""
    return Path(os.environ.get("MEMORY_DIAL_DB", STORE))


def connect(path: Path | str | None = None, *, read_only: bool = False):
    """Open the store. Callers own the connection and must close it.

    A writer's short transaction can hold the file lock, so a read-only open
    retries briefly instead of failing the request.
    """
    target = str(path or store_path())
    attempts = OPEN_RETRIES if read_only else 1
    for attempt in range(attempts):
        try:
            return relate.connect(target, read_only=read_only)
        except relate.OperationalError as exc:
            if attempt == attempts - 1 or "locked" not in str(exc).lower():
                raise
            time.sleep(OPEN_DELAY)
