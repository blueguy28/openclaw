#!/usr/bin/env python3
"""Simple ADB control script for a single USB-connected Android device.

Primary actions:
- launch-camera: open the default camera app
- launch-camera-with-perfetto: start a 10s Perfetto trace, launch camera after 5s, then pull trace locally
- process-wall-duration: run Perfetto SQL on a local trace and print process wall durations
- check: verify adb device visibility

Examples:
- python3 adb_control.py launch-camera
- python3 adb_control.py launch-camera-with-perfetto
- python3 adb_control.py process-wall-duration
- python3 adb_control.py process-wall-duration --trace /path/to/file.perfetto-trace
- python3 adb_control.py launch-camera --serial ABC123
- python3 adb_control.py check
"""

from __future__ import annotations

import argparse
import csv
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import List, Optional


class AdbControlError(Exception):
    pass


WORKSPACE_ROOT = Path("/home/user/.openclaw/workspace")
LOCAL_TRACE_DIR = WORKSPACE_ROOT / "perfetto_traces"
LOCAL_REPORT_DIR = WORKSPACE_ROOT / "perfetto_reports"


PROCESS_WALL_DURATION_SQL = """
INCLUDE PERFETTO MODULE slices.with_context;

WITH process_slices AS (
  SELECT
    COALESCE(process_name, '[unknown]') AS process_name,
    COALESCE(pid, -1) AS pid,
    ts,
    dur
  FROM thread_or_process_slice
  WHERE dur IS NOT NULL
    AND dur >= 0
)
SELECT
  process_name,
  pid,
  ROUND((MAX(ts + dur) - MIN(ts)) / 1000000.0, 3) AS wall_duration_ms,
  COUNT(*) AS slice_count
FROM process_slices
GROUP BY process_name, pid
ORDER BY wall_duration_ms DESC, slice_count DESC, process_name ASC;
""".strip()


PROCESS_WALL_DURATION_TEXT_SCRIPT = f"{PROCESS_WALL_DURATION_SQL}\n.exit\n"
PROCESS_WALL_DURATION_CSV_SCRIPT = f".headers on\n.mode csv\n{PROCESS_WALL_DURATION_SQL}\n.exit\n"


def run_command(command: List[str], input_text: Optional[str] = None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            command,
            capture_output=True,
            text=True,
            input=input_text,
            check=False,
        )
    except FileNotFoundError:
        raise AdbControlError(
            "adb executable was not found in PATH. Install Android platform-tools and ensure `adb` is available."
        )


def run_generic_command(command: List[str], input_text: Optional[str] = None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            command,
            capture_output=True,
            text=True,
            input=input_text,
            check=False,
        )
    except FileNotFoundError as exc:
        raise AdbControlError(f"Required executable not found: {command[0]}") from exc


def ensure_adb_available() -> None:
    if shutil.which("adb") is None:
        raise AdbControlError(
            "adb executable was not found in PATH. Install Android platform-tools and ensure `adb` is available."
        )


def list_connected_devices() -> List[str]:
    result = run_command(["adb", "devices"])
    if result.returncode != 0:
        stderr = result.stderr.strip() or "unknown adb error"
        raise AdbControlError(f"Failed to query adb devices: {stderr}")

    devices: List[str] = []
    lines = result.stdout.splitlines()
    for line in lines[1:]:
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "device":
            devices.append(parts[0])
    return devices


def resolve_target_device(serial: Optional[str]) -> str:
    devices = list_connected_devices()

    if serial:
        if serial not in devices:
            if not devices:
                raise AdbControlError("No Android device detected over USB/adb.")
            raise AdbControlError(
                f"Requested device '{serial}' is not connected. Connected devices: {', '.join(devices)}"
            )
        return serial

    if not devices:
        raise AdbControlError("No Android device detected over USB/adb.")

    if len(devices) > 1:
        raise AdbControlError(
            "Multiple adb devices are connected. Use --serial to select one: " + ", ".join(devices)
        )

    return devices[0]


def adb_for_device(serial: str, *args: str, input_text: Optional[str] = None) -> subprocess.CompletedProcess:
    return run_command(["adb", "-s", serial, *args], input_text=input_text)


def launch_camera(serial: str) -> None:
    intents = [
        ["shell", "am", "start", "-a", "android.media.action.STILL_IMAGE_CAMERA"],
        ["shell", "am", "start", "-a", "android.media.action.STILL_IMAGE_CAMERA_SECURE"],
    ]

    errors = []
    for intent in intents:
        result = adb_for_device(serial, *intent)
        if result.returncode == 0:
            stdout = result.stdout.strip()
            if stdout:
                print(stdout)
            print(f"Camera app launch requested on device {serial}.")
            return
        errors.append(result.stderr.strip() or result.stdout.strip() or "unknown error")

    raise AdbControlError("Failed to launch camera app via adb. Details: " + " | ".join(errors))


def check_device(serial: str) -> None:
    result = adb_for_device(serial, "get-state")
    if result.returncode != 0:
        stderr = result.stderr.strip() or result.stdout.strip() or "unknown error"
        raise AdbControlError(f"Device check failed: {stderr}")
    print(f"adb device is available: {serial}")


