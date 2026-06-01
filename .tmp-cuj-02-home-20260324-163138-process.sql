SELECT process.name, SUM(dur)/1e9 AS wall_duration_s
FROM sched
JOIN thread USING(utid)
JOIN process USING(upid)
GROUP BY process.name
ORDER BY wall_duration_s DESC;
