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
dbus_session_alive() {
  dbus-send --session --dest=org.freedesktop.DBus --print-reply /org/freedesktop/DBus org.freedesktop.DBus.GetNameOwner string:org.freedesktop.DBus >/dev/null 2>&1
}
# 会话 D-Bus 真探活：僵死 socket 文件存在但守护进程已死时须删旧 socket 重启并让 fcitx5 重连（GF-90）
if ! dbus_session_alive; then
  rm -f /tmp/runtime-root/bus
  dbus-daemon --session --address=unix:path=/tmp/runtime-root/bus --fork
  sleep 0.5
  pkill -x fcitx5 2>/dev/null || true
  sleep 0.5
fi

# 单实例锁：同一时刻只允许一个 stack 守护循环
exec 9>/tmp/loomy-stack.lock
flock -n 9 || exit 0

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
  if ! dbus_session_alive; then
    rm -f /tmp/runtime-root/bus
    dbus-daemon --session --address=unix:path=/tmp/runtime-root/bus --fork
    sleep 0.5
    pkill -x fcitx5 2>/dev/null || true
    sleep 0.5
  fi
  if pgrep -x fcitx5 >/dev/null 2>&1 && ! fcitx5-remote --check >/dev/null 2>&1; then
    pkill -x fcitx5 2>/dev/null || true
    sleep 0.5
  fi
  if ! pgrep -x fcitx5 >/dev/null 2>&1; then
    nohup fcitx5 -d >>/tmp/fcitx5.log 2>&1 || true
  fi
  if ! curl -s -m 2 http://127.0.0.1:7706/health >/dev/null 2>&1; then
    python3 /opt/loomy-workbench/retry_bridge.py >>/tmp/retry_bridge.log 2>&1 &
  fi
  if ! pgrep -f '/opt/loomy-workbench/ime_bridge.py' >/dev/null 2>&1; then
    nohup python3 /opt/loomy-workbench/ime_bridge.py >>/tmp/ime_bridge.log 2>&1 &
  fi
  if ! pgrep -f '/opt/loomy-workbench/wb_desktop_dom_patch.py' >/dev/null 2>&1; then
    nohup python3 /opt/loomy-workbench/wb_desktop_dom_patch.py >>/tmp/wb_desktop_dom_patch.log 2>&1 &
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
  # x11vnc_handshake_watchdog：x11vnc 进程活着也可能被半开客户端卡死不发横幅，每 9 秒探测一次，连续 2 次失败自动重启
  HC_NOW=$(date +%s)
  if [ $((HC_NOW - ${LAST_XVNC_HC:-0})) -ge 9 ]; then
    LAST_XVNC_HC=$HC_NOW
    if ! pgrep -x x11vnc >/dev/null 2>&1; then x11vnc -display :0 -rfbport 5900 -localhost -forever -shared -nopw >>/tmp/x11vnc.log 2>&1 & sleep 1; fi
    if timeout 3 python3 -c "import socket;s=socket.create_connection(('127.0.0.1',5900),1.5);s.settimeout(1.5);d=s.recv(12);s.close();assert d.startswith(b'RFB ')" >/dev/null 2>&1; then
      XVNC_FAILS=0
    else
      XVNC_FAILS=$(( ${XVNC_FAILS:-0} + 1 ))
      if [ "$XVNC_FAILS" -ge 2 ]; then
        echo "$(date '+%F %T') x11vnc handshake failed twice, restarting" >>/tmp/x11vnc-watchdog.log
        pkill -x x11vnc 2>/dev/null || true
        sleep 1
        pkill -9 -x x11vnc 2>/dev/null || true
        sleep 0.5
        x11vnc -display :0 -rfbport 5900 -localhost -forever -shared -nopw >>/tmp/x11vnc.log 2>&1 &
        XVNC_FAILS=0
      fi
    fi
  fi
  sleep 3
done
