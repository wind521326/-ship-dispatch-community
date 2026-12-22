#!/usr/bin/env bash
# 共享仓历史去敏重写（公开仓历史含身份证号/同事实名时的唯一可执行手段）
#
# 用法：
#   bash scripts/history_rewrite.sh check        # 只体检：报当前历史硬伤，不改任何东西
#   bash scripts/history_rewrite.sh prepare      # 在副本上演练重写并复检（不动原仓）
#   bash scripts/history_rewrite.sh apply        # 对本仓真执行重写（改写本地历史，不推送）
#   bash scripts/history_rewrite.sh push         # 重写后推远端（需 --force，本脚本会先过全部闸门）
#
# ⚠️ 铁律：
#   1. push 步骤含 --force，只允许用于「删除已公开的敏感历史」这一次性场景；
#      日常「先拉后推」一律禁 --force（冲突取并集）。
#   2. apply/push 前必须先跑 prepare，确认重写后树完全一致、扫描全绿。
#   3. 任何一步扫描报红，立即停下，不得推送。
set -euo pipefail

SCRIPTS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SHARED="${SHARED_REPO:-/workspace/ship-dispatch-shared}"
REPLACES="$SCRIPTS/history_replaces.txt"
MODE="${1:-check}"

red() { echo -e "\033[31m$*\033[0m"; }
grn() { echo -e "\033[32m$*\033[0m"; }
ylw() { echo -e "\033[33m$*\033[0m"; }

scan() {  # $1=仓库路径
  python3 "$SCRIPTS/history_leak_scan.py" --repo "$1" 2>&1 | tail -6
}

case "$MODE" in
  check)
    echo "== [体检] $SHARED =="
    scan "$SHARED"
    ;;

  prepare)
    WORK="/tmp/_rw_$(date +%s)"
    echo "== [演练] 副本：$WORK =="
    rm -rf "$WORK"; cp -a "$SHARED" "$WORK"
    ( cd "$WORK" && git filter-repo --replace-text "$REPLACES" --force >/dev/null 2>&1 )
    echo "-- 重写后提交数 --"; git -C "$WORK" rev-list --count --all
    echo "-- 重写后扫描 --"; scan "$WORK"
    echo "-- 树是否一致（应为空）--"
    diff <(git -C "$SHARED" ls-tree -r master) <(git -C "$WORK" ls-tree -r HEAD) || true
    grn "演练副本在：$WORK（确认无误后可 apply）"
    ;;

  apply)
    echo "== [执行] 重写 $SHARED 本地历史 =="
    cd "$SHARED"
    git filter-repo --replace-text "$REPLACES" --force
    grn "本地历史已重写。下一步：核对 origin 地址 → 确认无误 → push"
    echo "  注意：filter-repo 会移除 origin，需要先 git remote add origin git@gitee.com:<账号>/<仓名>.git"
    ;;

  push)
    cd "$SHARED"
    if ! git remote get-url origin >/dev/null 2>&1; then
      red "❌ 没有 origin，先 git remote add origin git@gitee.com:<账号>/<仓名>.git"; exit 2
    fi
    echo "== [闸门] 推前全检 =="
    python3 "$SCRIPTS/history_leak_scan.py" --repo "$SHARED" || { red "❌ 扫描报红，禁止推送"; exit 1; }
    grn "扫描全绿，执行强推（仅用于清除已公开敏感历史）"
    git push --force origin master
    grn "已推送。公开态复核：curl -sI https://gitee.com/<账号>/<仓名> 应为 HTTP 200"
    ;;

  *)
    red "用法: $0 {check|prepare|apply|push}"; exit 2;;
esac
