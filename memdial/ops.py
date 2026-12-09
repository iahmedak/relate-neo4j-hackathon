"""Store operations shared by the UI, the MCP server and the verifier.

Relate is the source of truth. The active flag lives on the Memory node.
A reset only sets active = false and writes an Event node; it deletes nothing.
"""

from __future__ import annotations

from datetime import datetime, timezone

from . import db as paths


def _rows(conn, query: str, params: dict | None = None) -> list[dict]:
    return [row.data() for row in conn.execute(query, params or {})]


def _one(conn, query: str, params: dict | None = None) -> dict | None:
    """Exactly one row, or None. Result.single() raises on zero or many rows."""
    rows = _rows(conn, query, params)
    return rows[0] if len(rows) == 1 else None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def all_memories(conn) -> list[dict]:
    """Every memory with its source checkpoint, session, agent scope and skills.

    The provenance path is projected by Cypher (see `provenance_ids`), not
    reassembled from separate columns.
    """
    memories = _rows(
        conn,
        """
        MATCH p = (m:Memory)-[:FROM]->(ck:Checkpoint)<-[:HAS]-(s:Session)
        MATCH (m)-[:SCOPED_TO]->(a:Agent)
        OPTIONAL MATCH (s)-[:USED_SKILL]->(sk:Skill)
        WITH m, ck, s, a, p, collect(DISTINCT sk.name) AS skills
        RETURN m.id            AS id,
               m.kind          AS kind,
               m.text          AS text,
               m.active        AS active,
               m.created_at    AS created_at,
               m.rule          AS rule,
               ck.id           AS checkpoint_id,
               ck.summary      AS checkpoint_summary,
               ck.at           AS checkpoint_at,
               s.id            AS session_id,
               s.title         AS session_title,
               s.started_at    AS session_started_at,
               a.id            AS agent_id,
               a.name          AS agent_name,
               a.is_subagent   AS agent_is_subagent,
               [n IN nodes(p) | n.id] + [a.id] AS provenance_ids,
               skills
        ORDER BY m.created_at, m.id
        """,
    )
    supersedes = _rows(
        conn,
        "MATCH (new:Memory)-[:SUPERSEDES]->(old:Memory) RETURN new.id AS new_id, old.id AS old_id",
    )
    informed = _rows(
        conn,
        """
        MATCH (m:Memory)-[:INFORMED]->(c:Commit)
        RETURN m.id AS memory_id, c.sha AS sha, c.message AS message
        ORDER BY c.at
        """,
    )
    sup_map: dict[str, list[str]] = {}
    for row in supersedes:
        sup_map.setdefault(row["new_id"], []).append(row["old_id"])
    informed_map: dict[str, list[dict]] = {}
    for row in informed:
        informed_map.setdefault(row["memory_id"], []).append(
            {"sha": row["sha"], "message": row["message"]}
        )

    result = []
    for row in memories:
        result.append(
            {
                "id": row["id"],
                "kind": row["kind"],
                "text": row["text"],
                "active": bool(row["active"]),
                "created_at": row["created_at"],
                "rule": row["rule"],
                "checkpoint": {
                    "id": row["checkpoint_id"],
                    "summary": row["checkpoint_summary"],
                    "at": row["checkpoint_at"],
                },
                "session": {
                    "id": row["session_id"],
                    "title": row["session_title"],
                    "started_at": row["session_started_at"],
                },
                "agent": {
                    "id": row["agent_id"],
                    "name": row["agent_name"],
                    "is_subagent": bool(row["agent_is_subagent"]),
                },
                "provenance_ids": row["provenance_ids"],
                "skills": row["skills"] or [],
                "supersedes": sup_map.get(row["id"], []),
                "informed_commits": informed_map.get(row["id"], []),
            }
        )
    return result


def agents(conn) -> list[dict]:
    return _rows(
        conn,
        "MATCH (a:Agent) RETURN a.id AS id, a.name AS name, a.is_subagent AS is_subagent, a.parent_id AS parent_id ORDER BY a.is_subagent, a.id",
    )


def active_for_agent(conn, agent_id: str) -> list[dict]:
    """The canonical MCP query: only active memories in scope."""
    rows = _rows(
        conn,
        (paths.QUERY_DIR / "01_active_for_agent.cypher").read_text(encoding="utf-8"),
        {"agent_id": agent_id},
    )
    for row in rows:
        # The path comes from Cypher (nodes(p)); this only formats it.
        row["path"] = " -> ".join(row.pop("path_ids"))
    return rows


def active_conflicts(conn, ids: set[str] | list[str]) -> list[dict]:
    """Active SUPERSEDES pairs, as a traversal rather than a Python set check."""
    return _rows(
        conn,
        """
        MATCH (new:Memory)-[:SUPERSEDES]->(old:Memory)
        WHERE new.id IN $ids AND old.id IN $ids
        RETURN new.id AS new_id, old.id AS old_id
        ORDER BY new.id, old.id
        """,
        {"ids": list(ids)},
    )


