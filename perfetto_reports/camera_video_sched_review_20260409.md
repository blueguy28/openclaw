# Perfetto CPU scheduling review

- Trace: `captures/camera-video-perfetto-20260409T074827Z/camera-video-perfetto-20260409T074827Z.perfetto-trace`
- Scenario: camera cold launch (`am start ... STILL_IMAGE_CAMERA`)
- Launch result from `run.log`: `TotalTime 184 ms`, `LaunchState COLD`
- Trace length: ~9962.9 ms

## Focus threads

### com.sec.android.app.camera main thread (tid 21675)
- Running: 208.6 ms
- Runnable wait (`R`) total: 17.8 ms across 674 slices
- Runnable avg / p95 / max: 0.026 / 0.046 / 3.329 ms
- State mix: `S` 7659.7 ms, `Running` 208.6 ms, `R` 17.8 ms, `D` 7.0 ms
- CPU placement: 106.4 ms on CPU6 + 89.7 ms on CPU7 (~94% of its run time on CPUs 6-7)

### camera RenderThread (tid 21699)
- Running: 86.6 ms
- Runnable avg / p95 / max: 0.037 / 0.121 / 0.963 ms
- State mix: mostly sleeping, with low runnable delay; no >1 ms outlier
- CPU placement spread across CPU7/6/4 first, not pinned to a small core

### CameraDeviceExe (tid 21757)
- Running: 23.1 ms
- Runnable avg / p95 / max: 0.092 / 0.394 / 3.532 ms
- A few ms-scale waits exist, but not sustained

### /system/bin/surfaceflinger main thread (tid 1953)
- Running: 686.7 ms
- Runnable avg / p95 / max: 0.018 / 0.037 / 0.365 ms
- State mix: `S` 7226.3 ms, `Running` 686.7 ms, `R` 29.9 ms
- Scheduler dispatch is very prompt for composition work

### system_server main thread (tid 2714)
- Running: 25.6 ms
- Runnable avg / p95 / max: 0.175 / 0.619 / 5.204 ms
- Mostly sleeping; one 5.2 ms outlier exists, but this is not on the camera UI thread

## Process-level CPU/core distribution

### com.sec.android.app.camera process total runtime: 980.1 ms
- CPU share: CPU7 16.8%, CPU6 15.4%, CPU2 15.0%, CPU1 15.0%, CPU0 12.0%, CPU4 10.0%, CPU5 8.0%, CPU3 7.8%
- The process as a whole is spread across all CPUs, but the UI main thread is strongly biased toward CPUs 6-7.

### /system/bin/cameraserver total runtime: 386.1 ms
- Mostly on CPUs 0-2 (~64.6% combined), little time on CPUs 6-7 (~5.7%)

### /system/bin/surfaceflinger total runtime: 1384.2 ms
- Distributed across CPUs 0-5, with no visible CPU6-7 usage in this trace slice

## Runnable-delay concentration inside camera process

Worst individual runnable waits in camera process:
- `Thread-14` max 4.077 ms
- `binder:21675_2` max 3.579 ms
- `CameraDeviceExe` max 3.532 ms
- camera main thread max 3.329 ms

Across the whole camera process:
- Runnable slices: 4590
- Avg runnable wait: 0.061 ms
- >=1 ms waits: 41 slices
- >=2 ms waits: 12 slices
- >=4 ms waits: 1 slice

This points to mostly short dispatch latency with a small number of isolated ms-scale waits.

## Frequency / cluster hint

Observed CPU frequency ranges:
- CPU0-5: 556.8 MHz to 2918.4 MHz
- CPU6-7: 1017.6 MHz to 3072.0 MHz

This strongly suggests CPUs 6-7 are the higher-performance cluster, and the camera main thread already lands there for most of its running time.

## Conclusion

From a CPU scheduling perspective, this trace does **not** look scheduler-bound for user-visible camera launch performance.

Why:
- Camera main thread and RenderThread runnable-to-running delays are low (main p95 0.046 ms, RenderThread p95 0.121 ms).
- SurfaceFlinger dispatch latency is also low (max 0.365 ms).
- The camera main thread is preferentially scheduled on the likely big cores (CPU6-7).
- There are a few isolated 3-5 ms runnable waits on non-critical or background/binder threads, but not a sustained pattern of starvation on the UI-critical path.

If there is remaining user-visible latency, it is more likely to come from app initialization, binder/camera pipeline work, blocking waits (`S`/`D`), or device-specific camera stack behavior rather than Linux scheduler dispatch itself.
