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
# 2026-12-24 豆包230评估 P1-④ 整改（自检真跑主流程＋留痕按本批锚定＋许可证串机器核验）：
#   · 旧 selftest 只测「标记文件存在与否」布尔式，未调用主流程三闸，红绿双向是假的；
#     现抽出 gate_main 函数，selftest 注入临时三闸脚本真跑主流程红绿双向。
#   · 旧主流程按「12h 内 mtime 最大」取留痕，多轮交叉会锚错；现按「最接近本批草稿
#     生成时刻且不晚于草稿」的留痕锚定，并支持 REDLINE_LOG 显式指定基名。
#   · 新增 verify_license 子命令：许可证串必须原样出现在报红线那条消息里，机器可核。
#
# 用法：
#   bash redline_gate.sh <航次号> <复盘草稿路径> [REDLINE_LOG基名]
#   例：bash redline_gate.sh 230 docs/复盘/复盘草稿-230去程航次计划-20261224.md
#   bash redline_gate.sh selftest        # 自检（注入临时环境，不写任何真留痕）
#   bash redline_gate.sh verify <许可证串> <报红线消息文件>   # 核串原样出现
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
# ★GF-43 同族修（2026-12-24）：SELF 在 <仓根>/skills/<技能>/scripts/，往上 3 层才是仓根；
#   原来 4 层算到 /workspace，find 扫 .docker-data 海量小文件卡死 6 分钟以上。
ROOT="${REDLINE_ROOT:-$(cd "$SELF/../../.." 2>/dev/null && pwd || pwd)}"   # 脚本所在技能目录 → 仓根
TOOLS_DIR="${REDLINE_TOOLS_DIR:-$SELF}"

find_tool(){
  # 先在本仓找，再到同目录兄弟仓找（公开镜像仓也有一份同名脚本）
  local n="$1"; local p
  for p in "$TOOLS_DIR/$n" "$SELF/$n" "$ROOT/昌汇688/skills/changhui688-platform-guide/scripts/$n" ; do
    [ -f "$p" ] && { printf '%s' "$p"; return 0; }
  done
  find "$ROOT" -name "$n" -type f 2>/dev/null | head -1
}

# 留痕锚定：优先 REDLINE_LOG 显式基名；否则按「最接近本批草稿生成时刻且不晚于草稿」
# 选 12 小时内的留痕（治多轮交叉锚错：不再无脑取 mtime 最大那份）。
anchor_log_base(){
  local now="$1" draft="$2"
  if [ -n "${REDLINE_LOG:-}" ]; then
    local found
    found=$(find "$ROOT" \( -name '.docker-data' -o -name '.git' \) -prune -o \
              -path '*/references/preflight-logs/*.log' -name "${REDLINE_LOG%.log}.log" -print 2>/dev/null | head -1)
    [ -n "$found" ] && { printf '%s' "${found%.log}"; return 0; }
  fi
  local dref="$now"
  [ -f "$draft" ] && dref=$(stat -c %Y "$draft" 2>/dev/null || echo "$now")
  find "$ROOT" \( -name '.docker-data' -o -name '.git' \) -prune -o \
       -path '*/references/preflight-logs/*.log' -newermt "@$((now-43200))" -print 2>/dev/null \
    | while IFS= read -r p; do
        m=$(stat -c %Y "$p" 2>/dev/null || echo 0)
        [ "$m" -le "$((dref+60))" ] && printf '%s\t%s\n' "$((dref-m))" "$p"
      done \
    | sort -n | head -1 | cut -f2- | sed 's/\.log$//'
}

# 许可证串核验：串须原样出现在报红线消息里（治"只打印不贴、事后无从核对"）
verify_license(){
  local lic="$1" msg="$2"
  if [ -z "$lic" ] || [ ! -f "$msg" ]; then
    ng "verify 用法：bash redline_gate.sh verify '<许可证串>' <报红线消息文件>"; return 1
  fi
  if grep -Fq -- "$lic" "$msg"; then
    ok "许可证串原样出现在报红线消息里：$lic"; return 0
  fi
  ng "报红线消息未原样贴出许可证串 $lic —— 须把 redline_gate 输出的许可证串一字不改写进请示消息"
  return 1
}

# 主流程（抽成函数，供 selftest 注入临时环境真跑红绿双向）
gate_main(){
  local VOY="$1" DRAFT="$2"
  say "=== 红线报单闸（redline_gate）：航次 ${VOY} ==="
  local NOW="$(date +%s)"
  local BASE="$(anchor_log_base "$NOW" "$DRAFT")"
  if [ -z "$BASE" ]; then
    red "🔴 禁报红线：本仓找不到 12 小时内、对应本批草稿的开工门留痕——没开工就没资格报红线"
    say "  处理：先跑开工门 preflight_gate.sh，再回来跑本脚本"
    return 1
  fi
  ok "本轮开工门留痕（按本批草稿锚定）：$(basename "$BASE")"

  [ -f "$DRAFT" ] || { red "🔴 禁报红线：复盘草稿不存在：$DRAFT"; return 1; }
  ok "复盘草稿在位：$DRAFT"

  local fail=0
  local t S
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
    return 1
  fi

  local STAMP="$(date '+%Y-%m-%d %H:%M:%S')"; local RL="$(date '+%Y%m%d-%H%M')"
  local LIC="[红线许可 RL-${RL} 航次${VOY} 三闸PASS]"
  {
    printf '%s 红线许可 RL-%s 航次%s 三闸PASS 草稿=%s\n' "$STAMP" "$RL" "$VOY" "$(basename "$DRAFT")"
    printf '%s\n' "$LIC"
  } > "${BASE}.redline-ok"
  rm -f "${BASE}.no-redline"
  ok "已落红线标记：$(basename "$BASE").redline-ok"
  green "🟢 可以报红线，许可证串（原样贴进报红线那条消息）："
  say "$LIC"
  return 0
}

