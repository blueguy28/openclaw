#!/bin/bash
set -euo pipefail
cd /home/user/.openclaw/workspace
SERIAL=$(adb devices | awk 'NR>1 && $2=="device" {print $1; exit}')
if [[ -z "${SERIAL:-}" ]]; then
  echo "No adb device connected" >&2
  exit 1
fi
TS=$(date -u +%Y%m%dT%H%M%SZ)
BASE="camera-video-perfetto-${TS}"
OUTDIR="captures/${BASE}"
mkdir -p "$OUTDIR" "$OUTDIR/frames"
REMOTE_VIDEO="/sdcard/${BASE}.mp4"
REMOTE_TRACE="/data/misc/perfetto-traces/${BASE}.perfetto-trace"
LOCAL_VIDEO="$OUTDIR/${BASE}.mp4"
LOCAL_TRACE="$OUTDIR/${BASE}.perfetto-trace"
META="$OUTDIR/metadata.txt"
LOG="$OUTDIR/run.log"

exec > >(tee "$LOG") 2>&1

echo "serial=$SERIAL" | tee "$META"
echo "base=$BASE" | tee -a "$META"
echo "start_utc=$(date -u --iso-8601=seconds)" | tee -a "$META"

aadb(){ adb -s "$SERIAL" "$@"; }

# Prep device.
aadb shell input keyevent KEYCODE_WAKEUP || true
aadb shell wm dismiss-keyguard || true
aadb shell input keyevent KEYCODE_HOME || true
aadb shell am force-stop com.sec.android.app.camera || true
sleep 1

aadb shell rm -f "$REMOTE_VIDEO" "$REMOTE_TRACE" || true

# Start screenrecord first.
aadb shell screenrecord --time-limit 15 --bit-rate 16000000 "$REMOTE_VIDEO" >/dev/null 2>&1 &
SR_PID=$!
echo "host_screenrecord_pid=$SR_PID" | tee -a "$META"
sleep 2

# Start perfetto in background; config duration is 10s.
cat config.ptbx | adb -s "$SERIAL" shell perfetto --txt -c - -o "$REMOTE_TRACE" >/tmp/${BASE}.perfetto.stdout 2>/tmp/${BASE}.perfetto.stderr &
PF_PID=$!
echo "host_perfetto_pid=$PF_PID" | tee -a "$META"
sleep 2

echo "launch_monotonic_before=$(date +%s.%N)" | tee -a "$META"
aadb shell am start -W -a android.media.action.STILL_IMAGE_CAMERA | tee "$OUTDIR/am_start.txt"
echo "launch_monotonic_after=$(date +%s.%N)" | tee -a "$META"

sleep 6
wait "$PF_PID"
# Try graceful stop of screenrecord after capture window.
adb -s "$SERIAL" shell pkill -INT screenrecord || true
wait "$SR_PID" || true
sleep 1

aadb pull "$REMOTE_VIDEO" "$LOCAL_VIDEO"
aadb pull "$REMOTE_TRACE" "$LOCAL_TRACE"
aadb shell rm -f "$REMOTE_VIDEO" "$REMOTE_TRACE" || true

echo "video_path=$LOCAL_VIDEO" | tee -a "$META"
echo "trace_path=$LOCAL_TRACE" | tee -a "$META"
echo "perfetto_stdout=/tmp/${BASE}.perfetto.stdout" | tee -a "$META"
echo "perfetto_stderr=/tmp/${BASE}.perfetto.stderr" | tee -a "$META"

gst-discoverer-1.0 "$LOCAL_VIDEO" | tee "$OUTDIR/video_info.txt"

# Extract 1 fps PNGs for quick visual inspection.
gst-launch-1.0 -q filesrc location="$LOCAL_VIDEO" ! qtdemux name=demux demux.video_0 ! h264parse ! avdec_h264 ! videoconvert ! videorate ! video/x-raw,framerate=1/1 ! pngenc ! multifilesink location="$OUTDIR/frames/frame-%02d.png"

echo "done=1" | tee -a "$META"
