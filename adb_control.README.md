# adb_control.py

ADB helper script for a single USB-connected Android device.

## What it does

Current supported actions:
- `launch-camera` — opens the default camera app on the connected Android device
- `launch-camera-with-perfetto` — starts a 10-second Perfetto trace, waits 5 seconds, opens the camera app, then pulls the trace to the local PC
- `process-wall-duration` — runs a Perfetto SQL query on a local trace, prints per-process wall duration, and saves an Excel-friendly CSV
- `check` — verifies that adb can see the device

## Requirements

- Android phone connected by USB
- USB debugging enabled on the phone
- `adb` installed and available in `PATH`
- Device build that supports `perfetto`
- `trace_processor_shell` installed and available in `PATH` for SQL analysis

## Usage

```bash
python3 /home/user/.openclaw/workspace/adb_control.py check
python3 /home/user/.openclaw/workspace/adb_control.py launch-camera
python3 /home/user/.openclaw/workspace/adb_control.py launch-camera-with-perfetto
python3 /home/user/.openclaw/workspace/adb_control.py process-wall-duration
python3 /home/user/.openclaw/workspace/adb_control.py process-wall-duration --trace /home/user/.openclaw/workspace/perfetto_traces/camera-launch-20260317T081202Z.perfetto-trace
```

If multiple devices are connected:

```bash
python3 /home/user/.openclaw/workspace/adb_control.py launch-camera-with-perfetto --serial YOUR_DEVICE_SERIAL
```

## Perfetto behavior

- Trace starts first
- Camera launch happens 5 seconds later
- Trace runs for about 10 seconds total
- Config includes process/package metadata so process names are easier to inspect in Perfetto UI
- Trace is saved on the Android device under:

```text
/data/misc/perfetto-traces/camera-launch-<timestamp>.perfetto-trace
```

- Then the trace is pulled to the local PC under:

```text
/home/user/.openclaw/workspace/perfetto_traces/
```

## Process wall duration SQL

The `process-wall-duration` action uses the Perfetto Python API with the local `trace_processor` binary and saves an Excel-friendly CSV report under:

```text
/home/user/.openclaw/workspace/perfetto_reports/
```

If `--trace` is omitted, it uses the newest `.perfetto-trace` file in:

```text
/home/user/.openclaw/workspace/perfetto_traces/
```

The current query groups slices by process and estimates wall duration as:
- `max(ts + dur) - min(ts)`

This is useful for quick per-process comparisons from the collected trace.
The script now exports the result directly to CSV and prints a short preview of the top rows.

## OpenClaw usage

OpenClaw can call it locally with a normal shell execution, for example:

```bash
python3 /home/user/.openclaw/workspace/adb_control.py launch-camera-with-perfetto
python3 /home/user/.openclaw/workspace/adb_control.py process-wall-duration
```

If no device is connected, the script exits with code 1 and prints an error.

## Notes

- The Perfetto workflow now waits for the trace process to finish and then pulls the trace locally.
