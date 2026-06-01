#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from perfetto.trace_processor import TraceProcessor, TraceProcessorConfig

WORKSPACE = Path('/home/user/.openclaw/workspace')
CONFIG = WORKSPACE / 'config.ptbx'
TRACE_DIR = WORKSPACE / 'perfetto_traces'
REPORT_DIR = WORKSPACE / 'perfetto_reports'
TP_BIN = WORKSPACE / 'bin' / 'trace_processor'

URL = 'https://m.yna.co.kr/'
BROWSER_CANDIDATES = [
    'com.android.chrome', 'com.sec.android.app.sbrowser', 'org.mozilla.firefox',
    'com.microsoft.emmx', 'com.brave.browser', 'com.opera.browser'
]


def run(cmd, input_text=None, timeout=None):
    return subprocess.run(cmd, text=True, capture_output=True, input=input_text, timeout=timeout, check=False)


def adb(serial, *args, input_text=None, timeout=None):
    return run(['adb', '-s', serial, *args], input_text=input_text, timeout=timeout)


def get_serial():
    out = run(['adb', 'devices'])
    if out.returncode != 0:
        raise RuntimeError(out.stderr or out.stdout)
    devs = []
    for line in out.stdout.splitlines()[1:]:
        parts = line.strip().split()
        if len(parts) >= 2 and parts[1] == 'device':
            devs.append(parts[0])
    if len(devs) != 1:
        raise RuntimeError(f'adb device count != 1: {devs}')
    return devs[0]


def get_default_browser(serial):
    q = adb(serial, 'shell', 'cmd', 'package', 'query-activities', '-a', 'android.intent.action.VIEW', '-d', 'https://www.google.com')
    txt = q.stdout
    for line in txt.splitlines():
        line = line.strip()
        if line.startswith('packageName='):
            pkg = line.split('=', 1)[1].strip()
            return pkg
    for pkg in BROWSER_CANDIDATES:
        chk = adb(serial, 'shell', 'pm', 'path', pkg)
        if chk.returncode == 0 and chk.stdout.strip().startswith('package:'):
            return pkg
    return None


def device_uptime_ns(serial):
    out = adb(serial, 'shell', 'cat', '/proc/uptime')
    if out.returncode != 0:
        raise RuntimeError('failed to read /proc/uptime: ' + (out.stderr or out.stdout))
    sec = float(out.stdout.strip().split()[0])
    return int(sec * 1e9)


