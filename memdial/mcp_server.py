"""Memory Dial MCP server.

The agent surface. Every tool opens the store read-only and returns only
active memories in the agent's scope. If a memory is switched off in the UI,
it cannot appear here: that filter is the product.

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


@mcp.tool()
def list_active_memories(agent: str = "main") -> dict:
    """List active memories the agent may use, with source paths.

    Args:
        agent: Agent id, for example "main" or "reviewer".
    """
    conn = db.connect(read_only=True)
    try:
        memories = ops.active_for_agent(conn, agent)
        return {"agent": agent, "count": len(memories), "memories": memories}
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
    """Show the memories recorded as informing a commit.

    Args:
        sha: Full commit SHA, or a unique prefix.
    """
    conn = db.connect(read_only=True)
    try:
        return ops.why_commit(conn, sha)
    finally:
        conn.close()


@mcp.tool()
def memory_at_time(at: str) -> dict:
    """Reconstruct which memories were active at an ISO-8601 instant.

    Args:
        at: Timestamp such as "2026-11-20T00:00:00Z".
    """
    conn = db.connect(read_only=True)
    try:
        memories = ops.time_travel(conn, at)
        return {"at": at, "count": len(memories), "memories": memories}
    finally:
        conn.close()


def main() -> None:
    mcp.run("stdio")


if __name__ == "__main__":
    main()
