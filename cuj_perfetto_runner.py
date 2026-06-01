#!/usr/bin/env python3
from __future__ import annotations

import csv
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from perfetto.trace_processor import TraceProcessor, TraceProcessorConfig

WORKSPACE = Path('/home/user/.openclaw/workspace')
CONFIG_PATH = WORKSPACE / 'config.ptbx'
TRACE_DIR = WORKSPACE / 'perfetto_traces'
REPORT_DIR = WORKSPACE / 'perfetto_reports'
EXCEL_DIR = WORKSPACE / 'perfetto_excel'
TRACE_PROCESSOR = WORKSPACE / 'bin' / 'trace_processor'

PROCESS_WALL_DURATION_SQL = '''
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
'''

FRAME_DROP_SQL = '''
SELECT COUNT(*) AS dropped_frame_count
FROM actual_frame_timeline_slice
WHERE present_type = 'Dropped Frame';
'''

SCENARIOS = [
    ('cuj-01-unlock-home', '잠금 해제 후 홈', [
        ['shell', 'input', 'keyevent', 'KEYCODE_WAKEUP'],
        ['shell', 'wm', 'dismiss-keyguard'],
        ['shell', 'input', 'keyevent', 'KEYCODE_HOME'],
    ]),
    ('cuj-02-home', '홈 화면 진입', [
        ['shell', 'input', 'keyevent', 'KEYCODE_HOME'],
    ]),
    ('cuj-03-app-drawer', '앱 서랍 열기', [
        ['shell', 'input', 'keyevent', 'KEYCODE_HOME'],
        ['shell', 'input', 'swipe', '540', '1800', '540', '600', '250'],
    ]),
    ('cuj-04-recents', '최근 앱', [
        ['shell', 'input', 'keyevent', 'KEYCODE_APP_SWITCH'],
    ]),
    ('cuj-05-notification-shade', '알림창 열기', [
        ['shell', 'cmd', 'statusbar', 'expand-notifications'],
    ]),
    ('cuj-06-quick-settings', '퀵세팅 열기', [
        ['shell', 'cmd', 'statusbar', 'expand-settings'],
    ]),
    ('cuj-07-settings-main', '설정 앱 열기', [
        ['shell', 'am', 'start', '-a', 'android.settings.SETTINGS'],
    ]),
    ('cuj-08-settings-wifi', '와이파이 설정', [
        ['shell', 'am', 'start', '-a', 'android.settings.WIFI_SETTINGS'],
    ]),
    ('cuj-09-settings-bluetooth', '블루투스 설정', [
        ['shell', 'am', 'start', '-a', 'android.settings.BLUETOOTH_SETTINGS'],
    ]),
    ('cuj-10-settings-display', '디스플레이 설정', [
        ['shell', 'am', 'start', '-a', 'android.settings.DISPLAY_SETTINGS'],
    ]),
    ('cuj-11-camera', '카메라 실행', [
        ['shell', 'am', 'start', '-a', 'android.media.action.STILL_IMAGE_CAMERA'],
    ]),
    ('cuj-12-dialer', '전화 앱 열기', [
        ['shell', 'am', 'start', '-a', 'android.intent.action.DIAL'],
    ]),
    ('cuj-13-browser', '브라우저 열기', [
        ['shell', 'am', 'start', '-a', 'android.intent.action.VIEW', '-d', 'https://www.google.com'],
    ]),
    ('cuj-14-maps', '지도 앱 열기', [
        ['shell', 'am', 'start', '-a', 'android.intent.action.VIEW', '-d', 'geo:37.5665,126.9780?q=coffee'],
    ]),
    ('cuj-15-calendar', '캘린더 앱 열기', [
        ['shell', 'am', 'start', '-a', 'android.intent.action.MAIN', '-c', 'android.intent.category.APP_CALENDAR'],
    ]),
    ('cuj-16-contacts', '연락처 앱 열기', [
        ['shell', 'am', 'start', '-a', 'android.intent.action.MAIN', '-c', 'android.intent.category.APP_CONTACTS'],
    ]),
    ('cuj-17-messaging', '메시지 앱 열기', [
        ['shell', 'am', 'start', '-a', 'android.intent.action.MAIN', '-c', 'android.intent.category.APP_MESSAGING'],
    ]),
    ('cuj-18-clock', '시계 앱 열기', [
        ['shell', 'am', 'start', '-a', 'android.intent.action.MAIN', '-c', 'android.intent.category.APP_CLOCK'],
    ]),
    ('cuj-19-calculator', '계산기 앱 열기', [
        ['shell', 'am', 'start', '-a', 'android.intent.action.MAIN', '-c', 'android.intent.category.APP_CALCULATOR'],
    ]),
    ('cuj-20-files', '파일 앱 열기', [
        ['shell', 'am', 'start', '-a', 'android.intent.action.MAIN', '-c', 'android.intent.category.APP_FILES'],
    ]),
]


