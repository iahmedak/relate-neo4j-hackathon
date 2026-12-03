// Query 3: reset and recover.
//
// Finds the newest reset event, counts the memories it affected, and proves
// they still exist. A reset never deletes a Memory node.
//
// Params: none

MATCH (e:Event {kind: 'reset'})
WITH e
ORDER BY e.seq DESC
LIMIT 1
MATCH (e)-[a:AFFECTED]->(m:Memory)
RETURN e.id                              AS event_id,
       e.at                              AS reset_at,
       e.note                            AS note,
       count(m)                          AS memories_still_exist,
       sum(CASE WHEN m.active THEN 1 ELSE 0 END) AS active_now,
       collect(m.id)[0..4]               AS sample_ids
