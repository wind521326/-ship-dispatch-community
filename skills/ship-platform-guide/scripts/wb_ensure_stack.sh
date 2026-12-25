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

exec websockify --web /opt/loomy-workbench/webroot 0.0.0.0:${PORT_ARG} 127.0.0.1:5900
