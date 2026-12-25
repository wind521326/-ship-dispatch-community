#!/usr/bin/env bash
sysctl -w fs.inotify.max_user_watches=524288 fs.inotify.max_user_instances=1024 fs.inotify.max_queued_events=65536 >/dev/null 2>&1 || true
python3 /opt/loomy-workbench/wb_desktop_ui_patch.py >/dev/null 2>&1 || true
pkill -x workbuddy 2>/dev/null || true
pkill -f 'cli/bin/codebuddy' 2>/dev/null || true
pkill -f 'codebuddy-lite-wb.mjs' 2>/dev/null || true
sleep 2
mkdir -p /tmp/runtime-root /run/dbus
chmod 700 /tmp/runtime-root
dbus-daemon --system --fork 2>/dev/null || true
export XDG_RUNTIME_DIR=/tmp/runtime-root
# Clean environment: strip cloud-agent CODEBUDDY_*/ACC_*/IDE_* vars so desktop CLI restores desktop auth
exec env -i \
  HOME=/root USER=root LOGNAME=root SHELL=/bin/bash \
  PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  DISPLAY=:0 XDG_RUNTIME_DIR=/tmp/runtime-root XDG_DATA_HOME=/root/.local/share \
  LANG=zh_CN.UTF-8 LC_ALL=C.UTF-8 WORKBUDDY_MENU_LOCALE=zh-CN DBUS_SYSTEM_BUS_ADDRESS=unix:path=/var/run/dbus/system_bus_socket \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/tmp/runtime-root/bus \
  GTK_IM_MODULE=fcitx QT_IM_MODULE=fcitx XMODIFIERS=@im=fcitx INPUT_METHOD=fcitx SDL_IM_MODULE=fcitx \
  NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost \
  ACC_PRODUCT_CONFIG_PATH=/opt/loomy-workbench/product-override.json \
  /opt/WorkBuddy/workbuddy --no-sandbox --disable-gpu --disable-dev-shm-usage --lang=zh-CN --remote-debugging-port=9222 --remote-allow-origins=*
