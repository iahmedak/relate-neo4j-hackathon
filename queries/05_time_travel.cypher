// Query 5: time travel.
//
// Which memories were active at $at? A memory starts active at creation.
// The latest AFFECTED event at or before $at wins; if there is none, the
// memory is still active. Events are ordered by their monotonic seq.
//
// Params: $at (ISO-8601 string, e.g. "2026-11-25T00:00:00Z")

MATCH (m:Memory)
WHERE m.created_at <= $at
OPTIONAL MATCH (e:Event)-[a:AFFECTED]->(m)
WHERE e.at <= $at
WITH m, e, a
ORDER BY e.seq DESC
WITH m, collect(a.active_after) AS flags
RETURN m.id                          AS memory_id,
       m.text                        AS text,
       m.active                      AS active_now,
       coalesce(flags[0], true)      AS active_at
ORDER BY m.id
