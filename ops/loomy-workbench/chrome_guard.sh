#!/bin/bash
# Chrome 9333 常驻守护（GF-110）
# 旧版 /tmp/chrome_guard.sh 三个毛病：
#   1) 探活 curl max-time 2，Chrome 忙（页面加载/截图/大 JS）时 2 秒回不了 /json/version 就 pkill -9，
#      正在办单的浏览器被自己人杀掉 → 会话里反复出现「Chrome 又被清理了」；
#   2) 无单实例锁，多会话各起一份互相杀；
#   3) 放在 /tmp 且靠某个会话的 bash 工具拉起，沙箱休眠重启就没人拉起。
# 本版：flock 单实例 + 探活 8 秒 + 连续 2 次失败才重启 + 日志超 5MB 自动截断。
LOG=/tmp/chrome-cdp.log
LOCK=/tmp/chrome_guard.lock
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export PATH

mkdir -p /root/chrome-cdp
exec 9>"$LOCK"
flock -n 9 || exit 0

probe() {
  curl -s --noproxy '*' --max-time 8 http://127.0.0.1:9333/json/version >/dev/null 2>&1
}

start_chrome() {
  setsid google-chrome-stable --headless=new --remote-debugging-port=9333 \
    --user-data-dir=/root/chrome-cdp --ignore-certificate-errors \
    --no-first-run --no-default-browser-check --disable-session-crashed-bubble \
    --disable-popup-blocking --disable-gpu --disable-software-rasterizer \
    --no-sandbox --disable-dev-shm-usage \
    --remote-allow-origins=* \
    --start-maximized about:blank < /dev/null >> "$LOG" 2>&1 9>&- &
  sleep 3
}

fails=0
while true; do
  if probe; then
    fails=0
  else
    fails=$((fails + 1))
    if [ "$fails" -ge 2 ]; then
      # 复位前再给一次机会，避免忙时误杀正在使用的浏览器
      sleep 2
      if ! probe; then
        echo "$(date '+%F %T') 9333 连续探活失败，重启 chrome" >>"$LOG"
        pkill -9 -f 'remote-debugging-port=9333' 2>/dev/null
        sleep 1
        start_chrome
      fi
      fails=0
    fi
  fi
  [ -f "$LOG" ] && [ "$(stat -c%s "$LOG" 2>/dev/null || echo 0)" -gt 5242880 ] && : > "$LOG"
  sleep 6
done
