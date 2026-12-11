# Devpost submission copy

## Project name

Memory Dial

## Tagline

A coding agent's memory as a graph you can switch.

## Demo video

[Memory Dial - 1:58 demo](https://github.com/iahmedak/relate-neo4j-hackathon/blob/main/docs/demo.mp4) (also committed at `docs/demo.mp4`).

## Live demo

<https://relate-neo4j-hackathon.vercel.app/> - the same store and UI, hosted read-only. UI toggles reset when the deployment cold-starts; the committed `data/memory-dial.rl` is the canonical state.

## Project media

- `docs/thumbnail.png` (1280x720) - YouTube custom thumbnail.
- `docs/thumbnail-3x2.png` (1500x1000) - Devpost project thumbnail; the 16:9 version is center-cropped there.
- `docs/screenshot.png`, `docs/full-graph.png` - gallery images.

## Inspiration

Coding agents accumulate context the way a desk accumulates paper: decisions, error notes, facts, and the reasons behind commits. Most agent memory is all-or-nothing. Either the agent carries every stale decision into the next session, or you clear the session and lose the context that was still good.

We wanted memory to behave like a mixing desk, not a hard drive. Every memory should have a switch. Turning one off should be visible, reversible, and should change what the agent can actually use.

## What it does

Memory Dial is a local graph of a coding agent's working history. It models sessions, checkpoints, memories, commits, files, skills and agents in one Relate file.

- **Every memory has an on/off switch.** The node stays in the graph either way; switched-off memories are dimmed, not deleted.
- **Answers show their paths first.** The answer leads with active memories as path cards, `memory -> checkpoint -> session -> agent`; click one and the map draws only that path. The full seven-column graph is one button away.
- **The graph stays readable at every size.** The full graph has labeled columns for agents, sessions, skills, checkpoints, memories, commits and files, with all 39 node labels visible. It stacks to a single column on narrow screens instead of shrinking into a hairball.
- **Superseded decisions stay visible.** The newer decision is linked with `SUPERSEDES`. Turn both on and the answer reports the conflict instead of hiding it.
- **Reset is non-destructive.** Reset all switches every memory off and writes an `Event` node. Nothing is deleted. The Undo banner restores the previous active set, and the reset-recover query counts the memories that still exist.
- **Compare three context sets.** Fresh (nothing on), the best-matching memory on, and the full set run side by side with their answers and paths. The store is not modified.
- **The MCP server enforces the same boundary.** `list_active_memories` and `answer_from_memory` return only active memories in the agent's scope. A memory switched off in the UI cannot reach the agent through tools.
- **Agent scope is a graph relationship.** A reviewer subagent sees its own memory plus the main agent's; the main agent cannot see the reviewer's.

The fixture is small and inspectable: 3 sessions, 9 checkpoints, 9 memories (8 active, 1 superseded), 7 real commits in a git bundle, 6 files, 3 skills and 2 agents.

## How we built it

Relate runs embedded through the `relate-db` Python package, in **single-file** mode. The persistent store is `data/memory-dial.rl`, about 60 KB, committed to the repo.

The UI is a stdlib Python HTTP server plus vanilla HTML/CSS/JS. There is no Node build and no external assets. The center of the page is the answer path; the map below shows only the selected memory's provenance, and the full graph opens in a modal on a fixed seven-column layout. The same store always draws the same picture, and all 39 labels fit without overlap. Every request opens and closes its own Relate connection, which keeps the file portable and avoids a long-held writer lock.

The seven Cypher queries are checked-in files:

1. active memories in an agent's scope
2. why a commit exists
3. reset and recover (proof that nothing was deleted)
4. skill dependency
5. time travel over the event sequence
6. supersession chains, walking `SUPERSEDES*1..5` so a decision can be replaced more than once
7. memory lineage, walking `FROM|HAS*2..4` to find what was decided around a memory

Queries 6 and 7 are variable-length: the hop count is discovered at query time, and the returned rows carry it, so depth is checked rather than assumed.

The MCP server uses `mcp==2.3.0` and exposes five read-only tools over stdio. The answer engine is deterministic: keyword overlap over active memories, thresholded and capped, ordered by score then creation time. No model call, no API key, so the effect of a switch is reproducible.

The fixture generator builds a real git history and a JSONL session log, then the importer resolves every commit SHA against the bundle. "Why this commit?" is a real join, not a mock.

## Challenges

- **Relate is young and fast-moving.** The CLI on PATH was 1.3.0 while the Python package was 1.5.0, and MCP 2.x renamed `FastMCP` to `MCPServer`. We pinned both and wrote against the Python API so the project does not depend on a globally installed CLI.
- **Cypher differences.** `ORDER BY` on a variable not in the `RETURN` failed in query 4, and comments at the top of a `.cypher` file are fine in the CLI but not when the file is passed straight to the Python parser. We kept the query files clean and documented the parameters.
- **Non-destructive reset is easy to claim and easy to get wrong.** The implementation writes an `Event` with `AFFECTED` edges carrying `active_after`, and the verifier checks both "0 active" and "9 memories still exist" after a reset.
- **Making the switch observable.** A toggle that only changes a color is a dashboard. We made the answer, the used count, the paths, the graph dimming and the MCP listing all read the same `active` property.

## Accomplishments

- A working end-to-end loop: fixture → Relate store → UI switch → answer change → MCP result change.
- A reset that provably deletes nothing, with an undo path and a query that proves it.
- A three-way answer comparison that makes the marginal value of one memory visible.
- 30 tests and a 22-check verifier that run against a temporary copy of the store.
- A committed `.rl` file a judge can open without running an import.

## What we learned

- The interesting part of agent memory is not storage; it is **boundaries**. Which memories is the agent allowed to use right now, and who decided that?
- Supersession belongs in the graph as a relationship, not in a boolean. Keeping the old node lets you show the conflict, travel back in time, and explain why a commit happened.
- MCP is a strong product surface because it forces the question: is the switch real, or only in the UI? Ours reads the same property.

## What's next

- Import a real coding-agent transcript instead of the fixture.
- Add semantic retrieval alongside the lexical scorer, while keeping paths and the active-set filter.
- Scope memories by repository and branch, not only by agent.
- Add a "why is this off?" view that walks the supersession and event history for one memory.

## Built with

Python 3.12, Relate by Neo4j (`relate-db==1.5.0`, single-file mode), MCP (`mcp==2.3.0`), Cypher, vanilla HTML/CSS/JS, pytest, git.

## Try it

```bash
git clone https://github.com/iahmedak/relate-neo4j-hackathon.git
cd relate-neo4j-hackathon
uv venv --python 3.12
uv pip install -r requirements-dev.txt   # runtime deps + pytest

# Windows:
.venv\Scripts\python.exe scripts\build_store.py   # optional: data/ is committed
.venv\Scripts\python.exe -m memdial.app --open
# macOS / Linux: use .venv/bin/python for both lines
```

Verify the claims:

```bash
.venv\Scripts\python.exe -m pytest -q        # 30 tests
.venv\Scripts\python.exe scripts\verify.py   # 22 checks
```

Then connect the MCP server:

```bash
.venv\Scripts\python.exe scripts\mcp_smoke.py --question "Why did the nightly import fail?"
```

Repo: <https://github.com/iahmedak/relate-neo4j-hackathon>

## Submission checklist

- [x] Public GitHub repo: <https://github.com/iahmedak/relate-neo4j-hackathon>
- [x] Topic `relate` added (plus `relate-neo4j-hackathon`)
- [x] Persistent store committed: `data/memory-dial.rl`
- [x] Working code: 30 tests, 22-check verifier, MCP stdio smoke test
- [x] Demo video committed: `docs/demo.mp4` (1 minute 58 seconds)
- [x] README states the Relate mode (single file) and why
- [x] Live demo: <https://relate-neo4j-hackathon.vercel.app/>
- [ ] Log in at <https://relate.devpost.com/>, create the project, paste this copy, and submit before **Dec 11, 2026, 6:00 PM PST** (Dec 12, 7:30 AM GMT+5:30).

If Devpost will not accept the GitHub blob URL for the video, upload `docs/demo.mp4` to YouTube and use that URL in the video field.