def scope_ids(conn, agent_id: str) -> set[str]:
    """The agent plus every ancestor in the hierarchy."""
    rows = _rows(conn, "MATCH (a:Agent) RETURN a.id AS id, a.parent_id AS parent_id")
    parents = {row["id"]: row["parent_id"] for row in rows}
    if agent_id not in parents:
        raise KeyError(f"unknown agent: {agent_id}")
    ids = {agent_id}
    current = parents[agent_id]
    while current and current not in ids:
        ids.add(current)
        current = parents.get(current)
    return ids


def status(conn) -> dict:
    counts = {}
    plurals = {
        "Memory": "memories",
        "Session": "sessions",
        "Checkpoint": "checkpoints",
        "Commit": "commits",
        "File": "files",
        "Skill": "skills",
        "Agent": "agents",
        "Event": "events",
    }
    for label, plural in plurals.items():
        counts[plural] = conn.execute(
            f"MATCH (n:{label}) RETURN count(n) AS n"
        ).single()["n"]
    active = conn.execute("MATCH (m:Memory) WHERE m.active = true RETURN count(m) AS n").single()["n"]
    counts["active"] = active
    counts["inactive"] = counts["memories"] - active
    counts["by_agent"] = {
        row["agent"]: row["n"]
        for row in _rows(
            conn,
            """
            MATCH (m:Memory)-[:SCOPED_TO]->(a:Agent)
            WHERE m.active = true
            RETURN a.id AS agent, count(m) AS n
            ORDER BY a.id
            """,
        )
    }
    return counts


def _next_event(conn) -> tuple[str, int]:
    row = _one(conn, "MATCH (e:Event) RETURN coalesce(max(e.seq), 0) AS n")
    seq = int(row["n"] if row else 0) + 1
    return f"evt-{seq:04d}", seq


def write_event(conn, kind: str, note: str, affected: list[dict], at: str | None = None) -> dict:
    event_id, seq = _next_event(conn)
    at = at or _now()
    conn.execute(
        """
        CREATE (e:Event {id: $id, kind: $kind, at: $at, note: $note, seq: $seq})
        """,
        {"id": event_id, "kind": kind, "at": at, "note": note, "seq": seq},
    )
    if affected:
        conn.execute(
            """
            MATCH (e:Event {id: $event_id})
            UNWIND $affected AS row
            MATCH (m:Memory {id: row.id})
            CREATE (e)-[:AFFECTED {active_after: row.active}]->(m)
            """,
            {"event_id": event_id, "affected": affected},
        )
    return {"id": event_id, "kind": kind, "at": at, "note": note, "seq": seq, "affected": affected}


