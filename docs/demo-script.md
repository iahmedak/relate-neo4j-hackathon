# Demo script (95 seconds)

The recorded video is [`demo.mp4`](demo.mp4). This file is the shot list and
narration it was recorded from; `scripts/record_demo.py` automates the same flow
with Playwright, Windows SAPI narration and ffmpeg.

Record at 1440×1000 or larger. Dark theme reads better on video. Start from a
clean store (`scripts/build_store.py`) so the counter reads **8 active · 1 off**.

## 0:00–0:08 — Opening

**Screen:** the full UI, cursor idle.

**Say:**
> "Coding agents remember everything, or nothing. This is Memory Dial: a memory graph where every memory has a switch."

## 0:08–0:19 — The graph and the first answer

**Do:** click the first suggested question, "How should the export endpoint paginate large results?"

**Say:**
> "I ask how export pagination works. Two active memories answer, and each one shows its path: memory, checkpoint, session, agent."

**Point at:** `m-ck-2-1 -> ck-2 -> ses-export -> main` under the answer.

## 0:19–0:30 — Switch one memory off

**Do:** click the **Active** switch on "Use cursor pagination…". The answer updates.

**Say:**
> "Switch the cursor decision off. The node stays in the graph, dimmed, but the answer changes. Now only the 500-row cap is used, and the path proves it."

## 0:30–0:45 — Superseded memory and conflict

**Do:** switch the cursor decision back on, then switch on the off memory "Use offset pagination for the export endpoint." Hold on the answer for about five seconds. The answer turns red and reports a conflict. Then switch the offset memory back off.

**Say:**
> "Switch it back on. The older offset decision was superseded, so it's off. Turn it on, and the answer doesn't pick silently: it flags the conflict and shows both paths. I'll switch the stale one back off."

## 0:45–0:59 — Reset, nothing deleted, undo

**Do:** click **Reset all memories**, confirm. The banner appears with **Undo (30s)** and the counter says 0 active. Scroll to the answer to show the no-memory result, then click **Undo**.

**Say:**
> "Reset all memories. Every switch goes off, and the answer has no memory path. But nothing is deleted: the reset is an event in the graph, and Undo restores the previous set."

## 0:59–1:08 — Compare

**Do:** click **Compare**. The modal shows Fresh / One memory / Full set. The one-memory column defaults to the best match for the question.

**Say:**
> "Compare runs the same question against no memory, one memory, and the full set, side by side. The store is not modified."

## 1:08–1:23 — MCP closes the loop

**Do:** switch off the import error note in the UI ("The nightly import failed because timestamps were parsed as local time"), then switch to a terminal and run:

```bash
.venv\Scripts\python.exe scripts\mcp_smoke.py --question "Why did the nightly import fail?"
```

The server returns 6 active memories for `main` (not 7), and the answer uses only the retry decision.

**Say:**
> "Here is the same store through MCP. I switch off the import error note. The server now returns six active memories for main, and the nightly-import answer only has the retry decision. Inactive memories never reach the agent."

## 1:23–1:35 — Close

**Screen:** the UI, back at the top.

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
