#!/usr/bin/env python3
"""Step 2: extract Memory nodes from checkpoint notes.

Run after scripts/import.py on the same store:

    python scripts/extract.py

The rules are visible in memdial/extract.py and printed by this script.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from memdial import db as paths  # noqa: E402
from memdial import extract  # noqa: E402


def main() -> int:
    conn = paths.connect()
    try:
        existing = conn.execute("MATCH (m:Memory) RETURN count(m) AS n").single()["n"]
        if existing:
            print(f"store already has {existing} memories; use scripts/build_store.py to rebuild")
            return 1
        counts = extract.extract(conn)
    finally:
        conn.close()

    print("extracted", counts)
    print()
    print(extract.rules_text())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
