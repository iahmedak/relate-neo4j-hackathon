# Memory Dial

A coding agent's memory as a graph you can switch: turn one memory off, ask again, and see the answer and its source path change.

Memory Dial is a local, single-file [Relate by Neo4j](https://relatedb.ai) graph of an agent's working history. Every decision, fact and error note has an on/off switch. The agent reads through an MCP server that only returns memories that are switched on, so the dial is not a visualization: it is the context boundary.

![Memory Dial UI](docs/screenshot.png)

[Live demo](https://relate-neo4j-hackathon.vercel.app/) · [Full graph](docs/full-graph.png) · [Watch the 1:58 demo](docs/demo.mp4) · [Demo script](docs/demo-script.md)

## For judges (60 seconds)

- **Watch:** [the demo](docs/demo.mp4) — full graph 0:00 · answer paths 0:13 · nearby paths 0:26 · switch 0:36 · conflict 0:46 · reset/undo 0:59 · compare 1:11 · MCP 1:20 · end card 1:44.
- **Run:** [setup](#setup-and-run) needs Python 3.12 and no database server, API key or Node build.
- **Test the claim:** ask the first question, switch off **Use cursor pagination**, and watch the answer, path and graph change. Then run `scripts/mcp_smoke.py`; the same store returns one fewer active memory.
- **Verify:** `pytest -q` (30 tests) and `scripts/verify.py` (22 checks) both run against a temporary copy of the committed store.

## Use case

Coding agents accumulate context across sessions: why pagination changed, which error was fixed, which middleware is legacy. That context is usually all-or-nothing. Either the agent remembers everything, including stale decisions, or you clear the session and lose the good parts too.

Memory Dial makes memory **selective and inspectable**:

- **Switch a memory off** and the next answer stops using it. The graph node stays, dimmed.
- **Reset all memories** switches everything off and writes an event. Nothing is deleted; Undo restores the previous set.
- **Every answer shows its paths**: `memory -> checkpoint -> session -> agent`, so you can see which part of the history produced it.
- **Superseded memories stay in the graph.** The newer decision is linked with `SUPERSEDES`, and turning both on surfaces the conflict instead of hiding it.
- **The MCP server enforces the same active set.** A switched-off memory cannot reach the agent through tools.
- **The UI is a memory palace.** An Obsidian-style vault (ribbon, explorer, note pane, inspector, status bar) over Serena-style hierarchy: session = wing, checkpoint = room, memory = note (`session/checkpoint/memory.md`). Each note shows frontmatter properties, `[[wikilink]]` provenance, and its own on/off switch; the Relate graph behind it is one click away in the full graph view.

The relationships that matter are *provenance* (which checkpoint and session produced a memory), *scope* (which agent may use it), *supersession* (which decision replaced which), and *effect* (which commit a memory informed).

## How it uses Relate

- **Mode: single file.** The persistent store is [`data/memory-dial.rl`](data/memory-dial.rl), about 60 KB.
- **Why this mode:** judges can clone the repo and open the exact graph without a server or import step; the demo is one file to inspect, copy or reset; Relate's embedded transactions make "switch off, write an event, keep the node" atomic. The Python package opens the file per request, so the UI and the MCP server can share it without holding a writer lock.
- **What the graph models:**

```
(Session)-[:HAS]->(Checkpoint)-[:FROM]<- (Memory)-[:SCOPED_TO]->(Agent)
(Memory)-[:INFORMED]->(Commit)-[:IN]->(Session)
(Commit)-[:CHANGED]->(File)
(Session)-[:USED_SKILL]->(Skill)
(Memory)-[:SUPERSEDES]->(Memory)
(Event)-[:AFFECTED {active_after}]->(Memory)
```

`Memory.active` is the switch. `Memory.created_at` plus `Event.seq` make the time-travel query possible. `Agent.parent_id` defines scope: a subagent sees its own memories plus its parent's, and the main agent does not see the subagent's.

The graph is built from a deterministic fixture, not live user data: 3 coding sessions, 9 checkpoints, 9 memories (8 active, 1 superseded), 7 real commits in a git bundle, 6 files, 3 skills and 2 agents. The commit history is real: the importer clones the bundle and resolves every SHA, so "why this commit?" is a real join, not a mock.

## Setup and run

Prerequisites: Python 3.12 (the `relate-db` wheels target it), [uv](https://docs.astral.sh/uv/) or a standard `venv`, and `git` on `PATH` for the fixture bundle. No Node build, no database server, no API key.

```bash
# 1. environment
uv venv --python 3.12
uv pip install -r requirements.txt

# 2. rebuild the committed store from the fixture (optional; it is already in data/)
#    Windows:
.venv\Scripts\python.exe scripts\build_store.py
#    macOS / Linux:
.venv/bin/python scripts/build_store.py

# 3. run the UI
#    Windows:
.venv\Scripts\python.exe -m memdial.app --open
#    macOS / Linux:
.venv/bin/python -m memdial.app --open
```

Open <http://127.0.0.1:8765>. The UI serves itself; there is no separate frontend build.

For the tests and verifier, install the dev requirements as well: `uv pip install -r requirements-dev.txt` (pytest).

Without `uv`, a normal virtual environment works:

```bash
python3.12 -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
# for tests:
pip install -r requirements-dev.txt
```

### Verify

```bash
.venv\Scripts\python.exe -m pytest -q          # 30 tests
.venv\Scripts\python.exe scripts\verify.py     # 22 demo-invariant checks
```

`verify.py` works on a temporary copy: it resets, proves nothing was deleted, undoes the reset, and runs all seven Cypher files.

### Connect an MCP host

The server speaks stdio and opens the store read-only for every tool call.

```json
{
  "mcpServers": {
    "memory-dial": {
      "command": "C:\\absolute\\path\\to\\memory-dial\\.venv\\Scripts\\python.exe",
      "args": ["-m", "memdial.mcp_server"],
      "cwd": "C:\\absolute\\path\\to\\memory-dial"
    }
  }
}
```

On macOS/Linux use `.venv/bin/python`. Tools:

| Tool | What it returns |
| --- | --- |
| `list_active_memories(agent)` | Active memories in scope, each with its source path |
| `answer_from_memory(question, agent)` | A deterministic answer built only from active memories, with paths |
| `memory_status()` | Counts of active, inactive and scoped memories |
| `why_commit(sha)` | Active memories recorded as informing a commit |
| `memory_at_time(at)` | Which currently active memories were active at an ISO-8601 instant |

Try `answer_from_memory` before and after switching a memory off in the UI. The MCP result changes because the filter is the same `Memory.active` property.

### Ask without the UI

```bash
.venv\Scripts\python.exe -c "from memdial import db, ask; c=db.connect(read_only=True); print(ask.answer(c, 'Why did the nightly import fail?')['answer']); c.close()"
```

## Where the data lives

- **Store:** [`data/memory-dial.rl`](data/memory-dial.rl) — committed, single file, inspectable with the Relate CLI or Python package.
- **Fixture source:** [`fixture/sessions.jsonl`](fixture/sessions.jsonl), [`fixture/sample_repo.bundle`](fixture/sample_repo.bundle) and the generator [`fixture/make_fixture.py`](fixture/make_fixture.py).
- **Working clone:** `fixture/.work/sample-repo` is generated on import and ignored by git.
- **Rebuild:** `scripts/build_store.py` deletes and recreates only the store, from the committed fixture.

Inspect it directly:

```bash
relate --database data/memory-dial.rl -c "MATCH (m:Memory) RETURN m.id, m.active, m.kind ORDER BY m.id"
```

The CLI is optional and may be a different version from the pinned Python package; the app itself only uses `relate-db`.

## The seven queries

Each file in [`queries/`](queries/) is a documented, runnable Cypher query. They are used by the app, the MCP server and the tests.

| File | Question | Params |
| --- | --- | --- |
| `01_active_for_agent.cypher` | Which active memories may this agent use, and where did they come from? | `agent_id` |
| `02_why_commit.cypher` | Which memories informed this commit? | `sha` |
| `03_reset_recover.cypher` | What did the last reset affect, and do those memories still exist? | none |
| `04_skill_dependency.cypher` | Which sessions used a skill, and what memories did they produce? | `skill` |
| `05_time_travel.cypher` | Which memories were active at a given instant? | `at` |
| `06_supersession_chain.cypher` | How many times was this decision replaced? (`SUPERSEDES*1..5`) | `id` (optional) |
| `07_memory_lineage.cypher` | What else was decided around this memory? (`FROM\|HAS*2..4`) | `id` |

Queries 6 and 7 are **variable-length path** queries: the number of hops is not known when the query is written. Older decisions can be replaced repeatedly, and "nearby" memories are two hops away inside one checkpoint but four hops away across checkpoints in the same session. Relate returns the hop count and the nodes actually traversed, so the UI and the verifier can check the depth rather than assume it.

## Demo (1 minute 58 seconds)

The recorded walkthrough is [`docs/demo.mp4`](docs/demo.mp4). The short version:

1. **Open on the full graph.** The seven-column map shows all 39 nodes: three sessions, nine checkpoints, nine memories, seven commits, six files, three skills and two agents. The superseded memory is still present.
2. **Ask "How should the export endpoint paginate large results?"** The answer leads with two path cards. Each card is `memory -> checkpoint -> session -> agent`, so the provenance is visible before the prose.
3. **Read the nearby memories.** The note's Nearby row lists 2-hop and 4-hop paths found by [`07_memory_lineage.cypher`](queries/07_memory_lineage.cypher); click a chip to open that note.
4. **Trace one path.** Click a path card and the mini map below draws only that memory's path: `m-ck-2-1 -> ck-2 -> ses-export -> main`.
5. **Switch off the cursor decision.** The answer falls back to the 500-row cap; the path changes and the node dims but stays in the graph. Switch it back on.
6. **Switch on the superseded offset decision.** The answer now flags the conflict: `m-ck-2-1 supersedes m-ck-1-1`, both paths visible. Switch it back off.
7. **Reset all memories.** 0 active, "Nothing is deleted", Undo banner. Ask again: no memory path. Undo restores the previous set.
8. **Open Compare.** Fresh / one memory / full set side by side, with the question-aware memory preselected and the answer difference and paths.
9. **Switch off the import error note, then call MCP.** `list_active_memories` drops to 6 for `main` and the nightly-import answer only has the retry decision. Inactive memories never reach the agent.

The full narration and fallback plan are in [`docs/demo-script.md`](docs/demo-script.md). The submission copy is in [`docs/devpost.md`](docs/devpost.md).

## Project layout

```
memdial/
  db.py             paths and per-request connections
  import_fixture.py fixture sessions, checkpoints, commits, files, skills, agents
  extract.py        visible rules: Decision:, Fact:, Error:, Supersedes:
  ops.py            toggle, reset, restore, events, graph, time travel
  ask.py            deterministic answer composer, paths, conflict detection
  mcp_server.py     active-only MCP tools
  app.py            stdlib HTTP server and JSON API
ui/                 vanilla HTML/CSS/JS, answer-path hero, selected-path map, full-graph modal
queries/            seven documented Cypher queries (two variable-length)
fixture/            deterministic fixture + real git bundle
scripts/            build_store, import, extract, verify, demo recorder
tests/              30 pytest tests
data/               committed .rl store
docs/               screenshot, demo video, demo script, Devpost copy
research/           sources and the gallery difference statement
```

## Design decisions

- **No model call in the answer path.** The demo answer is deterministic: keyword overlap over active memories, thresholded, capped at four, ordered by score then creation time. That makes the switch effect reproducible and keeps the project offline. The graph and MCP boundary are the point, not an LLM wrapper.
- **Reset is an event, not a delete.** `reset_all` sets `active = false` on every memory and creates `Event {kind: "reset"}` with `AFFECTED` edges carrying `active_after`. `03_reset_recover.cypher` counts the affected memories to prove they still exist. Undo writes a `restore` event and flips the previous set back on.
- **Supersession is a relationship.** The fixture's `Supersedes:` note creates `(new)-[:SUPERSEDES]->(old)` and switches the old memory off at import. Turning the old one back on is allowed, and the answer engine reports the conflict.
- **Scope is an agent hierarchy.** `main` has no parent; `reviewer` is a subagent. The MCP query allows `owner.id IN [agent, parent]`, so the reviewer sees its own memory plus main's, and main cannot see the reviewer's.
- **One file, one writer at a time.** Every HTTP request and every MCP tool call opens and closes its own connection. The UI serializes writes with a process lock. Nothing holds a long-lived writer, which keeps the `.rl` file portable.

## Limits

- The fixture is synthetic session text around a real git history. It is not a live agent integration.
- The answer engine is lexical, not semantic; it is deliberately small so the graph behavior is observable.
- The UI is a local demo server (`127.0.0.1`), not a multi-user deployment.
- `relate-db==1.5.0` is pinned; the Relate CLI on `PATH` may be a different version, but the app only uses the Python package.

## Credits

Built for the [Relate by Neo4j Hackathon](https://relate.devpost.com/) (theme: *Context, connected*). Relate is open source at [relatedb/relate](https://github.com/relatedb/relate); docs at [relatedb.ai](https://relatedb.ai). Fixture commits are generated locally and bundled in this repo. UI type is the system sans stack; no external assets are loaded.

MIT licensed. See [LICENSE](LICENSE).
