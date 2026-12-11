# Demo script (1 minute 58 seconds)

The recorded video is [`demo.mp4`](demo.mp4). This file is the shot list and
narration it was recorded from; `scripts/record_demo.py` automates the same flow
with Playwright, Edge TTS narration (Windows SAPI fallback) and ffmpeg.

Record at 1440x1000 or larger. Dark theme reads better on video. Start from a
clean store (`scripts/build_store.py`) so the counter reads **8 active · 1 off**.

The timings below are approximate; the recorded cut is 1:58. The captured body
plays 13% faster (pitch preserved) to fit the two-minute limit, and a 14-second
end card is appended at normal speed.

## 0:00-0:13 — Opening: the whole graph

**Screen:** the full graph modal, all seven columns visible.

**Do:** open **Full graph** from the provenance map; hold on the map long enough
to read the column headers and the 39 node labels. Then close it.

**Say:**
> "Coding agents remember everything, or nothing. This is Memory Dial: a memory graph where every memory has a switch. Here is the whole graph; every note in the palace is a memory you can switch."

**Point at:** `AGENT`, `SESSION`, `SKILL`, `CHECKPOINT`, `MEMORY`, `COMMIT`,
`FILE`; the dimmed superseded memory; the `main` and `reviewer` scopes.

## 0:13-0:26 — Ask, and read the paths first

**Do:** click the first suggested question, "How should the export endpoint paginate large results?"

**Say:**
> "I ask how export pagination works. Two active memories answer, and the answer puts their paths first: memory, checkpoint, session, agent. The map below traces the selected memory."

**Point at:** the two path cards
`m-ck-2-1 -> ck-2 -> ses-export -> main` and
`m-ck-2-2 -> ck-2 -> ses-export -> main`; the mini map shows only the selected
path.

## 0:26-0:36 — Nearby memories (variable-length path)

**Do:** return to the note and hold on its **Nearby** row. Hover the `2 hops`
chip, then let the `4 hops` chips read.

**Say:**
> "A note also shows what was decided around it. Relate walks two to four hops through the checkpoint and session, so related decisions surface without a fixed join."

**Point at:** the `2 hops` and `4 hops` pills, `via 3 paths`, and the source file
[`queries/07_memory_lineage.cypher`](../queries/07_memory_lineage.cypher).
Clicking a chip opens the nearby note; the depth is returned by the query, not
assumed.

## 0:36-0:46 — Switch one memory off

**Do:** click the switch on "Use cursor pagination for the export endpoint; offset pagination skips rows under concurrent writes." in **Notes & switches**.

**Say:**
> "Switch the cursor decision off. The node stays in the graph, dimmed, but the answer changes. Now only the 500-row cap is used, and the path proves it."

**Point at:** the remaining path card `m-ck-2-2`, the dimmed `m-ck-2-1` in the
inspector, and the answer text. The counter reads **7 active · 2 off**.

## 0:46-0:59 — Superseded memory and conflict

**Do:** switch the cursor decision back on, then switch on the off memory "Use offset pagination for the export endpoint." Hold on the answer. It turns red and reports a conflict. Then switch the offset memory back off.

**Say:**
> "Switch it back on. The older offset decision was superseded, so it's off. Turn it on, and the answer doesn't pick silently: it flags the conflict and shows both paths. I'll switch the stale one back off."

**Point at:** `m-ck-2-1 supersedes m-ck-1-1`; both path cards; the conflict
notice above the answer. The counter returns to **8 active · 1 off**.

## 0:59-1:11 — Reset, nothing deleted, undo

**Do:** click **Reset all**, confirm. The banner appears: **"8 memories switched off. Nothing is deleted."** The counter reads **0 active · 9 off** and the answer has no memory path. Click **Undo**.

**Say:**
> "Reset all memories. Every switch goes off, and the answer has no memory path. But nothing is deleted: the reset is an event in the graph, and Undo restores the previous set."

**Point at:** the reset banner, **0 active · 9 off**, the no-memory answer, then
the restored **8 active · 1 off** counter.

## 1:11-1:20 — Compare

**Do:** click **Compare**. The modal shows Fresh / One memory / Full set. The one-memory column defaults to the best match for the question.

**Say:**
> "Compare runs the same question against no memory, one memory, and the full set, side by side. The store is not modified."

**Point at:** the question-aware default (`m-ck-2-2` for the pagination
question), the three answers, and their paths. The full-set column includes the
superseded memory by design, so it reports the conflict that the switches
prevent.

## 1:20-1:35 — MCP closes the loop

**Do:** switch off the import error note in the UI ("The nightly import failed because timestamps were parsed as local time"), then switch to a terminal and run:

```bash
.venv\Scripts\python.exe scripts\mcp_smoke.py --question "Why did the nightly import fail?"
```

The server returns **6 active memories for `main`** and the answer uses only the retry decision.

**Say:**
> "Here is the same store through MCP. I switch off the import error note. The server now returns six active memories for main, and the nightly-import answer only has the retry decision. Inactive memories never reach the agent."

**Point at:** `active for main: 6`, the six listed paths, and `used: 1` with only
the retry memory.

## 1:35-1:44 — Close

**Screen:** the UI again, back at the palace note, full graph closed. The import
note is switched back on so the closing counter reads **8 active · 1 off**.

**Say:**
> "Relate keeps the graph in one file. The UI and the MCP server open it per request. Memory Dial: context you can switch."

## 1:44-1:58 — End card: scope of this demo

**Screen:** a static card in the app's dark palette: **A demo, not a product yet.**

**Say:**
> "Memory Dial is a demo. The switch is real, but it runs on a fixture. Next: live capture from Claude Code and opencode, per-host switches, and a one-line install."

**Point at:** the three numbered items — **Live capture**, **Per-host switches**,
**One-line install** — and the footer line *fixture · 9 memories · 8 active · 1
superseded*.

The card is appended after recording; it is not part of the Playwright run, so a
fresh `record_demo.py` take ends at the previous close and needs the card added
again.

## Fallbacks

- If the browser confirm blocks recording, press Enter to accept; the banner is the point.
- If the recording starts on a dirty store, run `scripts/build_store.py` and reload before the take.
- If port 8765 is busy, use `--port 8766` and update the URL.
- If MCP output is slow, run `scripts/mcp_smoke.py` once before recording to warm the interpreter, then reset the store.
- If Undo expires, reset again and click Undo within 30 seconds; the store is unaffected either way.
- Do not edit the store during recording; the UI reads it per request, and a half-written demo is worse than a retake.

## Pre-record checklist

- [ ] `scripts/build_store.py` run; status reads 8 active / 1 off.
- [ ] `python -m pytest -q` passes.
- [ ] `python scripts/verify.py` passes.
- [ ] UI open at 127.0.0.1:8765, no console errors.
- [ ] Full graph opens; all 39 labels are present and non-overlapping at the recording size.
- [ ] Terminal font large enough to read the MCP output.
- [ ] Notifications off; browser zoom 100%.