def run(cmd: list[str], **kwargs):
    return subprocess.run(cmd, text=True, capture_output=True, check=False, **kwargs)


def adb(serial: str, args: list[str]):
    return run(['adb', '-s', serial, *args])


def get_single_device_serial() -> str:
    out = run(['adb', 'devices'])
    if out.returncode != 0:
        raise RuntimeError(out.stderr or out.stdout or 'adb devices failed')
    devices = []
    for line in out.stdout.splitlines()[1:]:
        parts = line.strip().split()
        if len(parts) >= 2 and parts[1] == 'device':
            devices.append(parts[0])
    if not devices:
        raise RuntimeError('No adb device connected')
    if len(devices) > 1:
        raise RuntimeError('Multiple adb devices connected: ' + ', '.join(devices))
    return devices[0]


def esc(text: object) -> str:
    s = '' if text is None else str(text)
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;').replace("'", '&apos;')


def sheet_xml(rows: list[list[object]]) -> str:
    xml_rows = []
    for r_idx, row in enumerate(rows, start=1):
        cells = ''.join(f'<c t="inlineStr"><is><t>{esc(v)}</t></is></c>' for v in row)
        xml_rows.append(f'<row r="{r_idx}">{cells}</row>')
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(xml_rows)}</sheetData>'
        '</worksheet>'
    )


