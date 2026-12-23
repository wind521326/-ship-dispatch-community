#!/usr/bin/env bash
# 复盘必做闸门（wrapup_required_gate）—— 2026-12-23 229B 返程航次计划当轮「只报状态、根本没写复盘」被船长当场追出后新挂
# 规则依据：复盘行动规范 §一「复盘＝报办单结论的同条原子动作，禁只报状态就停手」；总纲 §7.5 第24条第③项
# 目的：现有 review_wrapup_gate.sh 只在「已经写了复盘」之后才生效，管不住「压根没写」——本闸补这一环。
# 判据：当日（或指定日期）台账里有记录 → 必须有同日期复盘草稿；两侧数量不一致即红灯。
# 用法：bash wrapup_required_gate.sh [--date YYYY-MM-DD] [--ledger <台账>] [--draft-dir <草稿目录>] [--selftest]
set -u
source "$(dirname "${BASH_SOURCE[0]}")/lib_path.sh"
PKG="$(resolve_pkg_root)"

DATE="$(date +%Y-%m-%d)"
LEDGER="$PKG/skills/ship-platform-guide/references/daily-time-ledger.md"
DRAFT_DIR=""
SELFTEST=0
while [ $# -gt 0 ]; do
  case "$1" in
    --date) DATE="$2"; shift 2 ;;
    --ledger) LEDGER="$2"; shift 2 ;;
    --draft-dir) DRAFT_DIR="$2"; shift 2 ;;
    --selftest) SELFTEST=1; shift ;;
    *) shift ;;
  esac
done

if [ -z "$DRAFT_DIR" ]; then
  for c in "$PKG/../docs/复盘" "$PKG/docs/复盘" "$PKG/../复盘"; do
    [ -d "$c" ] && { DRAFT_DIR="$c"; break; }
  done
fi

check() {  # $1=date $2=ledger $3=draftdir → 打印结论并返回 0 绿 / 1 红
  local d="$1" lg="$2" dd="$3"
  local ymd="${d//-/}"
  local n_led=0 n_draft=0
  [ -f "$lg" ] && n_led=$(grep -c "^| *$d *|" "$lg" 2>/dev/null || true)
  if [ -n "$dd" ] && [ -d "$dd" ]; then
    n_draft=$(ls "$dd" 2>/dev/null | grep -c "$ymd" || true)
  fi
  echo "  台账 $d 记录数：$n_led；复盘草稿（含 $ymd）：$n_draft"
  if [ "$n_led" -gt 0 ] && [ "$n_draft" -eq 0 ]; then
    echo "  ❌ 当日有台账记录却没有复盘草稿——复核规范§一：只报状态就停手＝漏复盘"
    return 1
  fi
  if [ "$n_draft" -gt 0 ] && [ "$n_led" -eq 0 ]; then
    echo "  ❌ 有复盘草稿却当日无台账记录——台账漏记"
    return 1
  fi
  echo "  ✅ 台账与复盘草稿成对（或当日无办单记录）"
  return 0
}

if [ "$SELFTEST" -eq 1 ]; then
  echo "== 复盘必做闸门 selftest =="
  T=$(mktemp -d)
  mkdir -p "$T/draft"
  printf '| 2026-12-23 | 测试单 | 10:00:00–10:05:00 | 00:05:00 | x |\n' > "$T/ledger.md"
  rc=0
  echo "情形1 有台账无草稿（应红）："; if check 2026-12-23 "$T/ledger.md" "$T/draft"; then rc=1; fi
  : > "$T/draft/复盘草稿-测试-20261223.md"
  echo "情形2 台账草稿成对（应绿）："; check 2026-12-23 "$T/ledger.md" "$T/draft" || rc=1
  : > "$T/draft/复盘草稿-测试B-20261222.md"
  echo "情形3 有草稿无台账（应红）："; if check 2026-12-22 "$T/ledger.md" "$T/draft"; then rc=1; fi
  echo "情形4 两侧都空（应绿）："; check 2026-12-21 "$T/ledger.md" "$T/draft" || rc=1
  rm -rf "$T"
  [ $rc -eq 0 ] && echo "🟢 selftest 通过" || echo "🔴 selftest 未通过"
  exit $rc
fi

echo "== 复盘必做闸门（$DATE）=="
echo "  台账：$LEDGER"
echo "  草稿目录：${DRAFT_DIR:-<未找到>}"
check "$DATE" "$LEDGER" "$DRAFT_DIR"
rc=$?
[ $rc -eq 0 ] && echo "🟢 复盘必做闸门通过" || echo "🔴 复盘必做闸门未过：先把当日复盘草稿落到草稿目录再过 review_wrapup_gate.sh"
exit $rc
