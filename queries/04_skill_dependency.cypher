// Query 4: skill dependency.
//
// Which sessions used a skill, and which memories those sessions produced.
// Memories reach their session through their source checkpoint.
//
// Params: $skill (string)

MATCH (s:Session)-[:USED_SKILL]->(k:Skill {name: $skill})
OPTIONAL MATCH (s)-[:HAS]->(ck:Checkpoint)<-[:FROM]-(m:Memory)
RETURN k.name                    AS skill,
       s.id                      AS session_id,
       s.title                   AS session,
       s.started_at              AS started_at,
       count(DISTINCT m)         AS memories,
       collect(DISTINCT m.id)    AS memory_ids
ORDER BY started_at
