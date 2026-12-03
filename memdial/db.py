"""Paths and connection helpers for the Memory Dial store."""

from __future__ import annotations

import os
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


def store_path() -> Path:
    """The store to open. MEMORY_DIAL_DB lets tests use a throwaway copy."""
    return Path(os.environ.get("MEMORY_DIAL_DB", STORE))


def connect(path: Path | str | None = None, *, read_only: bool = False):
    """Open the store. Callers own the connection and must close it."""
    return relate.connect(str(path or store_path()), read_only=read_only)
