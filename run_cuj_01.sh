set -euo pipefail
SERIAL="$1"
REMOTE_TRACE="$2"
CONFIG="/home/user/.openclaw/workspace/config.ptbx"
adb -s "$SERIAL" shell rm -f "$REMOTE_TRACE"
adb -s "$SERIAL" push "$CONFIG" /data/local/tmp/config.ptbx >/dev/null
adb -s "$SERIAL" shell "perfetto --txt -c /data/local/tmp/config.ptbx -o '$REMOTE_TRACE' >/dev/null 2>&1 &"
sleep 1
adb -s "$SERIAL" shell input keyevent KEYCODE_WAKEUP || true
adb -s "$SERIAL" shell input keyevent 82 || true
adb -s "$SERIAL" shell wm dismiss-keyguard || true
adb -s "$SERIAL" shell input swipe 540 1800 540 600 200 || true
adb -s "$SERIAL" shell input keyevent KEYCODE_HOME || true
sleep 12
adb -s "$SERIAL" pull "$REMOTE_TRACE" /home/user/.openclaw/workspace/ >/dev/null
printf '%s\n' "/home/user/.openclaw/workspace/$(basename "$REMOTE_TRACE")"
