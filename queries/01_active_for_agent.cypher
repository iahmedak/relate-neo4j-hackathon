// Query 1: active memories an agent may use.
//
// Scope rule: an agent sees memories scoped to itself and to its parent.
// A main agent (parent_id = null) sees only its own scope. The same rule is
// implemented in memdial/ops.py:scope_ids and ui/app.js:agentScope; keep the
// three in sync. The store has a one-level hierarchy today.
//
// Params: $agent_id (string)

MATCH (a:Agent {id: $agent_id})
WITH a, coalesce(a.parent_id, a.id) AS parent_id
MATCH (m:Memory)-[:SCOPED_TO]->(owner:Agent)
WHERE m.active = true
  AND owner.id IN [a.id, parent_id]
MATCH p = (m)-[:FROM]->(ck:Checkpoint)<-[:HAS]-(s:Session)
RETURN m.id            AS memory_id,
       m.kind          AS kind,
       m.text          AS text,
       ck.id           AS checkpoint_id,
       ck.summary      AS checkpoint,
       s.id            AS session_id,
       s.title         AS session,
       owner.id        AS agent,
       [n IN nodes(p) | n.id] AS path_ids
ORDER BY m.created_at, m.id
