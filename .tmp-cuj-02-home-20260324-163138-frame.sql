SELECT COUNT(*) AS dropped_frame_count
FROM actual_frame_timeline_slice
WHERE present_type = 'Dropped Frame';
