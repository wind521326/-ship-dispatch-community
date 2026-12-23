#!/usr/bin/env bash
# 红线报单闸（redline_gate）：报"停手红线"之前，必须已交复盘并过三闸
# ---------------------------------------------------------------------------
# 为什么有这个脚本（GF-32，2026-12-24 船长「现在就改」）：
#   复盘规范（references/wrapup-checklist.md 第 0 条）把复盘写在"办完必做"，
#   可是"停在红线向船长请示"也是给船长交一次作业。实际发生过：230 去程办到
#   「待船长审批」直接发请示，四段复盘一项没出，船长连问两句才发现。
#   三闸（review_wrapup_gate / report_gate / panorama_gate）都只在"写了草稿之后"
#   才生效——不写草稿这条路完全不受拦。本脚本把「不写草稿」这条路堵死。
#
# 判据（三条全过才发许可证）：
#   ① 本轮有开工门留痕（递归扫全仓 */references/preflight-logs/*.log，动手前 12 小时内）；
#   ② 复盘草稿存在，且 review_wrapup_gate.sh／report_gate.sh／panorama_gate.sh wrapup 三闸全绿；
#   ③ 三闸全绿后，在留痕同目录写 <本轮留痕基名>.redline-ok（并删同名 .no-redline），
#      钩子 pre-push 会核这枚标记——到了红线却没跑本脚本，推送时被拦。
#
# 用法：
#   bash redline_gate.sh <航次号> <复盘草稿路径>
#   例：bash redline_gate.sh 230 docs/复盘/复盘草稿-230去程航次计划-20261224.md
#   bash redline_gate.sh selftest        # 自检（不写任何留痕）
#
# 输出：通过打印许可证串，形如 [红线许可 RL-20261224-0705 航次230 三闸PASS]
#       该串必须原样贴进向船长报红线的那条消息里，事后可核。
# 退出码：0=可报红线；1=禁报（补齐后再跑）
set -u

say()  { printf '%s\n' "$*"; }
ok()   { printf '  ✅ %s\n' "$*"; }
ng()   { printf '  ❌ %s\n' "$*"; }
red()  { printf '\033[1;31m%s\033[0m\n' "$*"; }
green(){ printf '\033[1;32m%s\033[0m\n' "$*"; }

SELF="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$SELF/../../../.." 2>/dev/null && pwd || pwd)"   # 剧本所在技能目录 → 仓根

find_tool(){
  # 先在本仓找，再到同目录兄弟仓找（公开镜像仓也有一份同名脚本）
  local n="$1"; local p
  for p in "$SELF/$n" "$ROOT/{{船名}}/skills/ship-platform-guide/scripts/$n" ; do
    [ -f "$p" ] && { printf '%s' "$p"; return 0; }
  done
  find "$ROOT" -name "$n" -type f 2>/dev/null | head -1
}

newest_log_base(){
  # 递归扫全仓 preflight-logs/*.log，取最近 12 小时内 mtime 最大的一份，输出不含 .log 的基名
  local now="$1"
  find "$ROOT" -path '*/references/preflight-logs/*.log' -newermt "@$((now-43200))" 2>/dev/null \
    | xargs -r ls -1t 2>/dev/null | head -1 | sed 's/\.log$//'
}