def build_perfetto_config(duration_ms: int) -> str:
    return f"""buffers: {{
  size_kb: 32768
  fill_policy: RING_BUFFER
}}
data_sources: {{
  config {{
    name: \"linux.ftrace\"
    ftrace_config {{
      atrace_categories: \"am\"
      atrace_categories: \"wm\"
      atrace_categories: \"gfx\"
      atrace_categories: \"view\"
      atrace_categories: \"camera\"
      atrace_apps: \"*\"
    }}
  }}
}}
data_sources: {{
  config {{
    name: \"linux.process_stats\"
    process_stats_config {{
      scan_all_processes_on_start: true
      proc_stats_poll_ms: 1000
    }}
  }}
}}
data_sources: {{
  config {{
    name: \"android.packages_list\" 
  }}
}}
duration_ms: {duration_ms}
"""


def pull_trace_to_local(serial: str, remote_trace_path: str) -> Path:
    LOCAL_TRACE_DIR.mkdir(parents=True, exist_ok=True)
    local_path = LOCAL_TRACE_DIR / Path(remote_trace_path).name
    result = adb_for_device(serial, "pull", remote_trace_path, str(local_path))
    if result.returncode != 0:
        details = (result.stderr.strip() or result.stdout.strip() or "unknown error")
        raise AdbControlError(f"Perfetto trace pull failed: {details}")

    stdout = result.stdout.strip()
    if stdout:
        print(stdout)
    print(f"Pulled Perfetto trace to local path: {local_path}")
    return local_path


