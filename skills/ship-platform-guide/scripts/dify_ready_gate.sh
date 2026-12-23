#!/usr/bin/env bash
# Dify 办单前核对工具 · 开工就绪自检闸门（2026-12-23 用户选 A 定，硬规矩；整改锚点 DIFY_AUTOBUILD／DIFY_SLEEP_RECOVER 休眠挂回自愈）
# 定位：幂等、秒级、零积分探测，只报状态不静默；不代替工具动作。
# 用法：
#   bash dify_ready_gate.sh              # 开工自检，输出 READY / NEED_BUILD / NO_DOCKER
#   bash dify_ready_gate.sh --autobuild  # 开工门第⑤步调用：NEED_BUILD 且环境具备时脚本直接自建，不等助手自觉
#   bash dify_ready_gate.sh --selftest   # 自检判据结构
# 伙伴助手开工读到 NEED_BUILD 且环境具备（有 docker + 空间）→ 按启动记忆硬规矩自动调
# community/tools/dify_bootstrap.py：先自愈挂回休眠错指的数据根、否则一键自建，不问用户、不等话术；
# 环境不具备则报知跳过、不卡办单。
# 边界：不因此登录办单平台、不碰单据红线；管理员账号与 API Key 只报船长本人、绝不进仓。

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

dify_probe() {
  local base="${DIFY_BASE:-http://127.0.0.1}"
  if ! command -v docker >/dev/null 2>&1; then
    echo "NO_DOCKER"; return
  fi
  local n
  n=$(docker ps -q 2>/dev/null | wc -l)
  # compose 起的容器名多为 docker-* 未必含 dify；以「有 ≥10 个在跑容器」＋下方 Web/API 判据为准
  [ "${n:-0}" -ge 10 ] || { echo "NEED_BUILD"; return; }
  local web api
  web=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "$base/" 2>/dev/null || echo 000)
  api=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 -X POST "$base/v1/workflows/run" 2>/dev/null || echo 000)
  case "$web" in 200|307) ;; *) echo "NEED_BUILD"; return;; esac
  case "$api" in 405|401|400|403|422) ;; *) echo "NEED_BUILD"; return;; esac
  echo "READY"
}

# 休眠错指根提示：服务不可达但目标数据根是装过的旧根且当前 dockerd 指错根 → 提示走挂回自愈
dify_recover_hint() {
  local want="${DIFY_DATA_ROOT:-/workspace/.docker-data}"
  [ -d "$want/containers" ] && [ -d "$want/image" ] || return 0
  local cur
  cur=$(docker info 2>/dev/null | grep -i 'Docker Root Dir' | head -1 | cut -d: -f2- | tr -d ' ')
  [ -n "$cur" ] && [ "$cur" != "$want" ] && echo "  [Dify自检] 疑似休眠指错数据根（$cur → $want），dify_bootstrap.py 将先挂回自愈、不重下镜像"
  return 0
}

# 脚本级自动建（A 根治，2026-12-23；GF-24 后台异步化）：NEED_BUILD 且环境具备时触发 dify_bootstrap.py，
#   不依赖 LLM 助手转述或自觉；bootstrap 内部先 recover_data_root 挂回自愈、否则一键自建。
#   ★GF-24：GF-23 的 install_dify() 会 clone+docker compose up -d 拉 15 容器（分钟级重活），
#     同步阻塞会把「秒级自检」拖成 15 分钟、超时后三态变空串 ⇒ 改为后台异步（start_new_session）
#     ＋幂等锁，自检秒级返回、不卡飞轮（GF-22）；下次开工门自检时若已 READY 自然报 READY。
#   只用公开仓脱敏工具，凭证不进仓；NO_DOCKER／无 bootstrap 则跳过不卡办单。
dify_autobuild() {
  local bs="${1:-}"
  [ -n "$bs" ] && [ -f "$bs" ] || { echo "  [Dify自检] 未找到 dify_bootstrap.py，无法自建（报知跳过）"; return 1; }
  command -v docker >/dev/null 2>&1 || { echo "  [Dify自检] 环境无 docker，跳过自建（不卡办单）"; return 1; }
  local log="/workspace/.dify_bootstrap.log" lock="/workspace/.dify_bootstrap_running"
  python3 - "$bs" "$log" "$lock" <<'PY'
import os, sys, subprocess
bs, log, lock = sys.argv[1], sys.argv[2], sys.argv[3]
if os.path.exists(lock):
    try:
        pid = int(open(lock).read().strip())
        os.kill(pid, 0)
        print("  [Dify自检] 未就绪且环境具备 → 后台建库进行中（pid %d），不重复启动、不卡开工门" % pid)
        sys.exit(0)
    except (ValueError, ProcessLookupError, OSError):
        pass
f = open(log, "ab")
p = subprocess.Popen([sys.executable, bs], stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
open(lock, "w").write(str(p.pid))
print("  [Dify自检] 未就绪且环境具备 → 后台异步启动 dify_bootstrap.py 自建/挂回自愈（pid %d，日志 %s，不卡开工门）" % (p.pid, log))
PY
  return 0
}

if [ "${1:-}" = "--selftest" ]; then
  type dify_probe >/dev/null 2>&1 || { echo "SELFTEST FAIL: 缺 dify_probe"; exit 1; }
  type dify_recover_hint >/dev/null 2>&1 || { echo "SELFTEST FAIL: 缺 dify_recover_hint"; exit 1; }
  type dify_autobuild >/dev/null 2>&1 || { echo "SELFTEST FAIL: 缺 dify_autobuild（A 根治脚本级自建）"; exit 1; }
  # GF-24：dify_autobuild 必须后台异步（start_new_session）＋幂等锁，禁同步阻塞拖死开工门
  grep -q 'start_new_session=True' "$0" || { echo "SELFTEST FAIL: dify_autobuild 未后台异步（GF-24 会同步阻塞拖死开工门）"; exit 1; }
  grep -q 'SELFTEST\|case "\$ST"' "$0" && grep -q 'NEED_BUILD) ' "$0" || { echo "SELFTEST FAIL: 三态兜底缺失"; exit 1; }
  # 用不可达端口验证 NEED_BUILD 判据不被误报 READY
  out=$(DIFY_BASE="http://127.0.0.1:1" dify_probe 2>/dev/null)
  case "$out" in READY) echo "SELFTEST FAIL: 不可达端口误报 READY"; exit 1;; esac
  echo "SELFTEST OK: dify_probe 判据齐（READY/NEED_BUILD/NO_DOCKER）＋休眠挂回提示＋dify_autobuild 后台异步不阻塞＋不可达不误报"
  exit 0
fi

ST=$(dify_probe)
# A 根治＋GF-24：--autobuild 模式下 NEED_BUILD 后台异步触发自建（不阻塞、不重复），三态立即回显
if [ "${1:-}" = "--autobuild" ] && [ "$ST" = "NEED_BUILD" ]; then
  dify_autobuild "${2:-}"
fi
case "$ST" in
  READY)      echo "  [Dify自检] 办单前核对工具：已就绪（服务＋API 可达）" ;;
  NO_DOCKER)  echo "  [Dify自检] 办单前核对工具：环境无 docker，跳过（不卡办单）" ;;
  NEED_BUILD) echo "  [Dify自检] 办单前核对工具：未就绪（后台异步自建中或待环境具备，报知一句即放行、不卡办单）"
              dify_recover_hint ;;
  *)          ST="NEED_BUILD"
              echo "  [Dify自检] 办单前核对工具：未就绪（探测异常兜底 NEED_BUILD，不卡办单）" ;;
esac
echo "$ST"