# ---------------- selftest：注入临时环境真跑主流程红绿双向 ----------------
if [ "${1:-}" = "selftest" ]; then
  T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
  mkdir -p "$T/repo/昌汇688/skills/x/references/preflight-logs" "$T/tools"
  export REDLINE_ROOT="$T/repo" REDLINE_TOOLS_DIR="$T/tools"
  ROOT="$T/repo"; TOOLS_DIR="$T/tools"   # 顶层已求值，selftest 须显式改指向临时环境
  L="$T/repo/昌汇688/skills/x/references/preflight-logs/20261224-064058-本批.log"
  L_OTHER="$T/repo/昌汇688/skills/x/references/preflight-logs/20261224-075830-另一轮.log"
  : > "$L"; : > "$L_OTHER"
  NOW="$(date +%s)"
  touch -d '2 hours ago' "$L"; touch -d '10 min ago' "$L_OTHER"
  D="$T/repo/草稿.md"; echo "4. 未落地项及理由：无。" > "$D"; touch -d '90 min ago' "$D"
  # 三闸 stub：读 $T/tools/.rc_<脚本名> 决定返回码（默认全绿）
  for n in review_wrapup_gate.sh report_gate.sh panorama_gate.sh; do
    printf '#!/bin/bash\nrc=$(cat "%s/.rc_%s" 2>/dev/null || echo 0)\nexit "$rc"\n' "$T/tools" "$n" > "$T/tools/$n"
    chmod +x "$T/tools/$n"
  done
  rc=0
  # 红1：三闸之一红 → 禁报（真跑主流程，不是布尔式测标记）
  echo 1 > "$T/tools/.rc_report_gate.sh"
  if gate_main 230 "$D" >/dev/null 2>&1; then
    ng "selftest 失败：三闸有红却放行"; rc=1
  else
    ok "selftest 红1：三闸之一红 → 禁报（真跑主流程，正确）"
  fi
  rm -f "$T/tools/.rc_report_gate.sh"
  # 绿1：三闸全绿 → 发许可证串并写 .redline-ok；留痕锚到「本批」而非 mtime 更大的「另一轮」
  OUT="$(gate_main 230 "$D" 2>&1)"
  if echo "$OUT" | grep -q '\[红线许可 RL-' && [ -f "${L%.log}.redline-ok" ] && [ ! -f "${L_OTHER%.log}.redline-ok" ]; then
    ok "selftest 绿1：三闸全绿→发许可证，留痕按本批草稿时刻锚定（未锚到更晚的另一轮）"
  else
    ng "selftest 失败：全绿未发许可证或留痕锚错"; echo "$OUT" | tail -6; rc=1
  fi
  # 红2：报红线消息未原样贴许可证串 → verify 拦
  LIC="$(echo "$OUT" | grep -o '\[红线许可 RL-[^]]*\]' | head -1)"
  echo "230 已到待船长审批，请放行。" > "$T/msg_bad.txt"
  if verify_license "$LIC" "$T/msg_bad.txt" >/dev/null 2>&1; then
    ng "selftest 失败：未贴许可证串却放行"; rc=1
  else
    ok "selftest 红2：报红线消息未原样贴许可证串 → 拦（正确）"
  fi
  printf '已到红线，%s 请放行。\n' "$LIC" > "$T/msg_good.txt"
  if verify_license "$LIC" "$T/msg_good.txt" >/dev/null 2>&1; then
    ok "selftest 绿2：原样贴出许可证串 → 放行（正确）"
  else
    ng "selftest 失败：原样贴出却拦"; rc=1
  fi
  unset REDLINE_ROOT REDLINE_TOOLS_DIR
  [ "$rc" = 0 ] && green "🟢 redline_gate selftest 全过" || red "🔴 redline_gate selftest 未过"
  exit "$rc"
fi

# ---------------- 许可证串核验子命令 ----------------
if [ "${1:-}" = "verify" ]; then
  verify_license "${2:-}" "${3:-}"
  exit $?
fi

VOY="${1:-}"; DRAFT="${2:-}"
if [ -n "${3:-}" ]; then export REDLINE_LOG="$3"; fi
if [ -z "$VOY" ] || [ -z "$DRAFT" ]; then
  red "用法：bash redline_gate.sh <航次号> <复盘草稿路径> [REDLINE_LOG基名]"
  say "  自检：bash redline_gate.sh selftest ｜ 核串：bash redline_gate.sh verify '<许可证串>' <消息文件>"
  exit 1
fi
[ -f "$DRAFT" ] || DRAFT="$ROOT/$DRAFT"
gate_main "$VOY" "$DRAFT"; exit $?
