# Research notes

Collected 2026-12-03 for the Relate by Neo4j Hackathon ("Context, connected").

## Primary sources

- Hackathon overview and requirements: <https://relate.devpost.com/>
- Rules (dates, eligibility, Relate use): <https://relate.devpost.com/rules>
- Project gallery: <https://relate.devpost.com/project-gallery>
- Announcement post: <https://neo4j.com/blog/graph-database/announcing-the-relate-by-neo4j-hackathon-2026-build-ai-agents-on-an-embedded-graph-database/>
- Relate site and docs: <https://relatedb.ai>, <https://relatedb.ai/docs/get-started/install>
- Relate source: <https://github.com/relatedb/relate>
- Python client reference: installed `relate-db==1.5.0`, plus the local Relate skill at `~/.config/opencode/skills/relate/`

Deadline confirmed: **Friday, December 11, 2026, 6:00 PM PST**. Target submission: December 10.

Required for entry: public GitHub repo tagged **`relate`** (recommended also `relate-neo4j-hackathon`), persistent store committed, working code with Relate actually running, a 1–2 minute demo video, and a README that states the Relate mode and why.

## Gallery review

Reviewed the Devpost gallery pages 1–6 on 2026-12-03 (157 entries at the time). The closest entries to this project:

| Entry | What it does | Overlap |
| --- | --- | --- |
| **Supersede — revision-aware memory for AI agents** | Agents answer from outdated documents; knows which revision is in force, on Relate. | Supersession of stale context. |
| **CrossCheck** | Agent memory that flags stale and contradictory context in one Relate file. | Conflict detection over agent memory. |
| **GraphMemo** | Persistent, graph-shaped memory for MCP agents. | Graph memory exposed over MCP. |
| **GraphMemory** | Persistent graph memory for AI agents; teach in one session, recall across sessions. | Session-to-memory graph, MCP. |
| **SpecGraph** | Traceability graph for agentic development: requirement → task → code → test → commit. | Coding-session provenance graph. |
| **Paper Trail** | Point at a line of code to find the agent that wrote it, the instruction and the session. | Session/commit provenance. |
| **Precedent / Patch Precedent** | Architecture decisions still in force; warns agents before they build on overruled rules. | Decision memory for coding agents. |
| **DuolaWork Decision Graph** | Change-impact graph connecting requirements, drafts, reviews and acceptance. | Decision/impact graph. |

Several entries cover adjacent ground, so the difference has to be explicit rather than implied.

## Difference statement

Memory Dial is **not revision management and not only conflict detection**. It is a manual control surface for an agent's context:

1. **Per-memory switches.** Every memory can be turned on or off independently; the graph keeps the node either way. Supersede and Precedent decide what is in force; Memory Dial lets the human compose the active set and immediately see the effect.
2. **Non-destructive reset with undo.** Reset switches everything off, writes an `Event`, and deletes nothing. `03_reset_recover.cypher` proves the memories still exist. This is a stronger claim than "we keep history": the reset itself is auditable and reversible.
3. **Fresh / one / full comparison.** The Compare panel runs the same question against three temporary active sets and shows the answers and paths side by side. That makes the marginal contribution of a single memory visible.
4. **The MCP server reads the same switch.** The UI is not a debugger bolted onto a separate agent path: `list_active_memories` and `answer_from_memory` return only `Memory.active = true` in the agent's scope.
5. **Paths on every answer.** Each answer carries `memory -> checkpoint -> session -> agent`, so the provenance is inspectable, not just cited as a document title.

The closest honest comparison is Supersede (revision-aware memory) plus CrossCheck (stale/contradictory context) plus a manual switchboard. None of the reviewed entries combined per-memory switches, non-destructive reset/undo, three-way answer comparison and an active-only MCP surface in one coding-agent memory graph.

## Deliberate scope

- No LLM in the answer path. The answer is deterministic lexical matching over active memories, so the demo is reproducible and offline. The product claim is about context boundaries, not generation quality.
- No live agent integration. The fixture is a synthetic session log around a real git bundle; importing a real transcript is future work.
- Local single-user UI. No auth, no multi-tenant deployment.
- `relate-db==1.5.0` pinned in `requirements.txt`; MCP pinned to `2.3.0` because 2.x renamed `FastMCP` to `MCPServer`.

## Submission checklist

- [x] Public repo (to create) with README covering use case, Relate mode and why, setup, data location.
- [ ] GitHub topics `relate` and `relate-neo4j-hackathon`.
- [x] Persistent store committed: `data/memory-dial.rl`.
- [x] Working code: UI, MCP server, seven queries, tests.
- [ ] 1–2 minute demo video.
- [x] Fixture-only data; no private transcripts.