def toggle(conn, memory_id: str, active: bool) -> dict:
    row = _one(
        conn,
        "MATCH (m:Memory {id: $id}) RETURN m.active AS active",
        {"id": memory_id},
    )
    if row is None:
        raise KeyError(f"unknown memory: {memory_id}")
    if bool(row["active"]) == bool(active):
        return {"changed": False, "memory_id": memory_id, "active": bool(active)}

    conn.autocommit = False
    try:
        conn.execute(
            "MATCH (m:Memory {id: $id}) SET m.active = $active",
            {"id": memory_id, "active": bool(active)},
        )
        event = write_event(
            conn,
            "toggle",
            f"{'On' if active else 'Off'}: {memory_id}",
            [{"id": memory_id, "active": bool(active)}],
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.autocommit = True
    return {"changed": True, "memory_id": memory_id, "active": bool(active), "event": event}


def reset_all(conn) -> dict:
    memories = _rows(conn, "MATCH (m:Memory) RETURN m.id AS id, m.active AS active ORDER BY m.id")
    previous_active = [m["id"] for m in memories if m["active"]]

    conn.autocommit = False
    try:
        conn.execute("MATCH (m:Memory) SET m.active = false")
        event = write_event(
            conn,
            "reset",
            "Reset all memories",
            [{"id": m["id"], "active": False} for m in memories],
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.autocommit = True
    return {"previous_active": previous_active, "event": event, "total": len(memories)}


def restore(conn, memory_ids: list[str]) -> dict:
    ids = [memory_id for memory_id in memory_ids if memory_id]
    if not ids:
        return {"restored": [], "event": None}
    existing = _rows(
        conn,
        "MATCH (m:Memory) WHERE m.id IN $ids RETURN m.id AS id",
        {"ids": ids},
    )
    found = [row["id"] for row in existing]
    if not found:
        return {"restored": [], "event": None}

    conn.autocommit = False
    try:
        conn.execute("MATCH (m:Memory) WHERE m.id IN $ids SET m.active = true", {"ids": found})
        event = write_event(
            conn,
            "restore",
            f"Restored {len(found)} memories",
            [{"id": memory_id, "active": True} for memory_id in found],
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.autocommit = True
    return {"restored": found, "event": event}


def events(conn, limit: int = 20) -> list[dict]:
    rows = _rows(
        conn,
        """
        MATCH (e:Event)
        OPTIONAL MATCH (e)-[a:AFFECTED]->(m:Memory)
        RETURN e.id AS id, e.kind AS kind, e.at AS at, e.note AS note, e.seq AS seq,
               collect({id: m.id, active: a.active_after}) AS affected
        ORDER BY e.seq DESC
        LIMIT $limit
        """,
        {"limit": limit},
    )
    for row in rows:
        row["affected"] = [x for x in row["affected"] if x.get("id") is not None]
    return rows


def graph(conn) -> dict:
    """Nodes and edges for the browser graph (events stay in the timeline)."""
    node_rows = conn.execute(
        """
        MATCH (n)
        WHERE n:Session OR n:Checkpoint OR n:Memory OR n:Commit OR n:File OR n:Skill OR n:Agent
        RETURN n
        """
    )
    nodes = []
    for row in node_rows:
        node = row["n"]
        props = dict(node.properties)
        label = node.labels[0] if node.labels else "Node"
        kind = props.get("kind") if label == "Memory" else label.lower()
        nodes.append(
            {
                "id": props.get("id"),
                "label": label,
                "kind": kind,
                "text": props.get("text") or props.get("summary") or props.get("message")
                or props.get("title") or props.get("name") or props.get("path") or props.get("sha"),
                "active": bool(props.get("active", True)),
                "props": props,
            }
        )
    edge_rows = _rows(
        conn,
        """
        MATCH (a)-[r]->(b)
        WHERE (a:Session OR a:Checkpoint OR a:Memory OR a:Commit OR a:File OR a:Skill OR a:Agent)
          AND (b:Session OR b:Checkpoint OR b:Memory OR b:Commit OR b:File OR b:Skill OR b:Agent)
        RETURN a.id AS source, b.id AS target, type(r) AS type, properties(r) AS props
        """,
    )
    return {"nodes": nodes, "edges": edge_rows}


def sessions(conn) -> list[dict]:
    rows = _rows(
        conn,
        """
        MATCH (s:Session)
        OPTIONAL MATCH (s)-[:HAS]->(ck:Checkpoint)
        RETURN s.id AS id, s.title AS title, s.tool AS tool,
               s.started_at AS started_at, s.ended_at AS ended_at,
               collect({id: ck.id, at: ck.at, summary: ck.summary}) AS checkpoints
        ORDER BY s.started_at
        """,
    )
    for row in rows:
        row["checkpoints"] = sorted(
            (c for c in row["checkpoints"] if c.get("id")),
            key=lambda c: (c.get("at") or "", c["id"]),
        )
    return rows


def parse_instant(value: str) -> str:
    """Validate an ISO-8601 instant and normalize it to the store's UTC format.

    The store writes "YYYY-MM-DDTHH:MM:SSZ". The time-travel query compares
    strings, so "2026-11-25T00:00:00+00:00" must become "2026-11-25T00:00:00Z"
    or it would sort wrong.
    """
    text = (value or "").strip()
    if not text:
        raise ValueError("at is required")
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"invalid ISO-8601 timestamp: {value!r}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def why_commit(conn, sha: str) -> dict:
    prefix = (sha or "").strip()
    if not prefix:
        return {"sha": "", "commit": None, "memories": []}
    full = prefix
    if len(prefix) < 40:
        row = _one(
            conn,
            "MATCH (c:Commit) WHERE c.sha STARTS WITH $sha RETURN c.sha AS sha LIMIT 1",
            {"sha": prefix},
        )
        if row is None:
            return {"sha": prefix, "commit": None, "memories": []}
        full = row["sha"]
    rows = _rows(
        conn,
        (paths.QUERY_DIR / "02_why_commit.cypher").read_text(encoding="utf-8"),
        {"sha": full},
    )
    commit = rows[0]["commit"] if rows else None
    return {"sha": full, "commit": commit, "memories": rows}


def time_travel(conn, at: str) -> list[dict]:
    return _rows(
        conn,
        (paths.QUERY_DIR / "05_time_travel.cypher").read_text(encoding="utf-8"),
        {"at": parse_instant(at)},
    )


def skill_dependency(conn, skill: str) -> list[dict]:
    return _rows(
        conn,
        (paths.QUERY_DIR / "04_skill_dependency.cypher").read_text(encoding="utf-8"),
        {"skill": skill},
    )


def supersession_chain(conn, memory_id: str | None = None) -> list[dict]:
    """Every SUPERSEDES chain, or only the chains touching one memory."""
    return _rows(
        conn,
        (paths.QUERY_DIR / "06_supersession_chain.cypher").read_text(encoding="utf-8"),
        {"id": memory_id or None},
    )


def memory_lineage(conn, memory_id: str) -> list[dict]:
    """Memories reachable within 2-4 hops through checkpoints and sessions."""
    return _rows(
        conn,
        (paths.QUERY_DIR / "07_memory_lineage.cypher").read_text(encoding="utf-8"),
        {"id": memory_id},
    )


def reset_report(conn) -> dict | None:
    rows = _rows(
        conn,
        (paths.QUERY_DIR / "03_reset_recover.cypher").read_text(encoding="utf-8"),
    )
    return rows[0] if rows else None
