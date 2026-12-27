#!/bin/bash
# install.sh —— 新沙箱/新电脑「一条命令装好全部本领」（L1 分发的落地脚本）
#
# 用法：
#   bash install.sh                  # 本机装实名版（9 技能软链 + 启动记忆联动 + 自检全绿）
#   bash install.sh --desens         # 给别人装脱敏版（把脱敏包技能软链过来，无实名凭证）
#   bash install.sh --src /path/规则包   # 真相源不在默认位置时指定
#
# 设计：照文章 L1 —— git 真相源 + 标准 SKILL.md + 软链分发，不开发任何 UI。
# 幂等：可反复跑，只更新软链与联动，不重复写规则。

set -u
MODE="real"
SRC=""
for a in "$@"; do
  case "$a" in
    --desens) MODE="desens" ;;
    --src) shift; SRC="${1:-}" ;;
    *) echo "未知参数: $a"; echo "用法: bash install.sh [--desens] [--src /path/规则包]"; exit 2 ;;
  esac
done

# 真相源定位：显式 --src > 脚本所在目录
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUTH="${SRC:-$HERE}"
if [ ! -f "$TRUTH/00-规则总纲.md" ]; then
  echo "❌ 找不到真相源（缺 00-规则总纲.md）：$TRUTH"; echo "用 --src 指定规则包路径"; exit 1
fi
echo "真相源：$TRUTH"
echo "模式：$([ "$MODE" = desens ] && echo '脱敏版（给别人）' || echo '实名版（本人）')"

SKILLS_TARGET="$HOME/.codebuddy/skills"
mkdir -p "$SKILLS_TARGET"

if [ "$MODE" = "real" ]; then
  # A. 10 个技能软链到 ~/.codebuddy/skills（ship-* 实名技能，含 ship-login）
  n=0
  for d in "$TRUTH"/skills/ship-*; do
    [ -d "$d" ] || continue
    name="$(basename "$d")"
    ln -sfn "$d" "$SKILLS_TARGET/$name"
    n=$((n+1))
  done
  echo "✅ 已软链 $n 个实名技能到 $SKILLS_TARGET"

  # B. 启动记忆联动：把用户级写进项目级（与 sync_rules.sh 同口径）
  U="$HOME/.codebuddy"
  if [ -f "$U/CODEBUDDY.md" ]; then
    cp -f "$U/CODEBUDDY.md" /workspace/CODEBUDDY.md 2>/dev/null && echo "✅ 项目级 CODEBUDDY.md 已联动" || echo "（无 /workspace 项目目录，跳过项目级联动）"
  fi
  if [ -f "$U/rules/ship-dispatch-core.md" ]; then
    mkdir -p /workspace/.codebuddy/rules
    cp -f "$U/rules/ship-dispatch-core.md" /workspace/.codebuddy/rules/ship-dispatch-core.md 2>/dev/null && echo "✅ 项目级核心规则已联动" || true
  fi

  # C. 校验 + 生成脱敏包 + 全套自检（复用 sync_rules.sh，但路径需匹配默认位置）
  SYNC="$TRUTH/skills/ship-platform-guide/scripts/sync_rules.sh"
  if [ -f "$SYNC" ]; then
    if bash "$SYNC" 2>&1 | tail -4; then echo "✅ 联动与自检已执行（上方看 8过0败）"; fi
  else
    echo "⚠️ 未找到 sync_rules.sh，跳过联动自检"
  fi
else
  # 脱敏版：软链脱敏包技能（ship-*），供别人在自己的沙箱用
  DESENS="$(dirname "$TRUTH")/船舶办单技能通用包"
  [ -d "$DESENS" ] || DESENS="$TRUTH/../船舶办单技能通用包"
  if [ ! -d "$DESENS/skills" ]; then
    echo "❌ 找不到脱敏包：$DESENS"; echo "先跑 gen_desens.py 或 sync_rules.sh 生成"; exit 1
  fi
  n=0
  for d in "$DESENS"/skills/ship-*; do
    [ -d "$d" ] || continue
    ln -sfn "$d" "$SKILLS_TARGET/$(basename "$d")"
    n=$((n+1))
  done
  echo "✅ 已软链 $n 个脱敏技能到 $SKILLS_TARGET"
  echo "ℹ️ 给别人用时提醒：填 assets/desens/船况配置表.json 还原船况"
fi

echo "=============================="
# 装 git pre-push 钩子（2026-12-23 定：先拉后推＋改规则先过开工门，焊在 git 必经路径；见坑 GF-31）
_HOOK_SH="$TRUTH/skills/ship-platform-guide/scripts/git-hooks/install-hooks.sh"
[ -f "$_HOOK_SH" ] && bash "$_HOOK_SH" "$TRUTH" 2>/dev/null | tail -1
echo "装好了。新开一个会话说「办单」即自动加载技能；开工先读 手册柜总索引.md。"
