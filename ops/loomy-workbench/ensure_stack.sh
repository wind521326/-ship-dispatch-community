#!/usr/bin/env bash
sysctl -w fs.inotify.max_user_watches=524288 fs.inotify.max_user_instances=1024 fs.inotify.max_queued_events=65536 >/dev/null 2>&1 || true
PORT_ARG="${1:-6080}"
export DISPLAY=:0
export XDG_RUNTIME_DIR=/tmp/runtime-root
export XDG_DATA_HOME=/root/.local/share
mkdir -p "$XDG_RUNTIME_DIR" /run/dbus
chmod 700 "$XDG_RUNTIME_DIR"

if [ ! -S /run/dbus/system_bus_socket ]; then
  dbus-daemon --system --fork 2>/dev/null || true
fi

if ! xdpyinfo -display :0 >/dev/null 2>&1; then
  nohup Xvfb :0 -screen 0 1280x640x24 -ac -nolisten tcp >/tmp/xvfb.log 2>&1 &
  for i in $(seq 1 30); do xdpyinfo -display :0 >/dev/null 2>&1 && break; sleep 0.5; done
fi

if ! pgrep -x openbox >/dev/null 2>&1; then
  nohup openbox >/tmp/openbox.log 2>&1 &
  sleep 1
fi

if ! pgrep -x x11vnc >/dev/null 2>&1; then
  nohup x11vnc -display :0 -rfbport 5900 -localhost -forever -shared -nopw >/tmp/x11vnc.log 2>&1 &
fi

if ! curl -s -m 2 http://127.0.0.1:7706/health >/dev/null 2>&1; then
  nohup python3 /opt/loomy-workbench/retry_bridge.py >>/tmp/retry_bridge.log 2>&1 &
fi

if ! pgrep -x workbuddy >/dev/null 2>&1; then
  ( cd /root && nohup bash /opt/loomy-workbench/start_wb.sh >/tmp/wb_stdout.log 2>&1 & )
fi

if ! pgrep -f '^bash /opt/loomy-workbench/stack.sh$' >/dev/null 2>&1; then
  ( cd /root && nohup bash /opt/loomy-workbench/stack.sh >/tmp/stack.log 2>&1 & )
fi

# 公网通道单实例锁（GF-93 双源抢端口）：
# supervisor 与 agentos 自启动都会拉本脚本，各自 exec 一个 websockify 抢 6080，
# 后启动者 bind 失败 → supervisor 无限重试（实测 errlog 38 万行 Address already in use），
# 端口归属在两实例间漂移 → 公网 /websockify 路由时通时 404。
# 正解：持锁者才起 websockify；无锁者发现已有监听者就直接退出，不再抢端口。
PORT_LOCK="/tmp/wb-novnc-port-${PORT_ARG}.lock"
exec 8>"$PORT_LOCK"
if ! flock -n 8; then
  # 已有实例在位，本进程不再抢端口（但上面的依赖自愈照做）
  echo "ensure_stack: 端口 ${PORT_ARG} 已有实例持锁，本进程不抢端口" >&2
  exit 0
fi

# GF-109：锁在本进程手里，但端口已被别的实例监听（典型：会话里手起的野 websockify，
# 或 supervisor 与 agentos 双起时对方已先绑）→ 不抢端口、也不杀对方，改为待命循环：
# 保持 supervisor 的 program 处于 RUNNING（不再 1 秒 1 次无限重启刷 30MB 日志），
# 每 60 秒探一次端口，对方一旦消失立刻 exec websockify 接管。
if ss -ltn 2>/dev/null | grep -qE "[:.]${PORT_ARG}[[:space:]]"; then
  echo "ensure_stack: 端口 ${PORT_ARG} 已被占用，进入待命接管（每60s探一次）" >&2
  while ss -ltn 2>/dev/null | grep -qE "[:.]${PORT_ARG}[[:space:]]"; do
    sleep 60
  done
  echo "ensure_stack: 端口 ${PORT_ARG} 已空出，接管启动 websockify" >&2
fi

# 起 websockify 前先清掉历史残留的孤儿实例（父进程已死的），避免 SO_REUSEADDR 下双实例并存
for p in $(pgrep -f "websockify --web .*0.0.0.0:${PORT_ARG}" 2>/dev/null); do
  ppid=$(ps -o ppid= -p "$p" 2>/dev/null | tr -d ' ')
  if [ -n "$ppid" ] && [ "$ppid" != "$$" ] && ! ps -p "$ppid" >/dev/null 2>&1; then
    kill "$p" 2>/dev/null || true
  fi
done

# 关闭继承的端口锁 fd 8（GF-102 同源：websockify fork 子进程若继承锁 fd，主进程死后子进程仍持锁形成假锁）
exec websockify --web /opt/loomy-workbench/webroot 0.0.0.0:${PORT_ARG} 127.0.0.1:5900 8>&-