def analyze(trace_path: Path, scroll_start_ns: int, scroll_end_ns: int, browser_pkg: str):
    cfg = TraceProcessorConfig(bin_path=str(TP_BIN))
    metrics = {
        'frame_count': 0,
        'dropped_frame_count': 0,
        'on_time_count': 0,
        'late_present_count': 0,
        'janky_count': 0,
        'max_frame_dur_ms': 0.0,
        'avg_frame_dur_ms': 0.0,
        'scroll_start_ns': scroll_start_ns,
        'scroll_end_ns': scroll_end_ns,
    }
    with TraceProcessor(trace=str(trace_path), config=cfg) as tp:
        schema = list(tp.query("pragma table_info(actual_frame_timeline_slice);"))
        cols = {getattr(r, 'name', '') for r in schema}
        frame_query = f'''
        SELECT ts, dur, present_type, jank_type, layer_name
        FROM actual_frame_timeline_slice
        WHERE ts BETWEEN {scroll_start_ns} AND {scroll_end_ns}
        ORDER BY ts
        '''
        frames = list(tp.query(frame_query))
        metrics['frame_count'] = len(frames)
        if frames:
            durs_ms = [max(0, getattr(r, 'dur', 0) or 0) / 1e6 for r in frames]
            metrics['max_frame_dur_ms'] = round(max(durs_ms), 3)
            metrics['avg_frame_dur_ms'] = round(sum(durs_ms) / len(durs_ms), 3)
        present_counter = Counter()
        jank_counter = Counter()
        layer_counter = Counter()
        for r in frames:
            pt = getattr(r, 'present_type', '') or ''
            jt = getattr(r, 'jank_type', '') or ''
            ln = getattr(r, 'layer_name', '') or ''
            present_counter[pt] += 1
            if jt:
                jank_counter[jt] += 1
            if browser_pkg in ln or 'Chrome' in ln or 'chrom' in ln.lower():
                layer_counter[ln] += 1
        metrics['dropped_frame_count'] = present_counter.get('Dropped Frame', 0)
        metrics['on_time_count'] = present_counter.get('On-time Present', 0)
        metrics['late_present_count'] = sum(v for k, v in present_counter.items() if k not in ('On-time Present', 'Dropped Frame'))
        metrics['janky_count'] = sum(v for k, v in present_counter.items() if k != 'On-time Present')

        top_sched = list(tp.query(f'''
        SELECT COALESCE(process.name,'[unknown]') AS process_name, COALESCE(process.pid,-1) AS pid,
               ROUND(SUM(sched.dur)/1000000.0,3) AS running_ms, COUNT(*) AS slices
        FROM sched
        LEFT JOIN thread USING(utid)
        LEFT JOIN process USING(upid)
        WHERE sched.ts BETWEEN {scroll_start_ns} AND {scroll_end_ns}
        GROUP BY process_name, pid
        HAVING running_ms > 1
        ORDER BY running_ms DESC
        LIMIT 15;
        '''))

        top_slices = list(tp.query(f'''
        SELECT COALESCE(process.name,'[unknown]') AS process_name, COALESCE(thread.name,'[unknown]') AS thread_name,
               ROUND(SUM(slice.dur)/1000000.0,3) AS total_dur_ms, COUNT(*) AS slice_count
        FROM slice
        LEFT JOIN thread_track ON slice.track_id = thread_track.id
        LEFT JOIN thread ON thread_track.utid = thread.utid
        LEFT JOIN process ON thread.upid = process.upid
        WHERE slice.dur > 0 AND slice.ts BETWEEN {scroll_start_ns} AND {scroll_end_ns}
        GROUP BY process_name, thread_name
        ORDER BY total_dur_ms DESC
        LIMIT 20;
        '''))

    return metrics, present_counter, jank_counter, layer_counter, top_sched, top_slices, sorted(cols)


