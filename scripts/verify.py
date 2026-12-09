#!/usr/bin/env python3
"""Check the demo's promises against a throwaway copy of the store.

    python scripts/verify.py

This never writes to data/memory-dial.rl. It checks that:

  * the fixture is the expected size
  * the superseded memory still exists and is off
  * a reset deletes nothing and can be undone
  * an MCP-scoped query returns no switched-off memory
  * the five Cypher files run
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from memdial import ask, ops  # noqa: E402
from memdial import db as paths  # noqa: E402

CHECKS: list[tuple[str, bool]] = []


def check(label: str, ok: bool) -> None:
    CHECKS.append((label, ok))
    print(("PASS " if ok else "FAIL ") + label)


def main() -> int:
    if not paths.STORE.exists():
        print(f"missing {paths.STORE}; run: python scripts/build_store.py")
        return 1

    tmp = Path(tempfile.mkdtemp(prefix="memory-dial-verify-")) / "store.rl"
    shutil.copy2(paths.STORE, tmp)
    conn = paths.connect(tmp)
    try:
        status = ops.status(conn)
        check("9 memories in the store", status["memories"] == 9)
        check("8 memories start active", status["active"] == 8)
        check("3 sessions and 9 checkpoints", status["sessions"] == 3 and status["checkpoints"] == 9)

        memories = {m["id"]: m for m in ops.all_memories(conn)}
        check(
            "superseded memory is off, not deleted",
            memories["m-ck-1-1"]["active"] is False
            and memories["m-ck-2-1"]["supersedes"] == ["m-ck-1-1"],
        )

        main_ids = {m["memory_id"] for m in ops.active_for_agent(conn, "main")}
        check("main agent cannot see the reviewer memory", "m-ck-9-1" not in main_ids)

        answer = ask.answer(conn, "How should the export endpoint paginate large results?")
        check("answer uses the active cursor memory", answer["used_count"] >= 1)
        check(
            "every answer memory has a path",
            all(m["path"].count("->") == 3 for m in answer["used"]),
        )

        before = status["active"]
        reset = ops.reset_all(conn)
        after = ops.status(conn)
        check("reset switches all memories off", after["active"] == 0)
        check("reset deletes nothing", after["memories"] == status["memories"])
        check("reset records an event", bool(reset["event"]["id"]))

        scoped = ops.active_for_agent(conn, "main")
        check("MCP query returns nothing after reset", scoped == [])

        report = ops.reset_report(conn)
        check(
            "reset report proves the memories still exist",
            report is not None and report["memories_still_exist"] == status["memories"],
        )

        ops.restore(conn, reset["previous_active"])
        check("undo restores the previous active set", ops.status(conn)["active"] == before)

        for name in sorted(p.name for p in paths.QUERY_DIR.glob("*.cypher")):
            params = {
                "01_active_for_agent.cypher": {"agent_id": "main"},
                "02_why_commit.cypher": {"sha": ops.why_commit(conn, "793c1f8f8c")["sha"]},
                "03_reset_recover.cypher": {},
                "04_skill_dependency.cypher": {"skill": "relate"},
                "05_time_travel.cypher": {"at": "2026-11-25T00:00:00Z"},
                "06_supersession_chain.cypher": {"id": None},
                "07_memory_lineage.cypher": {"id": "m-ck-2-1"},
            }[name]
            rows = [row.data() for row in conn.execute((paths.QUERY_DIR / name).read_text(encoding="utf-8"), params)]
            check(f"query {name} returns rows", bool(rows))

        # Variable-length paths must actually be variable: the lineage query
        # has to reach past one hop, and the supersession query has to record
        # how many replacements deep the chain runs.
        chain = ops.supersession_chain(conn)
        check(
            "supersession chains carry a hop count",
            bool(chain) and all(row["hops"] >= 1 for row in chain),
        )
        lineage = ops.memory_lineage(conn, "m-ck-2-1")
        check(
            "lineage path walks more than one hop",
            bool(lineage) and max(row["hops"] for row in lineage) >= 4,
        )
    finally:
        conn.close()
        shutil.rmtree(tmp.parent, ignore_errors=True)

    failed = [label for label, ok in CHECKS if not ok]
    print()
    if failed:
        print(f"{len(failed)} check(s) failed")
        return 1
    print(f"all {len(CHECKS)} checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
