#!/usr/bin/env python3
"""Rebuild data/memory-dial.rl from the committed fixture, from scratch."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from memdial import db as paths  # noqa: E402
from memdial import extract, import_fixture  # noqa: E402


def main() -> int:
    paths.DATA_DIR.mkdir(parents=True, exist_ok=True)
    if paths.STORE.exists():
        paths.STORE.unlink()

    conn = paths.connect()
    try:
        imported = import_fixture.build(conn)
        extracted = extract.extract(conn)
        counts = {
            "sessions": conn.execute("MATCH (s:Session) RETURN count(s) AS n").single()["n"],
            "checkpoints": conn.execute(
                "MATCH (c:Checkpoint) RETURN count(c) AS n"
            ).single()["n"],
            "memories": conn.execute("MATCH (m:Memory) RETURN count(m) AS n").single()["n"],
            "commits": conn.execute("MATCH (c:Commit) RETURN count(c) AS n").single()["n"],
            "files": conn.execute("MATCH (f:File) RETURN count(f) AS n").single()["n"],
            "skills": conn.execute("MATCH (k:Skill) RETURN count(k) AS n").single()["n"],
            "agents": conn.execute("MATCH (a:Agent) RETURN count(a) AS n").single()["n"],
            "events": conn.execute("MATCH (e:Event) RETURN count(e) AS n").single()["n"],
            "relationships": conn.execute("MATCH ()-[r]->() RETURN count(r) AS n").single()["n"],
        }
    finally:
        conn.close()

    print("imported:", imported)
    print("extracted:", extracted)
    print("store:", paths.STORE.relative_to(ROOT), f"({paths.STORE.stat().st_size} bytes)")
    for key, value in counts.items():
        print(f"  {key:14} {value}")
    print()
    print(extract.rules_text())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
