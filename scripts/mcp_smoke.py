#!/usr/bin/env python3
"""Call the Memory Dial MCP server over stdio, the way an agent host does.

    python scripts/mcp_smoke.py
    python scripts/mcp_smoke.py --agent reviewer
    python scripts/mcp_smoke.py --question "Why did the nightly import fail?"

It prints the tool list and the active memories the server returns. Switch a
memory off in the UI and run it again: the list gets shorter.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mcp import ClientSession  # noqa: E402
from mcp.client.stdio import StdioServerParameters, stdio_client  # noqa: E402


def payload(result) -> dict:
    if getattr(result, "structuredContent", None):
        return result.structuredContent
    for block in result.content:
        text = getattr(block, "text", None)
        if text:
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return {"text": text}
    return {}


async def run(agent: str, question: str | None) -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "memdial.mcp_server"],
        cwd=str(ROOT),
        env=dict(os.environ),
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            print("tools:", ", ".join(tool.name for tool in tools.tools))
            print()

            listing = payload(await session.call_tool("list_active_memories", {"agent": agent}))
            print(f"active for {agent}: {listing.get('count', 0)}")
            for memory in listing.get("memories", []):
                print(f"  {memory['memory_id']:10} {memory['kind']:10} {memory['path']}")

            if question:
                print()
                answer = payload(
                    await session.call_tool(
                        "answer_from_memory", {"question": question, "agent": agent}
                    )
                )
                print(f"question: {question}")
                print(f"used: {answer.get('used_count', 0)}")
                print(answer.get("answer", ""))


def main() -> int:
    parser = argparse.ArgumentParser(description="Memory Dial MCP smoke test")
    parser.add_argument("--agent", default="main")
    parser.add_argument("--question", default=None)
    args = parser.parse_args()
    asyncio.run(run(args.agent, args.question))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