def launch_camera_with_perfetto(serial: str, prelaunch_delay_sec: int = 5, trace_duration_sec: int = 10) -> None:
    timestamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    remote_trace_path = f"/data/misc/perfetto-traces/camera-launch-{timestamp}.perfetto-trace"
    config = build_perfetto_config(trace_duration_sec * 1000)

    perfetto_command = [
        "adb",
        "-s",
        serial,
        "shell",
        "perfetto",
        "--txt",
        "-c",
        "-",
        "-o",
        remote_trace_path,
    ]

    try:
        perfetto_proc = subprocess.Popen(
            perfetto_command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    except FileNotFoundError:
        raise AdbControlError(
            "adb executable was not found in PATH. Install Android platform-tools and ensure `adb` is available."
        )

    if perfetto_proc.stdin is None:
        raise AdbControlError("Failed to start perfetto process stdin.")

    perfetto_proc.stdin.write(config)
    perfetto_proc.stdin.close()

    print(
        f"Started Perfetto on device {serial}. Trace will run for {trace_duration_sec}s and be saved to {remote_trace_path}."
    )
    print(f"Waiting {prelaunch_delay_sec}s before launching camera...")
    time.sleep(prelaunch_delay_sec)

    launch_camera(serial)

    try:
        perfetto_proc.wait(timeout=trace_duration_sec + 15)
    except subprocess.TimeoutExpired:
        perfetto_proc.kill()
        raise AdbControlError("Perfetto trace timed out before completion.")

    stdout = perfetto_proc.stdout.read() if perfetto_proc.stdout else ""
    stderr = perfetto_proc.stderr.read() if perfetto_proc.stderr else ""

    if perfetto_proc.returncode != 0:
        details = (stderr or stdout or "unknown error").strip()
        raise AdbControlError(f"Perfetto trace failed: {details}")

    stdout = (stdout or "").strip()
    stderr = (stderr or "").strip()
    if stdout:
        print(stdout)
    if stderr:
        print(stderr)
    print(f"Perfetto trace completed on device. Remote trace file: {remote_trace_path}")

    local_trace_path = pull_trace_to_local(serial, remote_trace_path)
    print(f"Perfetto workflow complete. Local trace file: {local_trace_path}")


def resolve_trace_file(trace_arg: Optional[str]) -> Path:
    if trace_arg:
        trace_path = Path(trace_arg).expanduser()
        if not trace_path.is_absolute():
            trace_path = (WORKSPACE_ROOT / trace_path).resolve()
        if not trace_path.exists():
            raise AdbControlError(f"Trace file not found: {trace_path}")
        return trace_path

    if not LOCAL_TRACE_DIR.exists():
        raise AdbControlError(f"Local trace directory does not exist: {LOCAL_TRACE_DIR}")

    traces = sorted(LOCAL_TRACE_DIR.glob("*.perfetto-trace"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not traces:
        raise AdbControlError(f"No local perfetto trace files found in: {LOCAL_TRACE_DIR}")
    return traces[0]


def preview_csv_rows(report_path: Path, max_rows: int = 10) -> str:
    rows = []
    with report_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader):
            if i >= max_rows:
                break
            rows.append(row)

    if not rows:
        return "(no rows)"

    lines = []
    for row in rows:
        lines.append(
            f"- {row.get('process_name', '[unknown]')} (pid={row.get('pid', '')}): wall_duration_ms={row.get('wall_duration_ms', '')}, slice_count={row.get('slice_count', '')}"
        )
    return "\n".join(lines)


def excel_cell(value: object) -> str:
    text = "" if value is None else str(value)
    text = (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )
    return f"<c t=\"inlineStr\"><is><t>{text}</t></is></c>"


def build_sheet_xml(headers: list[str], rows: list[list[object]]) -> str:
    xml_rows = []
    header_cells = "".join(excel_cell(h) for h in headers)
    xml_rows.append(f'<row r="1">{header_cells}</row>')
    for idx, row in enumerate(rows, start=2):
        cells = "".join(excel_cell(v) for v in row)
        xml_rows.append(f'<row r="{idx}">{cells}</row>')
    sheet_data = "".join(xml_rows)
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{sheet_data}</sheetData>'
        '</worksheet>'
    )


def write_simple_xlsx(output_path: Path, sheets: list[tuple[str, list[str], list[list[object]]]]) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output_path, 'w', ZIP_DEFLATED) as zf:
        zf.writestr('[Content_Types].xml', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'<
                    'Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'<
                    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'<
                    '<Default Extension="xml" ContentType="application/xml"/>' + ''.join(
                        f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                        for i in range(1, len(sheets)+1)
                    ) + '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                    '<Override PartName="/_rels/.rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                    '</Types>')
        zf.writestr('_rels/.rels', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                    '</Relationships>')
        workbook_sheets = ''.join(
            f'<sheet name="{name}" sheetId="{i}" r:id="rId{i}"/>' for i, (name, _, _) in enumerate(sheets, start=1)
        )
        zf.writestr('xl/workbook.xml', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                    '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                    f'<sheets>{workbook_sheets}</sheets></workbook>')
        workbook_rels = ''.join(
            f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
            for i in range(1, len(sheets)+1)
        )
        zf.writestr('xl/_rels/workbook.xml.rels', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                    f'{workbook_rels}</Relationships>')
        for i, (_, headers, rows) in enumerate(sheets, start=1):
            zf.writestr(f'xl/worksheets/sheet{i}.xml', build_sheet_xml(headers, rows))


def find_trace_processor() -> str:
    candidates = [
        shutil.which("trace_processor_shell"),
        shutil.which("trace_processor"),
        str((WORKSPACE_ROOT / "bin" / "trace_processor_shell").resolve()),
        str((WORKSPACE_ROOT / "bin" / "trace_processor").resolve()),
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return candidate
    raise AdbControlError(
        "trace_processor_shell/trace_processor was not found. Install or download Perfetto trace processor first."
    )



def process_wall_duration(trace_arg: Optional[str]) -> None:
    trace_path = resolve_trace_file(trace_arg)
    trace_processor = find_trace_processor()

    try:
        from perfetto.trace_processor import TraceProcessor, TraceProcessorConfig
    except ImportError as exc:
        raise AdbControlError(
            "Python package `perfetto` is not installed. Install it with `pip install perfetto`."
        ) from exc

    config = TraceProcessorConfig(bin_path=trace_processor)
    LOCAL_REPORT_DIR.mkdir(parents=True, exist_ok=True)
    report_path = LOCAL_REPORT_DIR / (trace_path.stem + "-process-wall-duration.csv")

    with TraceProcessor(trace=str(trace_path), config=config) as tp:
        query_result = tp.query(PROCESS_WALL_DURATION_SQL)
        rows = [
            {
                "process_name": getattr(row, "process_name", "[unknown]"),
                "pid": getattr(row, "pid", -1),
                "wall_duration_ms": getattr(row, "wall_duration_ms", ""),
                "slice_count": getattr(row, "slice_count", ""),
            }
            for row in query_result
        ]

    with report_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["process_name", "pid", "wall_duration_ms", "slice_count"],
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"Trace file: {trace_path}")
    print(f"CSV report: {report_path}")
    print("Top process wall duration rows:")
    print(preview_csv_rows(report_path))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="ADB control helper for OpenClaw/local use.")
    parser.add_argument(
        "action",
        choices=["launch-camera", "launch-camera-with-perfetto", "process-wall-duration", "check"],
        help="Action to perform",
    )
    parser.add_argument("--serial", help="Specific adb device serial to target")
    parser.add_argument(
        "--trace",
        help="Local Perfetto trace path for SQL analysis. Defaults to the newest trace in perfetto_traces/",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    try:
        if args.action in {"launch-camera", "launch-camera-with-perfetto", "check"}:
            ensure_adb_available()
            serial = resolve_target_device(args.serial)

            if args.action == "launch-camera":
                launch_camera(serial)
            elif args.action == "launch-camera-with-perfetto":
                launch_camera_with_perfetto(serial)
            elif args.action == "check":
                check_device(serial)
        elif args.action == "process-wall-duration":
            process_wall_duration(args.trace)
        else:
            raise AdbControlError(f"Unsupported action: {args.action}")

        return 0
    except AdbControlError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

if __name__ == "__main__":
    raise SystemExit(main())
