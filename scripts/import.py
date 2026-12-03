#!/usr/bin/env python3
"""Step 1: import sessions, checkpoints and real git commits into Relate.

Run on an empty store (scripts/build_store.py does this for you):

    python scripts/import.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from memdial import db as paths  # noqa: E402
from memdial import import_fixture  # noqa: E402


def main() -> int:
    paths.DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = paths.connect()
    try:
        existing = conn.execute("MATCH (s:Session) RETURN count(s) AS n").single()["n"]
        if existing:
            print(f"store already has {existing} sessions; use scripts/build_store.py to rebuild")
            return 1
        counts = import_fixture.build(conn)
    finally:
        conn.close()

    print("imported", counts)
    print("store:", paths.store_path())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
