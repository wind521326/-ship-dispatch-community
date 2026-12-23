#!/usr/bin/env bash
# 统一路径解析库（lib_path）—— 2026-12-22 豆包问题A「闸门路径硬编码」整改
# 目标：闸门脚本换任何克隆路径运行都不假红灯（服务飞轮跨沙箱接手，不再把船名绝对路径写死）。
# 解析优先级（resolve_pkg_root）：
#   ① 显式参数（$1，须是含 <船名>/00-规则总纲.md 或 00-规则总纲.md 的仓根）
#   ② 环境变量 SHIP_RULES_ROOT
#   ③ 本库自身相对路径上溯（本库位于 <仓根>/<船名>/skills/.../scripts/，最可靠、零环境依赖）
#   ④ /workspace/* 多候选探测（按 remote 指向 *vault* 优先）
# 用法：source "$(dirname "${BASH_SOURCE[0]}")/lib_path.sh"; ROOT="$(resolve_pkg_root "$@")"
# 自测：bash lib_path.sh selftest

resolve_pkg_root() {
  local explicit="${1:-}"
  _is_root() {
    [ -n "${1:-}" ] || return 1
    ls "$1"/*/00-规则总纲.md >/dev/null 2>&1 || [ -f "$1/00-规则总纲.md" ]
  }
  # ① 显式参数
  if _is_root "$explicit"; then echo "$explicit"; return 0; fi
  # ② 环境变量
  if _is_root "${SHIP_RULES_ROOT:-}"; then echo "$SHIP_RULES_ROOT"; return 0; fi
  # ③ 相对路径上溯：先锁定最近的 git 仓根，避免越过仓根被外层交付包/旧副本里的总纲副本带偏
  local d up gitroot sub
  d=$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd) || d=""
  if [ -n "$d" ]; then
    up="$d"
    while [ -n "$up" ] && [ "$up" != "/" ]; do
      if [ -d "$up/.git" ]; then gitroot="$up"; break; fi
      up=$(dirname "$up")
    done
  fi
  if [ -n "$gitroot" ]; then
    # 仓根内先找船名子目录形式（私有仓），再找仓根直放形式（公开仓）
    for sub in "$gitroot"/*/; do
      [ -d "$sub" ] || continue
      if _is_root "$sub"; then echo "${sub%/}"; return 0; fi
    done
    if _is_root "$gitroot"; then echo "$gitroot"; return 0; fi
    return 1
  fi
  # 无 .git（打包规则包/沙箱）：先上溯找船名子目录仓根，再找仓根直放总纲
  if [ -n "$d" ]; then
    up="$d"
    while [ -n "$up" ] && [ "$up" != "/" ]; do
      if ls "$up"/*/00-规则总纲.md >/dev/null 2>&1; then echo "$up"; return 0; fi
      up=$(dirname "$up")
    done
    up="$d"
    while [ -n "$up" ] && [ "$up" != "/" ]; do
      if [ -f "$up/00-规则总纲.md" ]; then echo "$up"; return 0; fi
      up=$(dirname "$up")
    done
  fi
  # ④ 多候选探测（remote 指向 vault 优先，防旧副本/干净仓抢占）
  local c url
  for c in /workspace/*/; do
    [ -d "$c/.git" ] || continue
    ls "$c"*/00-规则总纲.md >/dev/null 2>&1 || continue
    url=$(git -C "$c" config --get remote.origin.url 2>/dev/null || echo "")
    case "$url" in *vault*) echo "${c%/}"; return 0 ;; esac
  done
  for c in /workspace/*/; do
    [ -d "$c/.git" ] || continue
    ls "$c"*/00-规则总纲.md >/dev/null 2>&1 && { echo "${c%/}"; return 0; }
  done
  return 1
}

# 仅当直接执行（非 source）且带 selftest 参数时自检，避免被闸门 source 时误触发并 exit 0
if [ "${BASH_SOURCE[0]}" = "$0" ] && [ "${1:-}" = "selftest" ]; then
  echo "=== lib_path selftest（非标准克隆路径不假红灯）==="
  T=/tmp/_libpath_selftest && rm -rf "$T" && mkdir -p "$T/非标准路径-带空格/测试船/skills/ship-platform-guide/scripts"
  SH="$T/非标准路径-带空格/测试船"
  printf '# 测试总纲\n' > "$SH/00-规则总纲.md"
  cp "${BASH_SOURCE[0]}" "$SH/skills/ship-platform-guide/scripts/lib_path.sh"
  # 场景1：非标准路径 + 显式参数
  got=$(SHIP_RULES_ROOT="" bash -c 'source "$1"; resolve_pkg_root "$2"' _ "$SH/skills/ship-platform-guide/scripts/lib_path.sh" "$T/非标准路径-带空格")
  [ "$got" = "$T/非标准路径-带空格" ] && echo "  ✅ 场景1 显式参数命中非标准路径" || { echo "  ❌ 场景1 显式参数失败：$got"; exit 1; }
  # 场景2：环境变量（清空相对上溯，模拟从别处调用）
  got=$(SHIP_RULES_ROOT="$T/非标准路径-带空格" bash -c 'source "$1"; SHIP_RULES_ROOT="$2"; resolve_pkg_root ""' _ "$SH/skills/ship-platform-guide/scripts/lib_path.sh" "$T/非标准路径-带空格")
  [ "$got" = "$T/非标准路径-带空格" ] && echo "  ✅ 场景2 环境变量命中" || { echo "  ❌ 场景2 失败：$got"; exit 1; }
  # 场景3：仅靠脚本自身相对路径上溯（无任何参数/环境变量）
  got=$(cd /tmp && env -u SHIP_RULES_ROOT bash -c 'source "$1"; resolve_pkg_root ""' _ "$SH/skills/ship-platform-guide/scripts/lib_path.sh")
  [ "$got" = "$T/非标准路径-带空格" ] && echo "  ✅ 场景3 相对路径上溯命中（零环境依赖）" || { echo "  ❌ 场景3 失败：$got"; exit 1; }
  # 场景4：标准路径真实仓
  got=$(env -u SHIP_RULES_ROOT bash -c 'source "$1"; resolve_pkg_root ""' _ "$(dirname "$0")/lib_path.sh")
  [ -f "$got/00-规则总纲.md" ] && echo "  ✅ 场景4 真实仓解析命中（$got）" || { echo "  ❌ 场景4 失败：$got"; exit 1; }
  rm -rf "$T"
  echo "SELFTEST PASS"
  exit 0
fi
