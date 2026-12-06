"""Deterministic answer composer.

There is no model call in the demo. The agent answer is built from the active
memories that match the question, and every answer carries the graph path of
each memory it used. That is what makes the dial observable: switch a memory
off, ask again, and the answer and its paths change.
"""

from __future__ import annotations

import re

from . import ops

STOPWORDS = set(
    """
    a an the is are was were be been being am do does did done to of in on at by
    for with from into over under again further then once here there when where
    why how what which who whom this that these those it its as and or but if
    than so such no not only own same too very can could should would may might
    will just we you i our your they their he she them us use used using about
    """.split()
)

MIN_SCORE = 2       # a memory must share at least two stems with the question
SCORE_MARGIN = 1    # keep memories within one point of the best match
MAX_USED = 4        # the answer never shows more than four memories


def _stem(word: str) -> str:
    for suffix in ("ing", "ion", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) > len(suffix) + 2:
            word = word[: -len(suffix)]
            break
    # Short words stay whole: truncating every word to five characters made
    # "import" and "important" the same token. Longer words still collapse so
    # "pagination" and "paginate" match.
    return word[:5] if len(word) > 6 else word


def tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {_stem(word) for word in words if word not in STOPWORDS and len(word) >= 3}


def score(question: str, memory_text: str) -> int:
    return len(tokens(question) & tokens(memory_text))


def _path(memory: dict) -> list[dict]:
    nodes = [
        {
            "type": "Memory",
            "id": memory["id"],
            "label": memory["text"],
        },
        {
            "type": "Checkpoint",
            "id": memory["checkpoint"]["id"],
            "label": memory["checkpoint"]["summary"],
        },
        {
            "type": "Session",
            "id": memory["session"]["id"],
            "label": memory["session"]["title"],
        },
        {
            "type": "Agent",
            "id": memory["agent"]["id"],
            "label": memory["agent"]["name"],
        },
    ]
    return nodes


def _path_text(memory: dict) -> str:
    return " -> ".join(memory["provenance_ids"])


def _used(memory: dict) -> dict:
    return {
        "id": memory["id"],
        "kind": memory["kind"],
        "text": memory["text"],
        "checkpoint": memory["checkpoint"],
        "session": memory["session"],
        "agent": memory["agent"],
        "skills": memory["skills"],
        "informed_commits": memory["informed_commits"],
        "path": _path_text(memory),
        "path_nodes": _path(memory),
    }


def _compose(question: str, used: list[dict], conflicts: list[tuple[str, str]]) -> str:
    if not used:
        return (
            "No active memory matches this question. The agent would answer from "
            "general knowledge, with no memory path to show."
        )

    lines = []
    if conflicts:
        lines.append(
            "Conflicting active memories. The newer memory supersedes the older one, "
            "but both are switched on:"
        )
    elif len(used) == 1:
        lines.append("Active memory:")
    else:
        lines.append(f"{len(used)} active memories:")

    for memory in used:
        source = (
            f"{memory['checkpoint']['id']} ({memory['checkpoint']['summary']}) "
            f"in {memory['session']['id']}"
        )
        lines.append(f"- {memory['text']}  [{source}]")

    if conflicts:
        pairs = ", ".join(f"{new} supersedes {old}" for new, old in conflicts)
        lines.append(f"Conflict: {pairs}.")
    return "\n".join(lines)


def answer(
    conn,
    question: str,
    agent_id: str = "main",
    active_ids: set[str] | None = None,
) -> dict:
    question = (question or "").strip()
    memories = ops.all_memories(conn)
    allowed = ops.scope_ids(conn, agent_id)

    scoped = [memory for memory in memories if memory["agent"]["id"] in allowed]
    active_scoped = [
        memory
        for memory in scoped
        if (memory["id"] in active_ids if active_ids is not None else memory["active"])
    ]

    scored = [(score(question, memory["text"]), memory) for memory in active_scoped]
    scored = [(points, memory) for points, memory in scored if points >= MIN_SCORE]
    scored.sort(key=lambda item: (-item[0], item[1]["created_at"], item[1]["id"]))

    if scored:
        best = scored[0][0]
        threshold = max(MIN_SCORE, best - SCORE_MARGIN)
        chosen = [memory for points, memory in scored if points >= threshold][:MAX_USED]
    else:
        chosen = []

    # A conflict exists whenever both sides of a SUPERSEDES edge are active,
    # even if only one of them matched the question. The pairs come from a
    # graph traversal (ops.active_conflicts), not from a Python set check.
    active_set = {memory["id"] for memory in active_scoped}
    conflicts = [
        (row["new_id"], row["old_id"]) for row in ops.active_conflicts(conn, active_set)
    ]

    used = [_used(memory) for memory in chosen]
    return {
        "question": question,
        "agent": agent_id,
        "answer": _compose(question, used, conflicts),
        "used_count": len(used),
        "active_count": len(active_scoped),
        "used": used,
        "conflict": bool(conflicts),
        "conflicts": [{"new": new, "old": old} for new, old in conflicts],
    }


def compare(conn, question: str, agent_id: str = "main", one_id: str | None = None) -> dict:
    memories = ops.all_memories(conn)
    allowed = ops.scope_ids(conn, agent_id)
    scoped = [memory for memory in memories if memory["agent"]["id"] in allowed]
    all_ids = [memory["id"] for memory in scoped]

    if one_id is None:
        # Default to the active memory that best matches the question, so the
        # middle column is meaningful for whatever was just asked. Fall back to
        # the newest decision when nothing matches.
        active_scoped = [m for m in scoped if m["active"]]
        ranked = sorted(
            active_scoped,
            key=lambda m: (-score(question, m["text"]), m["created_at"], m["id"]),
        )
        if ranked and score(question, ranked[0]["text"]) >= 2:
            one_id = ranked[0]["id"]
        else:
            decisions = [m for m in scoped if m["kind"] == "decision"]
            one_id = decisions[-1]["id"] if decisions else (all_ids[0] if all_ids else "")
    if one_id not in all_ids:
        raise KeyError(f"memory {one_id} is not in scope for agent {agent_id}")

    return {
        "question": question,
        "agent": agent_id,
        "one_memory_id": one_id,
        "fresh": answer(conn, question, agent_id, active_ids=set()),
        "one": answer(conn, question, agent_id, active_ids={one_id}),
        "full": answer(conn, question, agent_id, active_ids=set(all_ids)),
    }


def suggestions() -> list[dict]:
    return [
        {
            "question": "How should the export endpoint paginate large results?",
            "agent": "main",
            "note": "The cursor decision and the 500-row cap change this answer.",
        },
        {
            "question": "Why did the nightly import fail?",
            "agent": "main",
            "note": "An error note from the import session.",
        },
        {
            "question": "Should we remove the legacy auth middleware?",
            "agent": "main",
            "note": "A decision from the auth refactor.",
        },
        {
            "question": "What is the session token lifetime?",
            "agent": "reviewer",
            "note": "Scoped to the reviewer subagent; switch the agent filter to reviewer.",
        },
    ]
