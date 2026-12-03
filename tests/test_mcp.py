"""End-to-end check that the MCP surface honors the switch."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from memdial import db as paths
from memdial import ops

ROOT = Path(__file__).resolve().parent.parent


def payload(result) -> dict:
    if getattr(result, "structuredContent", None):
        return result.structuredContent
    for block in result.content:
        text = getattr(block, "text", None)
        if text:
            return json.loads(text)
    return {}


def test_mcp_returns_only_active_memories(store):
    conn = paths.connect(store)
    try:
        ops.toggle(conn, "m-ck-2-1", False)
    finally:
        conn.close()

    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "memdial.mcp_server"],
        cwd=str(ROOT),
        env=dict(os.environ),
    )

    async def run() -> None:
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                names = {tool.name for tool in tools.tools}
                assert {
                    "list_active_memories",
                    "answer_from_memory",
                    "memory_status",
                    "why_commit",
                    "memory_at_time",
                } <= names

                listing = payload(
                    await session.call_tool("list_active_memories", {"agent": "main"})
                )
                assert listing["count"] == 6
                assert "m-ck-2-1" not in {m["memory_id"] for m in listing["memories"]}

                answer = payload(
                    await session.call_tool(
                        "answer_from_memory",
                        {
                            "question": "How should the export endpoint paginate large results?",
                            "agent": "main",
                        },
                    )
                )
                assert "m-ck-2-1" not in {m["id"] for m in answer["used"]}

    asyncio.run(run())
