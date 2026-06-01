SELECT process.name, SUM(thread_state.dur)/1e9 AS total_thread_state_s
FROM thread_state
JOIN thread USING(utid)
JOIN process USING(upid)
GROUP BY process.name
ORDER BY total_thread_state_s DESC;