def main():
    TRACE_DIR.mkdir(exist_ok=True)
    REPORT_DIR.mkdir(exist_ok=True)
    serial = get_serial()
    browser_pkg = get_default_browser(serial)
    if not browser_pkg:
        raise RuntimeError('No browser package found')

    ts = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    slug = f'browser-news-scroll-{ts}'
    remote_trace = f'/data/misc/perfetto-traces/{slug}.perfetto-trace'
    local_trace = TRACE_DIR / f'{slug}.perfetto-trace'
    report_json = REPORT_DIR / f'{slug}-summary.json'
    report_txt = REPORT_DIR / f'{slug}-analysis.txt'
    top_sched_csv = REPORT_DIR / f'{slug}-top-sched.csv'
    top_slices_csv = REPORT_DIR / f'{slug}-top-slices.csv'

    config_text = CONFIG.read_text(encoding='utf-8')
    perfetto = subprocess.Popen(
        ['adb', '-s', serial, 'shell', 'perfetto', '--txt', '-c', '-', '-o', remote_trace],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    perfetto.stdin.write(config_text)
    perfetto.stdin.close()

    time.sleep(1.5)
    adb(serial, 'shell', 'input', 'keyevent', 'KEYCODE_WAKEUP')
    adb(serial, 'shell', 'wm', 'dismiss-keyguard')
    adb(serial, 'shell', 'input', 'keyevent', 'KEYCODE_HOME')
    time.sleep(0.8)
    adb(serial, 'shell', 'am', 'start', '-a', 'android.intent.action.VIEW', '-d', URL, browser_pkg)
    time.sleep(2.8)

    markers = []
    swipes = [
        ('swipe1', ('540', '1850', '540', '650', '350')),
        ('swipe2', ('540', '1750', '540', '500', '420')),
        ('swipe3', ('540', '1700', '540', '800', '280')),
        ('swipe4', ('540', '1800', '540', '900', '500')),
    ]
    scroll_start_ns = None
    scroll_end_ns = None
    for i, (name, coords) in enumerate(swipes):
        t0 = device_uptime_ns(serial)
        if scroll_start_ns is None:
            scroll_start_ns = t0
        markers.append({'event': name + '_start', 'uptime_ns': t0, 'coords': coords})
        res = adb(serial, 'shell', 'input', 'swipe', *coords, timeout=10)
        if res.returncode != 0:
            raise RuntimeError(f'swipe failed: {res.stderr or res.stdout}')
        t1 = device_uptime_ns(serial)
        scroll_end_ns = t1
        markers.append({'event': name + '_end', 'uptime_ns': t1})
        if i != len(swipes) - 1:
            time.sleep(0.55 if i % 2 == 0 else 0.8)

    try:
        perfetto.wait(timeout=30)
    except subprocess.TimeoutExpired:
        perfetto.kill()
        raise RuntimeError('perfetto timeout')
    if perfetto.returncode != 0:
        raise RuntimeError('perfetto failed: ' + ((perfetto.stderr.read() if perfetto.stderr else '') or (perfetto.stdout.read() if perfetto.stdout else '')))

    pull = adb(serial, 'pull', remote_trace, str(local_trace), timeout=30)
    if pull.returncode != 0:
        raise RuntimeError('adb pull failed: ' + (pull.stderr or pull.stdout))

    metrics, present_counter, jank_counter, layer_counter, top_sched, top_slices, cols = analyze(local_trace, scroll_start_ns, scroll_end_ns, browser_pkg)
    out = {
        'serial': serial,
        'browser_package': browser_pkg,
        'url': URL,
        'trace_path': str(local_trace),
        'report_txt': str(report_txt),
        'report_json': str(report_json),
        'top_sched_csv': str(top_sched_csv),
        'top_slices_csv': str(top_slices_csv),
        'markers': markers,
        'metrics': metrics,
        'present_type_counts': dict(present_counter),
        'jank_type_counts': dict(jank_counter),
        'browser_layer_counts': dict(layer_counter),
        'actual_frame_timeline_columns': cols,
    }
    report_json.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')

    with top_sched_csv.open('w', encoding='utf-8', newline='') as f:
        w = csv.writer(f)
        w.writerow(['process_name', 'pid', 'running_ms', 'slices'])
        for r in top_sched:
            w.writerow([getattr(r, 'process_name', ''), getattr(r, 'pid', ''), getattr(r, 'running_ms', ''), getattr(r, 'slices', '')])
    with top_slices_csv.open('w', encoding='utf-8', newline='') as f:
        w = csv.writer(f)
        w.writerow(['process_name', 'thread_name', 'total_dur_ms', 'slice_count'])
        for r in top_slices:
            w.writerow([getattr(r, 'process_name', ''), getattr(r, 'thread_name', ''), getattr(r, 'total_dur_ms', ''), getattr(r, 'slice_count', '')])

    lines = []
    lines.append(f"serial={serial}")
    lines.append(f"browser_package={browser_pkg}")
    lines.append(f"url={URL}")
    lines.append(f"trace_path={local_trace}")
    lines.append(f"scroll_window_ns={scroll_start_ns}..{scroll_end_ns}")
    lines.append(f"frame_count={metrics['frame_count']}")
    lines.append(f"dropped_frame_count={metrics['dropped_frame_count']}")
    lines.append(f"late_present_count={metrics['late_present_count']}")
    lines.append(f"janky_count={metrics['janky_count']}")
    lines.append(f"avg_frame_dur_ms={metrics['avg_frame_dur_ms']}")
    lines.append(f"max_frame_dur_ms={metrics['max_frame_dur_ms']}")
    lines.append('present_type_counts=' + json.dumps(dict(present_counter), ensure_ascii=False))
    lines.append('jank_type_counts=' + json.dumps(dict(jank_counter), ensure_ascii=False))
    lines.append('browser_layer_counts=' + json.dumps(dict(layer_counter), ensure_ascii=False))
    lines.append('top_sched=')
    for r in top_sched[:10]:
        lines.append(f"  {getattr(r,'process_name','')} pid={getattr(r,'pid','')} running_ms={getattr(r,'running_ms','')} slices={getattr(r,'slices','')}")
    lines.append('top_slices=')
    for r in top_slices[:10]:
        lines.append(f"  {getattr(r,'process_name','')} / {getattr(r,'thread_name','')} total_dur_ms={getattr(r,'total_dur_ms','')} slice_count={getattr(r,'slice_count','')}")
    report_txt.write_text('\n'.join(lines), encoding='utf-8')
    print('\n'.join(lines))


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print(f'ERROR: {e}', file=sys.stderr)
        sys.exit(1)
