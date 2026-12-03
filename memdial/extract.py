"""Turn checkpoint notes into Memory nodes, using rules you can read.

Extraction rules (deliberately simple, no model, no API key):

  A checkpoint note that starts with "Decision:" becomes a decision memory.
  A checkpoint note that starts with "Fact:"     becomes a fact memory.
  A checkpoint note that starts with "Error:"    becomes an error_note memory.
  A checkpoint note that starts with "Supersedes: <memory-id>" makes the first
  memory created at that checkpoint supersede the named one, and switches the
  old memory off. Nothing is deleted.

Every memory keeps its source checkpoint, its agent scope and the rule that
created it, so the UI can show why it exists.
"""

from __future__ import annotations

import re

from . import db as paths
from .ops import write_event

PREFIXES = {
    "Decision:": ("decision", "decision-marker"),
    "Fact:": ("fact", "fact-marker"),
    "Error:": ("error_note", "error-marker"),
}
SUPERSEDES = re.compile(r"^Supersedes:\s*(?P<target>[\w.-]+)\s*$")


def _checkpoints(conn) -> list[dict]:
    rows = conn.execute(
        """
        MATCH (s:Session)-[:HAS]->(c:Checkpoint)
        RETURN s.id AS session_id,
               s.agent AS session_agent,
               c.id AS checkpoint_id,
               c.at AS at,
               c.summary AS summary,
               c.notes AS notes,
               c.agent AS checkpoint_agent
        ORDER BY c.at, c.id
        """
    )
    return [row.data() for row in rows]


def extract(conn) -> dict:
    checkpoints = _checkpoints(conn)
    created = 0
    superseded = 0
    linked = 0

    conn.autocommit = False
    try:
        for checkpoint in checkpoints:
            notes = checkpoint.get("notes") or []
            first_memory_id: str | None = None
            for index, note in enumerate(notes, start=1):
                text = note.strip()
                for prefix, (kind, rule) in PREFIXES.items():
                    if text.startswith(prefix):
                        memory_id = f"m-{checkpoint['checkpoint_id']}-{index}"
                        conn.execute(
                            """
                            MATCH (c:Checkpoint {id: $checkpoint_id})
                            MATCH (a:Agent {id: $agent_id})
                            CREATE (m:Memory {
                                id: $id,
                                kind: $kind,
                                text: $text,
                                active: true,
                                created_at: $created_at,
                                rule: $rule
                            })
                            CREATE (m)-[:FROM]->(c)
                            CREATE (m)-[:SCOPED_TO]->(a)
                            """,
                            {
                                "checkpoint_id": checkpoint["checkpoint_id"],
                                "agent_id": checkpoint.get("checkpoint_agent")
                                or checkpoint["session_agent"],
                                "id": memory_id,
                                "kind": kind,
                                "text": text[len(prefix) :].strip(),
                                "created_at": checkpoint["at"],
                                "rule": rule,
                            },
                        )
                        first_memory_id = first_memory_id or memory_id
                        created += 1
                        break
                else:
                    match = SUPERSEDES.match(text)
                    if match and first_memory_id:
                        target = match.group("target")
                        exists = conn.execute(
                            "MATCH (m:Memory {id: $id}) RETURN count(m) AS n",
                            {"id": target},
                        ).single()["n"]
                        if not exists:
                            raise RuntimeError(
                                f"{checkpoint['checkpoint_id']} supersedes missing "
                                f"memory {target}"
                            )
                        conn.execute(
                            """
                            MATCH (new:Memory {id: $new_id})
                            MATCH (old:Memory {id: $old_id})
                            MERGE (new)-[:SUPERSEDES]->(old)
                            SET old.active = false
                            """,
                            {"new_id": first_memory_id, "old_id": target},
                        )
                        write_event(
                            conn,
                            "supersede",
                            f"{first_memory_id} supersedes {target}",
                            [{"id": target, "active": False}],
                            at=checkpoint["at"],
                        )
                        superseded += 1

        rows = conn.execute(
            """
            MATCH (c:Commit)
            WHERE c.informed_by IS NOT NULL
            RETURN c.sha AS sha, c.informed_by AS informed_by
            """
        )
        for row in rows:
            for memory_id in row["informed_by"]:
                conn.execute(
                    """
                    MATCH (m:Memory {id: $memory_id})
                    MATCH (c:Commit {sha: $sha})
                    MERGE (m)-[:INFORMED]->(c)
                    """,
                    {"memory_id": memory_id, "sha": row["sha"]},
                )
                linked += 1
        conn.commit()
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.autocommit = True

    return {
        "memories": created,
        "superseded": superseded,
        "informed_links": linked,
        "checkpoints": len(checkpoints),
    }


def rules_text() -> str:
    return (
        "decision  <- note starts with 'Decision:'\n"
        "fact      <- note starts with 'Fact:'\n"
        "error_note<- note starts with 'Error:'\n"
        "supersede <- note 'Supersedes: <memory-id>' (first memory at that checkpoint)"
    )
