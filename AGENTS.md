# AGENTS.md — Memory Dial

Hackathon project for Relate by Neo4j. Read `README.md` for the product story and
`plan.md`/`design.md` in the hand-off pack for the original brief.

## Commands

Use the project venv; the system Python is 3.14 and does not have the wheels.

```powershell
.venv\Scripts\python.exe scripts\build_store.py   # rebuild data/memory-dial.rl
.venv\Scripts\python.exe -m memdial.app --open    # UI on 127.0.0.1:8765
.venv\Scripts\python.exe scripts\mcp_smoke.py     # MCP stdio client
.venv\Scripts\python.exe -m pytest -q             # 30 tests
.venv\Scripts\python.exe scripts\verify.py        # 22 invariant checks
```

POSIX equivalents use `.venv/bin/python`.

The recorded demo is `docs/demo.mp4`. To re-record it (optional, needs Playwright
for Python, `edge-tts`, ffmpeg, and optionally a Windows SAPI voice as fallback):

```powershell
python scripts\record_demo.py
```

A fresh take ends at the close; the committed cut also carries a 14-second end
card that names the demo's scope, documented at the end of `docs/demo-script.md`.

## Architecture

- `data/memory-dial.rl` is the committed store; the source fixture is in `fixture/`.
- Every UI request and MCP tool call opens its own Relate connection. Do not add a
  module-level long-lived connection; the `.rl` file only opens read-only when no
  writer holds it.
- `Memory.active` is the single source of truth for the switch. The UI, answer
  engine, and MCP server all filter on it.
- Reset writes an `Event` with `AFFECTED {active_after}` edges. Never delete a
  `Memory` node.
- The answer engine (`memdial/ask.py`) is deterministic and lexical on purpose.
  Do not add an LLM call without changing the demo's reproducibility claim.

## Gotchas

- `relate-db==1.5.0`, `mcp==2.3.0`, Python 3.12. MCP 2.x uses
  `from mcp.server.mcpserver import MCPServer`, not `FastMCP`.
- Cypher files are passed straight to the Python parser; keep parameters declared
  in the header comment and avoid `ORDER BY` on variables not in `RETURN`.
- `MEMORY_DIAL_DB` overrides the store path for tests and throwaway runs. It must
  be passed explicitly to MCP stdio subprocesses (`scripts/mcp_smoke.py` does).
- Rebuilding the store resets the demo state: 8 active, 1 superseded, 1 event.
