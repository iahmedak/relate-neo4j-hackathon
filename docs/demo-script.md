# Demo script (90 seconds)

Record at 1440×900 or larger. Use the light theme if the recording is in a bright room; dark reads better on video. Close other tabs. Start from a clean store (`scripts/build_store.py`) so the counter reads **8 active · 1 off**.

## 0:00–0:08 — Opening

**Screen:** the full UI, cursor idle.

**Say:**
> "Coding agents remember everything or nothing. This is Memory Dial: a memory graph where every memory has a switch, and the agent can only use what's on."

## 0:08–0:22 — The graph and the first answer

**Do:** click the first suggested question, "How should the export endpoint paginate large results?"

**Say:**
> "Three sessions, nine checkpoints, nine memories. I ask how export pagination works. Two active memories answer, and each one shows its path: memory, checkpoint, session, agent."

**Point at:** `m-ck-2-1 -> ck-2 -> ses-export -> main` under the answer.

## 0:22–0:38 — Switch one memory off

**Do:** click the **Active** switch on "Use cursor pagination…". The answer updates.

**Say:**
> "Switch the cursor decision off. The node stays in the graph, dimmed, but the answer changes: now only the 500-row cap is used. Same question, different context, and the path proves which memory survived."

**Do:** switch it back on.

## 0:38–0:54 — Superseded memory and conflict

**Do:** switch on the off memory "Use offset pagination for the export endpoint." The answer turns red and reports a conflict.

**Say:**
> "The offset decision was superseded by the cursor decision. Normally it's off. If I turn it back on, the answer doesn't silently pick one: it flags the conflict and shows both paths. The graph keeps the history; the dial decides what's in force."

**Do:** switch the offset memory back off.

## 0:54–1:10 — Reset, nothing deleted, undo

**Do:** click **Reset all memories**, confirm. The banner appears with **Undo (30s)**.

**Say:**
> "Reset all memories. Every switch goes off, the answer has no memory path, and the counter says zero active. But nothing is deleted: the reset is an event in the graph, and Undo restores the previous set."

**Do:** click **Undo**. The counter returns to 8 active.

## 1:10–1:24 — Compare

**Do:** click **Compare**. The modal shows Fresh / One memory / Full set.

**Say:**
> "Compare runs the same question against three temporary active sets: no memory, one memory, and the full set. The answers and paths sit side by side, so you can see exactly what one memory changes. The store is not modified."

**Do:** close the modal.

## 1:24–1:35 — MCP closes the loop

**Do:** switch to a terminal and run:

```bash
.venv\Scripts\python.exe scripts\mcp_smoke.py --question "Why did the nightly import fail?"
```

**Say:**
> "The MCP server reads the same switches. It returns only active memories in the agent's scope, with paths. Switch a memory off in the UI and it disappears here. That's the boundary: the dial is the agent's context, not a dashboard about it."

## 1:35–1:40 — Close

**Say:**
> "Relate keeps the graph in one file. The UI and the MCP server open it per request. Memory Dial: context you can switch."

## Fallbacks

- If the browser confirm blocks recording, press Enter to accept; the banner is the point.
- If port 8765 is busy, use `--port 8766` and update the URL.
- If MCP output is slow, run `scripts/mcp_smoke.py` once before recording to warm the interpreter, then reset the store.
- If Undo expires, reset again and click Undo within 30 seconds; the store is unaffected either way.
- Do not edit the store during recording; the UI reads it per request, and a half-written demo is worse than a retake.

## Pre-record checklist

- [ ] `scripts/build_store.py` run; status reads 8 active / 1 off.
- [ ] `python -m pytest -q` passes.
- [ ] `python scripts/verify.py` passes.
- [ ] UI open at 127.0.0.1:8765, no console errors.
- [ ] Terminal font large enough to read the MCP output.
- [ ] Notifications off; browser zoom 100%.
