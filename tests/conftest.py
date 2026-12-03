"""Shared pytest fixtures.

The committed store is the reference. Tests copy it to a temporary file so a
test can reset, toggle or supersede without touching data/memory-dial.rl.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from memdial import db as paths  # noqa: E402


@pytest.fixture()
def store(tmp_path, monkeypatch):
    target = tmp_path / "memory-dial.rl"
    shutil.copy2(paths.STORE, target)
    monkeypatch.setenv("MEMORY_DIAL_DB", str(target))
    return target


@pytest.fixture()
def conn(store):
    connection = paths.connect(store)
    try:
        yield connection
    finally:
        connection.close()
