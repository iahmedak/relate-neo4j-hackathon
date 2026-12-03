// Query 2: why this commit?
//
// Returns the memories recorded as informing a commit (INFORMED edges are
// written when an answer or a commit is explained), with the checkpoint and
// session they came from.
//
// Params: $sha (string)

MATCH (c:Commit {sha: $sha})<-[:INFORMED]-(m:Memory)-[:FROM]->(ck:Checkpoint)<-[:HAS]-(s:Session)
RETURN c.sha        AS sha,
       c.message    AS commit,
       m.id         AS memory_id,
       m.active     AS active,
       m.text       AS text,
       ck.id        AS checkpoint_id,
       ck.summary   AS checkpoint,
       s.id         AS session_id
ORDER BY m.id
