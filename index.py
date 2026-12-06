"""Vercel entrypoint.

Vercel loads this module and routes every request to `application`
(memdial.app's WSGI callable). The deployment filesystem is read-only
apart from /tmp, so on Vercel the bundled store is copied to /tmp once and
MEMORY_DIAL_DB points there: reads and demo writes then work, with the
copy living as long as the function instance does.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

if os.environ.get("VERCEL") and not os.environ.get("MEMORY_DIAL_DB"):
    _source = Path(__file__).resolve().parent / "data" / "memory-dial.rl"
    _target = Path("/tmp/memory-dial.rl")
    if not _target.exists():
        shutil.copyfile(_source, _target)
    os.environ["MEMORY_DIAL_DB"] = str(_target)

from memdial.app import application  # noqa: E402

app = application

__all__ = ["app", "application"]
