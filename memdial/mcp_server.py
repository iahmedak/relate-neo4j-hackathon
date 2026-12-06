"""Memory Dial MCP server.

The agent surface. Every tool opens the store read-only and returns only
currently active memories in the agent's scope. If a memory is switched off in
the UI, it cannot appear here: that filter is the product. The browser UI is the
full inspector; this server is the context boundary.

Run:
    python -m memdial.mcp_server

Register (Claude Code / any stdio MCP host):
    command: <repo>/.venv/Scripts/python.exe
    args:    ["-m", "memdial.mcp_server"]
    cwd:     <repo>
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from . import ask, db, ops

mcp = MCPServer(
    "memory-dial",
    instructions=(
        "Memory Dial is a coding agent's memory graph. Use answer_from_memory "
        "before answering a project question, and list_active_memories to see "
        "what context is currently switched on. Only active memories are "
        "returned; switched-off memories are invisible to this server. Every "
        "answer includes the graph path of each memory it used."
    ),
)


def _error(exc: Exception) -> dict:
    message = exc.args[0] if isinstance(exc, KeyError) and exc.args else exc
    return {"error": str(message)}


@mcp.tool()
def list_active_memories(agent: str = "main") -> dict:
    """List active memories the agent may use, with source paths.

    Args:
        agent: Agent id, for example "main" or "reviewer".
    """
    conn = db.connect(read_only=True)
    try:
        ops.scope_ids(conn, agent)  # reject an unknown agent instead of returning []
        memories = ops.active_for_agent(conn, agent)
        return {"agent": agent, "count": len(memories), "memories": memories}
    except (KeyError, ValueError) as exc:
        return _error(exc)
    finally:
        conn.close()


@mcp.tool()
def answer_from_memory(question: str, agent: str = "main") -> dict:
    """Answer a project question using only active memories.

    Args:
        question: The question to answer.
        agent: Agent id, for example "main" or "reviewer".
    """
    conn = db.connect(read_only=True)
    try:
        return ask.answer(conn, question, agent)
    except (KeyError, ValueError) as exc:
        return _error(exc)
    finally:
        conn.close()


@mcp.tool()
def memory_status() -> dict:
    """Count active, inactive and scoped memories in the store."""
    conn = db.connect(read_only=True)
    try:
        return ops.status(conn)
    finally:
        conn.close()


@mcp.tool()
def why_commit(sha: str) -> dict:
    """Show the active memories recorded as informing a commit.

    Args:
        sha: Full commit SHA, or a unique prefix.
    """
    conn = db.connect(read_only=True)
    try:
        result = ops.why_commit(conn, sha)
        result["memories"] = [row for row in result["memories"] if row.get("active")]
        return result
    except (KeyError, ValueError) as exc:
        return _error(exc)
    finally:
        conn.close()


@mcp.tool()
def memory_at_time(at: str) -> dict:
    """Reconstruct which currently active memories were active at an instant.

    Args:
        at: ISO-8601 timestamp such as "2026-11-20T00:00:00Z".
    """
    conn = db.connect(read_only=True)
    try:
        memories = [
            row for row in ops.time_travel(conn, at) if row.get("active_now")
        ]
        return {"at": at, "count": len(memories), "memories": memories}
    except (KeyError, ValueError) as exc:
        return _error(exc)
    finally:
        conn.close()


def main() -> None:
    mcp.run("stdio")


if __name__ == "__main__":
    main()
