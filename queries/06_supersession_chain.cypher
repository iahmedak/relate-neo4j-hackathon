// Query 6: supersession chain (variable-length path).
//
// A decision can be replaced more than once. Follow SUPERSEDES any number of
// hops to recover the whole lineage, newest first, and see which links are
// still live. A fixed-length join would only ever show one replacement.
//
// Params: $id (memory id) — optional anchor. Omit to return every chain.

MATCH p = (newer:Memory)-[:SUPERSEDES*1..5]->(older:Memory)
WHERE $id IS NULL OR newer.id = $id OR older.id = $id
WITH p, newer, older, length(p) AS hops
RETURN newer.id                 AS superseded_by,
       newer.text               AS newer_text,
       newer.active             AS newer_active,
       older.id                 AS replaces,
       older.text               AS older_text,
       older.active             AS older_active,
       hops,
       [n IN nodes(p) | n.id]   AS chain
ORDER BY hops DESC, superseded_by
