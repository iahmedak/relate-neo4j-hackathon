// Query 1: active memories an agent may use.
//
// Scope rule: an agent sees memories scoped to itself and to its parent.
// A main agent (parent_id = null) sees only its own scope.
//
// Params: $agent_id (string)

MATCH (a:Agent {id: $agent_id})
WITH a, coalesce(a.parent_id, a.id) AS parent_id
MATCH (m:Memory)-[:SCOPED_TO]->(owner:Agent)
WHERE m.active = true
  AND owner.id IN [a.id, parent_id]
MATCH (m)-[:FROM]->(ck:Checkpoint)<-[:HAS]-(s:Session)
RETURN m.id            AS memory_id,
       m.kind          AS kind,
       m.text          AS text,
       ck.id           AS checkpoint_id,
       ck.summary      AS checkpoint,
       s.id            AS session_id,
       s.title         AS session,
       owner.id        AS agent
ORDER BY m.created_at, m.id
