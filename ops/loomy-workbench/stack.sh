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
  dbus-daemon --session --address=unix:path=/tmp/runtime-root/bus --fork 9>&-
  sleep 0.5
  pkill -x fcitx5 2>/dev/null || true
  sleep 0.5
fi

# 单实例锁：同一时刻只允许一个 stack 守护循环
# 注意：后台子进程会继承 fd 9，主循环死后锁仍被孤儿持有形成「假锁」（GF-95），
# 故先查主循环进程是否存在，再拿 flock；所有后台子进程统一 9>&- 关闭继承 fd。
if pgrep -f '^bash /opt/loomy-workbench/stack.sh$' | grep -vqx "$$"; then
  exit 0
fi
exec 9>/tmp/loomy-stack-v2.lock
flock -n 9 || exit 0

STARTED_PIDS=""
if ! xdpyinfo -display :0 >/dev/null 2>&1; then
  Xvfb :0 -screen 0 "$WM_RES" -ac -nolisten tcp >/tmp/xvfb.log 2>&1 9>&- &
  XVFB_PID=$!
  STARTED_PIDS="$STARTED_PIDS $XVFB_PID"
  for i in $(seq 1 30); do xdpyinfo -display :0 >/dev/null 2>&1 && break; sleep 0.5; done
fi
if ! pgrep -x openbox >/dev/null 2>&1; then
  openbox >/tmp/openbox.log 2>&1 9>&- &
  OB_PID=$!
  STARTED_PIDS="$STARTED_PIDS $OB_PID"
  sleep 1
fi
if ! pgrep -x x11vnc >/dev/null 2>&1; then
  x11vnc -display :0 -rfbport 5900 -localhost -forever -shared -nopw >/tmp/x11vnc.log 2>&1 9>&- &
  VNC_PID=$!
  STARTED_PIDS="$STARTED_PIDS $VNC_PID"
  sleep 1
fi
if ! pgrep -x fcitx5 >/dev/null 2>&1; then
  nohup fcitx5 -d >>/tmp/fcitx5.log 2>&1 9>&- || true
fi

cleanup() { [ -n "$STARTED_PIDS" ] && kill $STARTED_PIDS 2>/dev/null; }
trap cleanup EXIT

