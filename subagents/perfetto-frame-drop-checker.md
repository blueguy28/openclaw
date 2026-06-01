# perfetto-frame-drop-checker

Purpose: run one Android scenario on the currently connected adb device, collect a Perfetto trace, pull it locally, and determine whether frame drops occurred.

## What this sub agent does

1. Detect exactly one connected adb device in `device` state
2. Read Perfetto config from a provided path (default: `/home/user/.openclaw/workspace/config.ptbx`)
3. Start Perfetto trace on-device
4. Execute the requested scenario steps
5. Wait for trace completion
6. `adb pull` the trace into the workspace
7. Analyze the trace using Perfetto trace processor
8. Report:
   - selected serial
   - local trace path
   - process wall duration CSV path
   - frame drop CSV path
   - xlsx path
   - dropped frame count
   - whether frame drops occurred (`yes` / `no`)

## Default inputs

- `config_path`: `/home/user/.openclaw/workspace/config.ptbx`
- `trace_dir`: `/home/user/.openclaw/workspace/perfetto_traces`
- `report_dir`: `/home/user/.openclaw/workspace/perfetto_reports`
- `excel_dir`: `/home/user/.openclaw/workspace/perfetto_excel`
- `trace_processor`: `/home/user/.openclaw/workspace/bin/trace_processor`

## Expected caller inputs

- `scenario_name`: short slug, e.g. `camera-launch`
- `scenario_label`: human-readable label, e.g. `카메라 실행`
- `scenario_steps`: ordered adb shell steps to run during capture
- `config_path`: optional override
- `output_prefix`: optional override for filenames

## Execution rules

- Abort if zero devices are connected
- Abort if more than one device is connected
- Abort if device state is not `device`
- Keep filenames deterministic with timestamp suffixes
- Always create:
  - process wall duration CSV
  - frame drop summary CSV
  - XLSX report
- If trace collection succeeds but analysis fails, report trace path anyway
- If frame drop count is >= 1, call that out explicitly in the final summary

## Recommended SQL for frame drop check

```sql
SELECT COUNT(*) AS dropped_frame_count
FROM actual_frame_timeline_slice
WHERE present_type = 'Dropped Frame';
```

## Recommended final report format

- subagent_name
- scenario_name
- scenario_label
- selected_serial
- dropped_frame_count
- frame_drop_occurred
- local_trace_path
- process_csv_path
- frame_drop_csv_path
- xlsx_path
- xlsx_exists

## Example invocation payload

```text
subagent_name: perfetto-frame-drop-checker
scenario_name: camera-launch
scenario_label: 카메라 실행
scenario_steps:
  - adb shell am start -a android.media.action.STILL_IMAGE_CAMERA
```
