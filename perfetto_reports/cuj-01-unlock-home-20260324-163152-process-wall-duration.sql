SELECT process.name, thread.name AS thread_name, slice.name AS slice_name, ROUND(SUM(slice.dur)/1e6, 3) AS total_ms, COUNT(*) AS slice_count
FROM slice
JOIN thread_track ON slice.track_id = thread_track.id
JOIN thread USING(utid)
LEFT JOIN process USING(upid)
GROUP BY process.name, thread.name, slice.name
ORDER BY total_ms DESC;
