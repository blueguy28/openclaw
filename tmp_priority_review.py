from perfetto.trace_processor import TraceProcessor, TraceProcessorConfig
from pathlib import Path

TRACES = [
    ('2026-04-09 video', Path('/home/user/.openclaw/workspace/captures/camera-video-perfetto-20260409T074827Z/camera-video-perfetto-20260409T074827Z.perfetto-trace')),
    ('2026-04-06 launch', Path('/home/user/.openclaw/workspace/perfetto_traces/cuj-11-camera-20260406T055747Z.perfetto-trace')),
]
config=TraceProcessorConfig(bin_path='/home/user/.openclaw/workspace/bin/trace_processor')

# SQL helper fragments
THREAD_METRIC = """
WITH target AS (
  SELECT utid, tid, COALESCE(thread.name, process.name) AS thread_name, process.name AS proc_name, process.pid AS pid
  FROM thread JOIN process USING(upid)
  WHERE {where}
),
s AS (
  SELECT t.tid, t.thread_name, t.proc_name, t.pid,
         COUNT(*) AS sched_slices,
         ROUND(SUM(sched.dur)/1e6,3) AS running_ms,
         MIN(sched.priority) AS min_prio,
         MAX(sched.priority) AS max_prio,
         COUNT(DISTINCT sched.priority) AS distinct_prio
  FROM target t JOIN sched ON sched.utid=t.utid
  GROUP BY t.tid, t.thread_name, t.proc_name, t.pid
),
ts AS (
  SELECT t.tid,
         ROUND(SUM(CASE WHEN state='Running' THEN dur ELSE 0 END)/1e6,3) AS state_running_ms,
         ROUND(SUM(CASE WHEN state IN ('R','R+') THEN dur ELSE 0 END)/1e6,3) AS runnable_ms,
         ROUND(SUM(CASE WHEN state IN ('D','DK','DW','Dk','Ds','Dp') THEN dur ELSE 0 END)/1e6,3) AS unintr_ms,
         ROUND(SUM(CASE WHEN state IN ('S','S+') THEN dur ELSE 0 END)/1e6,3) AS sleep_ms
  FROM target t JOIN thread_state ON thread_state.utid=t.utid
  GROUP BY t.tid
)
SELECT s.*, ts.state_running_ms, ts.runnable_ms, ts.unintr_ms, ts.sleep_ms
FROM s LEFT JOIN ts USING(tid)
ORDER BY running_ms DESC;
"""

PRIO_HIST = """
WITH target AS (
  SELECT utid, tid, COALESCE(thread.name, process.name) AS thread_name, process.name AS proc_name
  FROM thread JOIN process USING(upid)
  WHERE {where}
)
SELECT t.tid, t.thread_name, sched.priority, ROUND(SUM(sched.dur)/1e6,3) AS run_ms
FROM target t JOIN sched ON sched.utid=t.utid
GROUP BY t.tid, t.thread_name, sched.priority
ORDER BY t.tid, run_ms DESC;
"""

QUERIES = {
 'camera_main': "process.name='com.sec.android.app.camera' AND thread.is_main_thread=1",
 'camera_render': "process.name='com.sec.android.app.camera' AND thread.name='RenderThread'",
 'surface_main': "process.name='/system/bin/surfaceflinger' AND thread.tid=process.pid",
 'surface_renderengine': "process.name='/system/bin/surfaceflinger' AND thread.name='RenderEngine'",
 'system_launch': "process.name='system_server' AND thread.name IN ('ActivityManager','android.anim','CameraService_w')",
 'system_renderthread': "process.name='system_server' AND thread.name='RenderThread'",
 'cameraserver': "process.name='/system/bin/cameraserver'",
 'camera_provider': "process.name LIKE '%camera.provider%'",
 'camera_binders': "(process.name='com.sec.android.app.camera' OR process.name='/system/bin/cameraserver' OR process.name='/system/bin/surfaceflinger' OR process.name='system_server') AND thread.name LIKE 'binder:%'",
}

for label, trace in TRACES:
    print('\n'+'='*80)
    print(label, trace)
    with TraceProcessor(trace=str(trace), config=config) as tp:
        for name, where in QUERIES.items():
            print(f'\n## {name}')
            try:
                rows=list(tp.query(THREAD_METRIC.format(where=where)))
                for r in rows[:20]:
                    print(dict(r.__dict__))
            except Exception as e:
                print('ERR metric', e)
            try:
                rows=list(tp.query(PRIO_HIST.format(where=where)))
                print('prio_hist_top:')
                for r in rows[:40]:
                    print(dict(r.__dict__))
            except Exception as e:
                print('ERR hist', e)
        print('\n## relevant counters')
        for q in [
            "SELECT id,name FROM process_counter_track WHERE lower(name) LIKE '%priority%' OR lower(name) LIKE '%prio%' ORDER BY name LIMIT 50",
            "SELECT id,name FROM thread_counter_track WHERE lower(name) LIKE '%priority%' OR lower(name) LIKE '%prio%' ORDER BY name LIMIT 50",
        ]:
            for r in tp.query(q): print(dict(r.__dict__))