def write_xlsx(out: Path, sheets: list[tuple[str, list[list[object]]]]):
    content_types = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
        '<Default Extension="xml" ContentType="application/xml"/>',
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
    ]
    for i in range(1, len(sheets) + 1):
        content_types.append(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>')
    content_types.append('</Types>')
    rels_xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>'
    workbook_sheets = ''.join([f'<sheet name="{esc(name)}" sheetId="{i}" r:id="rId{i}"/>' for i, (name, _) in enumerate(sheets, start=1)])
    workbook_xml = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>{workbook_sheets}</sheets></workbook>'
    workbook_rels = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">']
    for i in range(1, len(sheets) + 1):
        workbook_rels.append(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>')
    workbook_rels.append('</Relationships>')
    with ZipFile(out, 'w', ZIP_DEFLATED) as zf:
        zf.writestr('[Content_Types].xml', ''.join(content_types))
        zf.writestr('_rels/.rels', rels_xml)
        zf.writestr('xl/workbook.xml', workbook_xml)
        zf.writestr('xl/_rels/workbook.xml.rels', ''.join(workbook_rels))
        for i, (_, rows) in enumerate(sheets, start=1):
            zf.writestr(f'xl/worksheets/sheet{i}.xml', sheet_xml(rows))


def cleanup_old_excels():
    EXCEL_DIR.mkdir(parents=True, exist_ok=True)
    for p in EXCEL_DIR.glob('*.xlsx'):
        p.unlink(missing_ok=True)


def analyze_trace(local_trace: Path):
    tp_config = TraceProcessorConfig(bin_path=str(TRACE_PROCESSOR))
    with TraceProcessor(trace=str(local_trace), config=tp_config) as tp:
        wall_rows = [
            {
                'process_name': getattr(row, 'process_name', '[unknown]'),
                'pid': getattr(row, 'pid', -1),
                'wall_duration_ms': getattr(row, 'wall_duration_ms', ''),
                'slice_count': getattr(row, 'slice_count', ''),
            }
            for row in tp.query(PROCESS_WALL_DURATION_SQL)
        ]
        frame_rows = list(tp.query(FRAME_DROP_SQL))
        dropped = frame_rows[0].dropped_frame_count if frame_rows else 0
    return wall_rows, dropped


def run_scenario(serial: str, slug: str, label: str, steps: list[list[str]], config_text: str):
    timestamp = datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')
    remote_trace = f'/data/misc/perfetto-traces/{slug}-{timestamp}.perfetto-trace'
    local_trace = TRACE_DIR / f'{slug}-{timestamp}.perfetto-trace'
    process_csv = REPORT_DIR / f'{slug}-{timestamp}-process-wall-duration.csv'
    frame_csv = REPORT_DIR / f'{slug}-{timestamp}-frame-drop-summary.csv'
    xlsx_path = EXCEL_DIR / f'{slug}-{timestamp}-analysis.xlsx'

    perfetto = subprocess.Popen(
        ['adb', '-s', serial, 'shell', 'perfetto', '--txt', '-c', '-', '-o', remote_trace],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    if perfetto.stdin is None:
        raise RuntimeError('Failed to open perfetto stdin')
    perfetto.stdin.write(config_text)
    perfetto.stdin.close()

    time.sleep(5)
    for step in steps:
        res = adb(serial, step)
        if res.returncode != 0:
            perfetto.kill()
            raise RuntimeError(f'{slug}: step failed: {step} :: ' + (res.stderr or res.stdout or 'unknown error'))
        time.sleep(1)

    try:
        perfetto.wait(timeout=40)
    except subprocess.TimeoutExpired:
        perfetto.kill()
        raise RuntimeError(f'{slug}: perfetto timed out')

    stdout = perfetto.stdout.read() if perfetto.stdout else ''
    stderr = perfetto.stderr.read() if perfetto.stderr else ''
    if perfetto.returncode != 0:
        raise RuntimeError(f'{slug}: perfetto failed: ' + (stderr or stdout or 'unknown error'))

    pull = adb(serial, ['pull', remote_trace, str(local_trace)])
    if pull.returncode != 0:
        raise RuntimeError(f'{slug}: adb pull failed: ' + (pull.stderr or pull.stdout or 'unknown error'))

    wall_rows, dropped = analyze_trace(local_trace)

    with process_csv.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['process_name', 'pid', 'wall_duration_ms', 'slice_count'])
        writer.writeheader()
        writer.writerows(wall_rows)

    with frame_csv.open('w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['metric', 'value'])
        writer.writerow(['dropped_frame_count', dropped])

    scenario_sheet = [['metric', 'value'], ['subagent_name', slug], ['scenario_name', label], ['selected_serial', serial], ['dropped_frame_count', dropped], ['trace_path', str(local_trace)], ['process_csv_path', str(process_csv)], ['frame_drop_csv_path', str(frame_csv)], ['xlsx_path', str(xlsx_path)]]
    top_rows = [['process_name', 'pid', 'wall_duration_ms', 'slice_count']]
    for row in wall_rows[:20]:
        top_rows.append([row['process_name'], row['pid'], row['wall_duration_ms'], row['slice_count']])

    write_xlsx(xlsx_path, [(slug, scenario_sheet), (f'{slug}-top20', top_rows)])

    return {
        'subagent_name': slug,
        'scenario_name': label,
        'selected_serial': serial,
        'dropped_frame_count': dropped,
        'trace_path': str(local_trace),
        'process_csv_path': str(process_csv),
        'frame_drop_csv_path': str(frame_csv),
        'xlsx_path': str(xlsx_path),
    }


def main() -> int:
    TRACE_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    EXCEL_DIR.mkdir(parents=True, exist_ok=True)

    if not CONFIG_PATH.exists():
        raise RuntimeError(f'Missing config file: {CONFIG_PATH}')
    if not TRACE_PROCESSOR.exists():
        raise RuntimeError(f'Missing trace_processor binary: {TRACE_PROCESSOR}')

    cleanup_old_excels()
    serial = get_single_device_serial()
    config_text = CONFIG_PATH.read_text(encoding='utf-8')

    results = []
    for slug, label, steps in SCENARIOS:
        print(f'RUNNING {slug} :: {label}', flush=True)
        result = run_scenario(serial, slug, label, steps, config_text)
        results.append(result)
        print(f"DONE {slug} dropped_frame_count={result['dropped_frame_count']}", flush=True)

    summary_csv = REPORT_DIR / f'cuj-summary-{datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")}.csv'
    with summary_csv.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['subagent_name', 'scenario_name', 'selected_serial', 'dropped_frame_count', 'trace_path', 'process_csv_path', 'frame_drop_csv_path', 'xlsx_path'])
        writer.writeheader()
        writer.writerows(results)

    summary_sheet = [['subagent_name', 'scenario_name', 'selected_serial', 'dropped_frame_count', 'trace_path', 'process_csv_path', 'frame_drop_csv_path', 'xlsx_path']]
    for r in results:
        summary_sheet.append([r['subagent_name'], r['scenario_name'], r['selected_serial'], r['dropped_frame_count'], r['trace_path'], r['process_csv_path'], r['frame_drop_csv_path'], r['xlsx_path']])

    combined_xlsx = EXCEL_DIR / f'cuj-summary-by-subagent-{datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")}.xlsx'
    sheets = [('summary', summary_sheet)]
    for r in results:
        frame_rows = [['metric', 'value'], ['dropped_frame_count', r['dropped_frame_count']], ['scenario_name', r['scenario_name']], ['trace_path', r['trace_path']]]
        sheets.append((r['subagent_name'], frame_rows))
    write_xlsx(combined_xlsx, sheets)

    print(f'serial={serial}')
    print(f'summary_csv={summary_csv}')
    print(f'combined_xlsx={combined_xlsx}')
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        raise SystemExit(1)
