"""The rules the demo depends on, tested against the committed fixture."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from memdial import ask, ops
from memdial import db as paths

ROOT = Path(__file__).resolve().parent.parent


def test_fixture_is_small_and_complete():
    sessions = [
        json.loads(line)
        for line in paths.SESSIONS.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(sessions) == 3
    assert sum(len(s["checkpoints"]) for s in sessions) == 9
    assert sum(len(s.get("commits", [])) for s in sessions) == 7
    assert paths.BUNDLE.exists()


def test_store_counts(conn):
    status = ops.status(conn)
    assert status["memories"] == 9
    assert status["sessions"] == 3
    assert status["checkpoints"] == 9
    assert status["commits"] == 7
    assert status["agents"] == 2
    assert status["active"] == 8
    assert status["inactive"] == 1


def test_supersede_keeps_the_old_memory(conn):
    memories = {m["id"]: m for m in ops.all_memories(conn)}
    assert memories["m-ck-1-1"]["active"] is False
    assert memories["m-ck-2-1"]["active"] is True
    assert memories["m-ck-2-1"]["supersedes"] == ["m-ck-1-1"]
    assert "offset" in memories["m-ck-1-1"]["text"]


def test_agent_scope(conn):
    main_ids = {m["memory_id"] for m in ops.active_for_agent(conn, "main")}
    reviewer_ids = {m["memory_id"] for m in ops.active_for_agent(conn, "reviewer")}
    assert "m-ck-9-1" not in main_ids
    assert "m-ck-9-1" in reviewer_ids
    assert main_ids < reviewer_ids
    assert len(main_ids) == 7
    assert len(reviewer_ids) == 8


def test_toggle_changes_the_mcp_answer(conn):
    before = ask.answer(conn, "How should the export endpoint paginate large results?")
    assert before["used_count"] == 2
    assert {m["id"] for m in before["used"]} == {"m-ck-2-1", "m-ck-2-2"}

    ops.toggle(conn, "m-ck-2-1", False)
    after = ask.answer(conn, "How should the export endpoint paginate large results?")
    assert "m-ck-2-1" not in {m["id"] for m in after["used"]}
    assert after["used_count"] < before["used_count"]

    listed = {m["memory_id"] for m in ops.active_for_agent(conn, "main")}
    assert "m-ck-2-1" not in listed


def test_reset_deletes_nothing_and_can_be_undone(conn):
    before = ops.status(conn)
    result = ops.reset_all(conn)
    assert len(result["previous_active"]) == before["active"]
    assert ops.status(conn)["active"] == 0
    assert ops.status(conn)["memories"] == before["memories"]

    report = ops.reset_report(conn)
    assert report["memories_still_exist"] == before["memories"]
    assert report["active_now"] == 0

    restored = ops.restore(conn, result["previous_active"])
    assert len(restored["restored"]) == len(result["previous_active"])
    assert ops.status(conn)["active"] == before["active"]


def test_reset_events_are_ordered(conn):
    ops.toggle(conn, "m-ck-3-1", False)
    ops.reset_all(conn)
    events = ops.events(conn)
    assert events[0]["kind"] == "reset"
    assert events[0]["seq"] > events[1]["seq"]
    assert events[0]["affected"]


def test_why_commit_returns_paths(conn):
    result = ops.why_commit(conn, "793c1f8f8c")
    assert result["commit"] == "Switch export endpoint to cursor pagination"
    assert result["memories"]
    for memory in result["memories"]:
        assert memory["memory_id"].startswith("m-")
        assert memory["checkpoint_id"].startswith("ck-")
        assert memory["session_id"].startswith("ses-")


def test_time_travel_before_supersede(conn):
    early = {m["memory_id"]: m for m in ops.time_travel(conn, "2026-11-18T09:30:00Z")}
    assert early["m-ck-1-1"]["active_at"] is True
    assert "m-ck-2-1" not in early

    late = {m["memory_id"]: m for m in ops.time_travel(conn, "2026-11-25T00:00:00Z")}
    assert late["m-ck-1-1"]["active_at"] is False
    assert late["m-ck-2-1"]["active_at"] is True


def test_skill_dependency(conn):
    rows = ops.skill_dependency(conn, "relate")
    assert {row["session_id"] for row in rows} == {"ses-export", "ses-import", "ses-auth"}
    assert sum(row["memories"] for row in rows) == 9


def test_compare_uses_three_sets(conn):
    result = ask.compare(
        conn,
        "How should the export endpoint paginate large results?",
        "main",
        "m-ck-2-1",
    )
    assert result["fresh"]["active_count"] == 0
    assert result["one"]["active_count"] == 1
    assert result["full"]["active_count"] == 8
    assert result["fresh"]["used_count"] == 0
    assert result["full"]["used_count"] >= result["one"]["used_count"]


def test_compare_defaults_to_the_best_matching_memory(conn):
    result = ask.compare(
        conn,
        "How should the export endpoint paginate large results?",
        "main",
    )
    assert result["one_memory_id"] == "m-ck-2-1"
    assert result["one"]["used_count"] == 1
    assert result["full"]["conflict"] is True


def test_answer_paths_are_real(conn):
    result = ask.answer(conn, "Why did the nightly import fail?")
    assert result["used"]
    for memory in result["used"]:
        assert memory["path"].startswith(memory["id"])
        assert memory["checkpoint"]["id"] in memory["path"]
        assert memory["session"]["id"] in memory["path"]
        assert memory["agent"]["id"] in memory["path"]


def test_query_files_all_run(conn):
    full_sha = ops.why_commit(conn, "793c1f8f8c")["sha"]
    params = {
        "01_active_for_agent.cypher": {"agent_id": "main"},
        "02_why_commit.cypher": {"sha": full_sha},
        "03_reset_recover.cypher": {},
        "04_skill_dependency.cypher": {"skill": "relate"},
        "05_time_travel.cypher": {"at": "2026-11-25T00:00:00Z"},
        "06_supersession_chain.cypher": {"id": None},
        "07_memory_lineage.cypher": {"id": "m-ck-2-1"},
    }
    files = sorted(paths.QUERY_DIR.glob("*.cypher"))
    assert len(files) == 7

    def run(name):
        return [
            row.data()
            for row in conn.execute(
                (paths.QUERY_DIR / name).read_text(encoding="utf-8"), params[name]
            )
        ]

    for name in (
        "01_active_for_agent.cypher",
        "02_why_commit.cypher",
        "04_skill_dependency.cypher",
        "05_time_travel.cypher",
        "06_supersession_chain.cypher",
        "07_memory_lineage.cypher",
    ):
        assert run(name), f"{name} returned no rows"

    # Query 3 is about a reset event, so it only has rows after one exists.
    assert run("03_reset_recover.cypher") == []
    ops.reset_all(conn)
    assert run("03_reset_recover.cypher")[0]["memories_still_exist"] == 9


def test_supersession_chain_is_variable_length(conn):
    rows = ops.supersession_chain(conn, "m-ck-2-1")
    assert rows
    row = rows[0]
    assert row["superseded_by"] == "m-ck-2-1"
    assert row["replaces"] == "m-ck-1-1"
    assert row["hops"] == 1
    assert row["chain"] == ["m-ck-2-1", "m-ck-1-1"]

    # Unanchored, the query returns every chain in the store.
    assert {r["superseded_by"] for r in ops.supersession_chain(conn)} == {"m-ck-2-1"}


def test_memory_lineage_walks_multiple_hops(conn):
    rows = ops.memory_lineage(conn, "m-ck-2-1")
    by_id = {row["nearby_id"]: row for row in rows}

    # Same checkpoint: two hops (Memory <- FROM - Checkpoint - FROM -> Memory).
    assert by_id["m-ck-2-2"]["hops"] == 2
    assert by_id["m-ck-2-2"]["via_checkpoints"] == ["ck-2"]

    # Sibling checkpoints in the same session: four hops.
    assert by_id["m-ck-1-1"]["hops"] == 4
    assert by_id["m-ck-3-1"]["hops"] == 4
    assert set(by_id["m-ck-1-1"]["via_checkpoints"]) == {"ck-2", "ck-1"}

    # The traversal never leaves the session once it has entered one.
    assert all(
        row["via_sessions"] == ["ses-export"] for row in rows if row["hops"] == 4
    )
    assert by_id["m-ck-2-2"]["via_sessions"] == []


def test_unknown_ids_raise_clean_errors(conn):
    with pytest.raises(KeyError):
        ops.toggle(conn, "m-nope", False)
    with pytest.raises(KeyError):
        ops.scope_ids(conn, "ghost")
    with pytest.raises(KeyError):
        ask.answer(conn, "anything", "ghost")


def test_why_commit_handles_empty_and_unknown(conn):
    assert ops.why_commit(conn, "")["memories"] == []
    assert ops.why_commit(conn, "deadbeef")["memories"] == []
    assert ops.why_commit(conn, "793c1f8f8c")["commit"]


def test_time_travel_validates_and_normalizes(conn):
    with pytest.raises(ValueError):
        ops.time_travel(conn, "not-a-date")
    with pytest.raises(ValueError):
        ops.time_travel(conn, "")
    utc = ops.time_travel(conn, "2026-11-25T00:00:00Z")
    offset = ops.time_travel(conn, "2026-11-25T05:30:00+05:30")
    assert [r["memory_id"] for r in utc] == [r["memory_id"] for r in offset]
    assert [r["active_at"] for r in utc] == [r["active_at"] for r in offset]


def test_extract_rules_are_visible():
    from memdial import extract

    assert extract.PREFIXES["Decision:"] == ("decision", "decision-marker")
    assert extract.PREFIXES["Fact:"] == ("fact", "fact-marker")
    assert extract.PREFIXES["Error:"] == ("error_note", "error-marker")
    match = extract.SUPERSEDES.match("Supersedes: m-ck-1-1")
    assert match and match.group("target") == "m-ck-1-1"
    assert extract.SUPERSEDES.match("Supersedes: ") is None
    assert "Supersedes" in extract.rules_text()