while true; do
  # X 健康探针（GF-107）：Xvfb 僵死时 /tmp/.X11-unix/X0 仍可 connect 但 X 协议无响应，
  # xdpyinfo/x11vnc 全部卡住，公网 WS 101 照通、画面全黑。每 30 秒探活，连续 2 次失败自愈重启桌面栈。
  XCHK_NOW=$(date +%s)
  if [ $((XCHK_NOW - ${LAST_XCHK:-0})) -ge 30 ]; then
    LAST_XCHK=$XCHK_NOW
    if timeout 3 xdpyinfo -display :0 >/dev/null 2>&1; then
      XCHK_FAILS=0
    else
      XCHK_FAILS=$(( ${XCHK_FAILS:-0} + 1 ))
      if [ "$XCHK_FAILS" -ge 2 ]; then
        echo "$(date '+%F %T') X server unresponsive twice, restarting desktop stack" >>/tmp/x-watchdog.log
        pkill -9 -x Xvfb 2>/dev/null || true
        sleep 0.5
        rm -f /tmp/.X0-lock /tmp/.X11-unix/X0
        pkill -x openbox 2>/dev/null || true
        pkill -x x11vnc 2>/dev/null || true
        pkill -x fcitx5 2>/dev/null || true
        pkill -x workbuddy 2>/dev/null || true
        sleep 0.5
        Xvfb :0 -screen 0 "$WM_RES" -ac -nolisten tcp >/tmp/xvfb.log 2>&1 9>&- &
        for i in $(seq 1 30); do timeout 2 xdpyinfo -display :0 >/dev/null 2>&1 && break; sleep 0.5; done
        openbox >/tmp/openbox.log 2>&1 9>&- &
        sleep 1
        x11vnc -display :0 -rfbport 5900 -localhost -forever -shared -nopw >/tmp/x11vnc.log 2>&1 9>&- &
        XCHK_FAILS=0
      fi
    fi
  fi
  if ! dbus_session_alive; then
    rm -f /tmp/runtime-root/bus
    dbus-daemon --session --address=unix:path=/tmp/runtime-root/bus --fork 9>&-
    sleep 0.5
    pkill -x fcitx5 2>/dev/null || true
    sleep 0.5
  fi
  if pgrep -x fcitx5 >/dev/null 2>&1 && ! fcitx5-remote --check >/dev/null 2>&1; then
    pkill -x fcitx5 2>/dev/null || true
    sleep 0.5
  fi
  if ! pgrep -x fcitx5 >/dev/null 2>&1; then
    nohup fcitx5 -d >>/tmp/fcitx5.log 2>&1 9>&- || true
  fi
  if ! curl -s -m 2 http://127.0.0.1:7706/health >/dev/null 2>&1; then
    python3 /opt/loomy-workbench/retry_bridge.py >>/tmp/retry_bridge.log 2>&1 9>&- &
  fi
  if ! pgrep -f '/opt/loomy-workbench/ime_bridge.py' >/dev/null 2>&1; then
    nohup python3 /opt/loomy-workbench/ime_bridge.py >>/tmp/ime_bridge.log 2>&1 9>&- &
  fi
  if ! pgrep -f '/opt/loomy-workbench/wb_desktop_dom_patch.py' >/dev/null 2>&1; then
    nohup python3 /opt/loomy-workbench/wb_desktop_dom_patch.py >>/tmp/wb_desktop_dom_patch.log 2>&1 9>&- &
  fi
  # Chrome 9333 常驻守护（GF-110）：沙箱休眠重启后也要自动拉起，不再依赖某个会话里的后台命令
  if ! pgrep -f 'chrome_guard.sh' >/dev/null 2>&1; then
    setsid bash /opt/loomy-workbench/chrome_guard.sh >/dev/null 2>&1 < /dev/null 9>&- &
  fi
  if ! pgrep -x workbuddy >/dev/null 2>&1; then
    ( cd /root && nohup bash /opt/loomy-workbench/start_wb.sh >>/tmp/wb_stdout.log 2>&1 9>&- & )
  fi
  # 选对主窗口（名称精确为 WorkBuddy 且宽度>=800），避免命中 10x10 辅助窗口
  WID=$(timeout 2 wmctrl -l 2>/dev/null | awk '$4=="WorkBuddy"{print $1; exit}')
  if [ -n "$WID" ]; then
    SWH=$(timeout 2 xdpyinfo -display :0 2>/dev/null | awk '/dimensions:/{print $2; exit}')
    SW=${SWH%x*}; SH=${SWH#*x}
    read WX WY WW WH < <(timeout 2 xdotool getwindowgeometry --shell "$WID" 2>/dev/null | awk -F= '/^X=/{x=$2}/^Y=/{y=$2}/^WIDTH=/{w=$2}/^HEIGHT=/{h=$2}END{print x, y, w, h}')
    if [ -n "${SW:-}" ] && [ "${SW:-0}" -gt 0 ] 2>/dev/null; then
      if [ "${WW:-0}" != "$SW" ] || [ "${WH:-0}" != "$SH" ] || [ "${WX:-0}" != "0" ] || [ "${WY:-0}" != "0" ]; then
        timeout 2 wmctrl -i -r "$WID" -b add,maximized_vert,maximized_horz >/dev/null 2>&1 || true
        timeout 2 wmctrl -i -r "$WID" -e 0,0,0,"$SW","$SH" >/dev/null 2>&1 || true
      fi
    fi
  fi
  # x11vnc_handshake_watchdog：x11vnc 进程活着也可能被半开客户端卡死不发横幅，每 9 秒探测一次，连续 2 次失败自动重启
  HC_NOW=$(date +%s)
  if [ $((HC_NOW - ${LAST_XVNC_HC:-0})) -ge 9 ]; then
    LAST_XVNC_HC=$HC_NOW
    if ! pgrep -x x11vnc >/dev/null 2>&1; then x11vnc -display :0 -rfbport 5900 -localhost -forever -shared -nopw >>/tmp/x11vnc.log 2>&1 9>&- & sleep 1; fi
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
        x11vnc -display :0 -rfbport 5900 -localhost -forever -shared -nopw >>/tmp/x11vnc.log 2>&1 9>&- &
        XVNC_FAILS=0
      fi
    fi
  fi
  # 公网通道自愈守护（WB-PUB-GUARD，每 300 秒探活一次）：
  # 沿用单实例 pub_guard.sh 的探活/重发布函数，只做探活，不另起进程抢端口；
  # websockify 0.10 父子进程共享监听 fd 属正常单实例，禁按数量误杀（GF-94）。
  NOW=$(date +%s)
  if [ $((NOW - ${LAST_PUB_PROBE:-0})) -ge 300 ]; then
    LAST_PUB_PROBE=$NOW
    if [ -x /opt/loomy-workbench/pub_guard.sh ]; then
      timeout 60 bash /opt/loomy-workbench/pub_guard.sh --probe-once >>/tmp/wb-pub-guard.log 2>&1 9>&- || true
    fi
  fi
  sleep 3
done
