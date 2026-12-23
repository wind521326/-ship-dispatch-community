#!/usr/bin/env bash
# 安装 pre-push 闸到当前 git 仓（豆包出品·通用路线）
# 用法：bash scripts/git-hooks/install-hooks.sh [仓库路径]
#   不给路径＝当前仓。幂等：内容相同不覆盖；不同则备份为 pre-push.bak。<时间戳>
set -u
TARGET_ROOT="${1:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
SRC_DIR="$(cd "$(dirname "$0")" && pwd)"
SRC="$SRC_DIR/pre-push"
DST_DIR="$TARGET_ROOT/.git/hooks"
DST="$DST_DIR/pre-push"

[ -f "$SRC" ] || { echo "❌ 源钩子不存在：$SRC"; exit 1; }
[ -d "$DST_DIR" ] || { echo "❌ 不是 git 仓或 hooks 目录缺失：$DST_DIR"; exit 1; }

if [ -f "$DST" ]; then
  if cmp -s "$SRC" "$DST"; then
    chmod +x "$DST"
    echo "✅ 已是最新，无需重装：$DST"
    exit 0
  fi
  BAK="$DST.bak.$(date '+%Y%m%d-%H%M%S')"
  cp "$DST" "$BAK"
  echo "ℹ️  旧钩子已备份：$BAK"
fi

cp "$SRC" "$DST" && chmod +x "$DST" || { echo "❌ 安装失败"; exit 1; }
echo "✅ 已安装 pre-push 闸：$DST"
echo "   生效范围：本仓任何 git push（含脚本内 push）——先拉后推＋改规则需开工门留痕"
echo "   逃生开关：CH_GATE_SKIP=1（会在 preflight-logs 留 skipped-gate 记录）"
