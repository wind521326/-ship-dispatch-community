#!/usr/bin/env bash
export DISPLAY=:0
export XDG_RUNTIME_DIR=/tmp/runtime-root
export XDG_DATA_HOME=/root/.local/share
export LANG=zh_CN.UTF-8 LC_ALL=C.UTF-8
export DBUS_SESSION_BUS_ADDRESS=unix:path=/tmp/runtime-root/bus
export GTK_IM_MODULE=fcitx QT_IM_MODULE=fcitx XMODIFIERS=@im=fcitx INPUT_METHOD=fcitx SDL_IM_MODULE=fcitx
export WM_RES=1280x640x24
mkdir -p "$XDG_RUNTIME_DIR" /run/dbus
chmod 700 "$XDG_RUNTIME_DIR"
sysctl -w fs.inotify.max_user_watches=524288 fs.inotify.max_user_instances=1024 fs.inotify.max_queued_events=65536 >/dev/null 2>&1 || true
dbus-daemon --system --fork 2>/dev/null || true
if [ ! -S /tmp/runtime-root/bus ]; then
  dbus-daemon --session --address=unix:path=/tmp/runtime-root/bus --fork
fi

STARTED_PIDS=""
if ! xdpyinfo -display :0 >/dev/null 2>&1; then
  Xvfb :0 -screen 0 "$WM_RES" -ac -nolisten tcp >/tmp/xvfb.log 2>&1 &
  XVFB_PID=$!
  STARTED_PIDS="$STARTED_PIDS $XVFB_PID"
  for i in $(seq 1 30); do xdpyinfo -display :0 >/dev/null 2>&1 && break; sleep 0.5; done
fi
if ! pgrep -x openbox >/dev/null 2>&1; then
  openbox >/tmp/openbox.log 2>&1 &
  OB_PID=$!
  STARTED_PIDS="$STARTED_PIDS $OB_PID"
  sleep 1
fi
if ! pgrep -x x11vnc >/dev/null 2>&1; then
  x11vnc -display :0 -rfbport 5900 -localhost -forever -shared -nopw >/tmp/x11vnc.log 2>&1 &
  VNC_PID=$!
  STARTED_PIDS="$STARTED_PIDS $VNC_PID"
  sleep 1
fi
if ! pgrep -x fcitx5 >/dev/null 2>&1; then
  nohup fcitx5 -d >>/tmp/fcitx5.log 2>&1 || true
fi

cleanup() { [ -n "$STARTED_PIDS" ] && kill $STARTED_PIDS 2>/dev/null; }
trap cleanup EXIT

while true; do
  if ! curl -s -m 2 http://127.0.0.1:7706/health >/dev/null 2>&1; then
    python3 /opt/loomy-workbench/retry_bridge.py >>/tmp/retry_bridge.log 2>&1 &
  fi
  if ! pgrep -f "[i]me_bridge.py" >/dev/null 2>&1; then
    nohup python3 /opt/loomy-workbench/ime_bridge.py >>/tmp/ime_bridge.log 2>&1 &
  fi
  if ! pgrep -x workbuddy >/dev/null 2>&1; then
    ( cd /root && nohup bash /opt/loomy-workbench/start_wb.sh >>/tmp/wb_stdout.log 2>&1 & )
  fi
  # 选对主窗口（名称精确为 WorkBuddy 且宽度>=800），避免命中 10x10 辅助窗口
  WID=$(wmctrl -l 2>/dev/null | awk '$4=="WorkBuddy"{print $1; exit}')
  if [ -n "$WID" ]; then
    SWH=$(xdpyinfo -display :0 2>/dev/null | awk '/dimensions:/{print $2; exit}')
    SW=${SWH%x*}; SH=${SWH#*x}
    read WX WY WW WH < <(xdotool getwindowgeometry --shell "$WID" 2>/dev/null | awk -F= '/^X=/{x=$2}/^Y=/{y=$2}/^WIDTH=/{w=$2}/^HEIGHT=/{h=$2}END{print x, y, w, h}')
    if [ -n "${SW:-}" ] && [ "${SW:-0}" -gt 0 ] 2>/dev/null; then
      if [ "${WW:-0}" != "$SW" ] || [ "${WH:-0}" != "$SH" ] || [ "${WX:-0}" != "0" ] || [ "${WY:-0}" != "0" ]; then
        wmctrl -i -r "$WID" -b add,maximized_vert,maximized_horz >/dev/null 2>&1 || true
        wmctrl -i -r "$WID" -e 0,0,0,"$SW","$SH" >/dev/null 2>&1 || true
      fi
    fi
  fi
  sleep 3
done
