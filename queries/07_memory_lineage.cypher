// Query 7: nearby memory lineage (variable-length path).
//
// "What else was decided around this?" walks out from a memory through its
// checkpoint and session to other memories, without knowing the depth in
// advance: same checkpoint is 2 hops, a sibling checkpoint in the same
// session is 4. This is the associative recall that a fixed join cannot
// express.
//
// Params: $id (memory id)

MATCH p = (m:Memory {id: $id})-[:FROM|HAS*2..4]-(other:Memory)
WHERE other.id <> m.id
WITH p, m, other, length(p) AS hops
RETURN m.id                                             AS memory_id,
       m.text                                           AS memory_text,
       other.id                                         AS nearby_id,
       other.text                                       AS nearby_text,
       other.kind                                       AS nearby_kind,
       other.active                                     AS nearby_active,
       hops,
       [n IN nodes(p) WHERE n:Checkpoint | n.id]        AS via_checkpoints,
       [n IN nodes(p) WHERE n:Session | n.id]           AS via_sessions
ORDER BY hops, nearby_id
