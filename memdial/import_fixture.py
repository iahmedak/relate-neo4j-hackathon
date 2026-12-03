"""Import the fixture session log and its real git commits into Relate.

The fixture is deliberately small and offline:

  fixture/sessions.jsonl      one JSON object per coding-agent session
  fixture/sample_repo.bundle  a real git bundle with the commits named there

The importer resolves every commit SHA against the bundle. If a SHA in the
log cannot be found (for example after editing a commit message), it falls
back to matching the commit subject, so the log stays readable.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from . import db as paths

AGENTS = [
    {"id": "main", "name": "main agent", "is_subagent": False, "parent_id": None},
    {"id": "reviewer", "name": "review agent", "is_subagent": True, "parent_id": "main"},
]


def _run_git(*args: str, cwd: Path) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(args)} failed in {cwd}:\n{result.stdout}\n{result.stderr}"
        )
    return result.stdout.strip()


def ensure_sample_repo() -> Path:
    """Clone the committed bundle into a throwaway work tree once."""
    repo = paths.SAMPLE_REPO
    if (repo / ".git").exists():
        return repo
    if not paths.BUNDLE.exists():
        raise FileNotFoundError(
            f"missing {paths.BUNDLE}; run: python fixture/make_fixture.py"
        )
    if repo.exists():
        shutil.rmtree(repo)
    repo.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        ["git", "clone", "--quiet", str(paths.BUNDLE), str(repo)],
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"could not clone fixture bundle:\n{result.stderr}")
    return repo


def commit_index(repo: Path) -> dict[str, str]:
    """Map both full SHA and commit subject to the full SHA."""
    log = _run_git("log", "--format=%H%x1f%s", cwd=repo)
    index: dict[str, str] = {}
    for line in log.splitlines():
        sha, subject = line.split("\x1f", 1)
        index[sha] = sha
        index.setdefault(subject, sha)
    return index


def load_sessions() -> list[dict]:
    with paths.SESSIONS.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def build(conn) -> dict:
    """Create Session, Checkpoint, Commit, File, Skill and Agent nodes."""
    repo = ensure_sample_repo()
    shas = commit_index(repo)
    sessions = load_sessions()

    conn.autocommit = False
    try:
        for agent in AGENTS:
            conn.execute(
                """
                MERGE (a:Agent {id: $id})
                SET a.name = $name,
                    a.is_subagent = $is_subagent,
                    a.parent_id = $parent_id
                """,
                agent,
            )

        for session in sessions:
            conn.execute(
                """
                MERGE (s:Session {id: $id})
                SET s.tool = $tool,
                    s.title = $title,
                    s.started_at = $started_at,
                    s.ended_at = $ended_at,
                    s.agent = $agent
                WITH s
                MATCH (a:Agent {id: $agent})
                MERGE (s)-[:RUN_BY]->(a)
                """,
                session,
            )

            for skill in session.get("skills", []):
                conn.execute(
                    """
                    MATCH (s:Session {id: $session_id})
                    MERGE (k:Skill {name: $name})
                    ON CREATE SET k.id = $name, k.source = 'fixture'
                    MERGE (s)-[:USED_SKILL]->(k)
                    """,
                    {"session_id": session["id"], "name": skill},
                )

            for checkpoint in session["checkpoints"]:
                conn.execute(
                    """
                    MATCH (s:Session {id: $session_id})
                    MERGE (c:Checkpoint {id: $id})
                    SET c.at = $at,
                        c.summary = $summary,
                        c.notes = $notes,
                        c.agent = $agent
                    MERGE (s)-[:HAS]->(c)
                    """,
                    {
                        "session_id": session["id"],
                        "id": checkpoint["id"],
                        "at": checkpoint["at"],
                        "summary": checkpoint["summary"],
                        "notes": checkpoint.get("notes", []),
                        "agent": checkpoint.get("agent", session["agent"]),
                    },
                )

            for commit in session.get("commits", []):
                sha = shas.get(commit["sha"]) or shas.get(commit["message"])
                if not sha:
                    raise RuntimeError(
                        f"commit {commit['sha'][:8]} ({commit['message']!r}) "
                        "is not in the fixture bundle"
                    )
                conn.execute(
                    """
                    MATCH (s:Session {id: $session_id})
                    MERGE (c:Commit {sha: $sha})
                    SET c.id = $sha,
                        c.message = $message,
                        c.at = $at,
                        c.informed_by = $informed_by
                    MERGE (c)-[:IN]->(s)
                    """,
                    {
                        "session_id": session["id"],
                        "sha": sha,
                        "message": commit["message"],
                        "at": commit["at"],
                        "informed_by": commit.get("informed_by", []),
                    },
                )
                for file_path in commit.get("files", []):
                    conn.execute(
                        """
                        MATCH (c:Commit {sha: $sha})
                        MERGE (f:File {path: $path})
                        ON CREATE SET f.id = $path
                        MERGE (c)-[:CHANGED]->(f)
                        """,
                        {"sha": sha, "path": file_path},
                    )
        conn.commit()
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.autocommit = True

    return {
        "sessions": len(sessions),
        "checkpoints": sum(len(s["checkpoints"]) for s in sessions),
        "commits": sum(len(s.get("commits", [])) for s in sessions),
        "skills": len({skill for s in sessions for skill in s.get("skills", [])}),
    }