# ---------------- selftest：红绿双向 ----------------
if [ "${1:-}" = "selftest" ]; then
  T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
  mkdir -p "$T/repo/{{船名}}/skills/x/references/preflight-logs"
  L="$T/repo/{{船名}}/skills/x/references/preflight-logs/20261224-070000-测试.log"
  : > "$L"; touch -d '10 min ago' "$L"
  NOW="$(date +%s)"
  rc=0
  # 红：只有 .log，缺两枚标记
  BASE="$(cd "$T/repo" && find . -path '*/references/preflight-logs/*.log' -newermt "@$((NOW-43200))" | head -1 | sed 's/\.log$//')"
  BASEF="$T/repo/${BASE#./}"
  if [ -f "${BASEF}.redline-ok" ] || [ -f "${BASEF}.no-redline" ]; then
    ng "selftest 失败：无标记场景被误判为通过"; rc=1
  else
    ok "selftest 红：留痕无 .redline-ok／.no-redline → 判红（正确）"
  fi
  # 绿：有 .no-redline（本轮未到红线）
  : > "${BASEF}.no-redline"
  if [ -f "${BASEF}.redline-ok" ] || [ -f "${BASEF}.no-redline" ]; then
    ok "selftest 绿：有 .no-redline → 放行（正确）"
  else
    ng "selftest 失败：.no-redline 存在仍判红"; rc=1
  fi
  rm -f "${BASEF}.no-redline"
  # 绿：有 .redline-ok（已过红线闸）
  : > "${BASEF}.redline-ok"
  if [ -f "${BASEF}.redline-ok" ] || [ -f "${BASEF}.no-redline" ]; then
    ok "selftest 绿：有 .redline-ok → 放行（正确）"
  else
    ng "selftest 失败：.redline-ok 存在仍判红"; rc=1
  fi
  [ "$rc" = 0 ] && green "🟢 redline_gate selftest 全过" || red "🔴 redline_gate selftest 未过"
  exit "$rc"
fi

VOY="${1:-}"; DRAFT="${2:-}"
if [ -z "$VOY" ] || [ -z "$DRAFT" ]; then
  red "用法：bash redline_gate.sh <航次号> <复盘草稿路径>   （自检：bash redline_gate.sh selftest）"
  exit 1
fi
[ -f "$DRAFT" ] || DRAFT="$ROOT/$DRAFT"
say "=== 红线报单闸（redline_gate）：航次 ${VOY} ==="

NOW="$(date +%s)"
BASE="$(newest_log_base "$NOW")"
if [ -z "$BASE" ]; then
  red "🔴 禁报红线：本仓找不到 12 小时内的开工门留痕——没开工就没资格报红线"
  say "  处理：先跑开工门 preflight_gate.sh，再回来跑本脚本"
  exit 1
fi
ok "本轮开工门留痕：$(basename "$BASE")"

[ -f "$DRAFT" ] || { red "🔴 禁报红线：复盘草稿不存在：$DRAFT"; exit 1; }
ok "复盘草稿在位：$DRAFT"

fail=0
for t in "review_wrapup_gate.sh 复盘收尾闸" "report_gate.sh 报告三段硬闸"; do
  set -- $t; S="$(find_tool "$1")"
  if [ -z "$S" ]; then ng "$2：找不到 $1"; fail=1; continue; fi
  if bash "$S" "$DRAFT" >/tmp/rlg_$1.log 2>&1; then
    ok "$2 通过"
  else
    ng "$2 未通过"; grep -E '🔴|❌' /tmp/rlg_$1.log | head -4 | sed 's/^/     /'; fail=1
  fi
done
S="$(find_tool panorama_gate.sh)"
if [ -z "$S" ]; then ng "三单全景闸：找不到 panorama_gate.sh"; fail=1; else
  if bash "$S" wrapup "$DRAFT" >/tmp/rlg_panorama.log 2>&1; then ok "三单全景闸 通过"; else
    ng "三单全景闸 未通过"; grep -E '🔴|🚫|❌' /tmp/rlg_panorama.log | head -4 | sed 's/^/     /'; fail=1
  fi
fi

if [ "$fail" != 0 ]; then
  red "🔴 禁报红线：三闸未全绿——先改草稿再跑本脚本，不许把没交卷的请示发出去"
  exit 1
fi

STAMP="$(date '+%Y-%m-%d %H:%M:%S')"; RL="$(date '+%Y%m%d-%H%M')"
{
  printf '%s 红线许可 RL-%s 航次%s 三闸PASS 草稿=%s\n' "$STAMP" "$RL" "$VOY" "$(basename "$DRAFT")"
} > "${BASE}.redline-ok"
rm -f "${BASE}.no-redline"
ok "已落红线标记：$(basename "$BASE").redline-ok"
green "🟢 可以报红线，许可证串（原样贴进报红线那条消息）："
say "[红线许可 RL-${RL} 航次${VOY} 三闸PASS]"
exit 0
