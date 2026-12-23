#!/bin/bash
# 第二账号（从端）接入核验：拉完远端后跑这个，确认新规矩已到位、仓库状态干净。
# 用法：bash scripts/collab_check.sh
# 退出码 0 = 全绿可正常办单；1 = 有异常，先修再办。
#
# 背景（2026-12-17 用户"2个账号不应该都是先拉后推吗"定，硬规矩）：
#   两个账号都是同一个人、同一 Gitee 账号、同一个私有仓库，权限完全一样，
#   两边都有权改任意文件并 push；唯一要防的是并发覆盖 —— 纪律是「先拉 → 再改 → 再推」。
#   本脚本把这条纪律变成机器检查，不靠记性。

set -u
source "$(dirname "${BASH_SOURCE[0]}")/lib_path.sh"
PKG="${1:-$(resolve_pkg_root)}"
REMOTE="git@gitee.com:{{Gitee用户名}}/ship-vault.git"
pass=0; fail=0
ok(){ echo "  ✅ $1"; pass=$((pass+1)); }
ng(){ echo "  ❌ $1"; fail=1; }
warn(){ echo "  ⚠️  $1"; }

echo "=== 第二账号接入核验（拉完远端后跑）==="
echo "  仓库路径：$PKG"
echo

# 一、仓库与远程
echo "[1] 仓库与远程"
if [ -d "$PKG/.git" ]; then
  ok "是 git 仓库"
  cur=$(git -C "$PKG" remote get-url origin 2>/dev/null)
  if [ "$cur" = "$REMOTE" ]; then
    ok "origin 指向统一仓库（$REMOTE）"
  else
    ng "origin 指向不对：$cur（应为 $REMOTE）"
  fi
  if git -C "$PKG" ls-remote origin master >/dev/null 2>&1; then
    ok "能连上远端（SSH 公钥已配）"
  else
    ng "连不上远端：检查 ~/.ssh/config 与公钥是否已加到 Gitee"
  fi
else
  ng "不是 git 仓库：先 cd 到规则包目录，或 git clone $REMOTE"
fi
echo

# 二、是否已拉到最新（本地与远端一致）
echo "[2] 是否已拉取远端最新"
if [ -d "$PKG/.git" ]; then
  git -C "$PKG" fetch origin master >/dev/null 2>&1
  ahead=$(git -C "$PKG" rev-list --count origin/master..HEAD 2>/dev/null)
  behind=$(git -C "$PKG" rev-list --count HEAD..origin/master 2>/dev/null)
  dirty=$(git -C "$PKG" status --porcelain 2>/dev/null | wc -l)
  if [ "${behind:-0}" -gt 0 ]; then
    ng "本地落后远端 $behind 个提交 —— 先 git pull --ff-only origin master"
  else
    ok "已含远端全部提交（不落后）"
  fi
  if [ "${ahead:-0}" -gt 0 ]; then
    warn "本地领先远端 $ahead 个提交（还没 push）；若已改规则，按规矩跑完自检立刻 push"
  else
    ok "无未推送提交"
  fi
  if [ "${dirty:-0}" -gt 0 ]; then
    warn "工作区有 $dirty 项未提交改动（改完记得跑 sync_rules.sh 再提交推送）"
  else
    ok "工作区干净"
  fi
fi
echo

# 三、新规矩是否已到位（核心：先拉后推纪律）
echo "[3] 「两端一律先拉后推」新规矩是否到位"
T="$PKG/00-规则总纲.md"
M="$PKG/手册柜总索引.md"
S="$PKG/skills/ship-platform-guide/scripts/sync_rules.sh"
R="$PKG/skills/ship-platform-guide/scripts/rule_guard.sh"
if [ -f "$T" ]; then
  grep -qF "两个账号同等适用" "$T" && ok "总纲含「两账号同等适用、无一例外」" || ng "总纲缺「两账号同等适用」条款"
  grep -qF "主端改规则前也要先 pull" "$T" && ok "总纲明确「主端改规则前也要先 pull」" || ng "总纲未明确「主端改规则前也要先 pull」"
  grep -qF "严禁 \`--force\` 强推" "$T" || grep -qF "严禁 \`git push --force\`" "$T" && ok "总纲含禁止强推覆盖条款" || ng "总纲缺禁止强推覆盖条款"
else
  ng "总纲不在 $T"
fi
if [ -f "$M" ]; then
  grep -qF "两个账号都是" "$M" && ok "手册柜含「两个账号都是先拉→再改→再推」" || warn "手册柜未含该纠正段"
else
  warn "手册柜总索引.md 不在 $M"
fi
if [ -f "$S" ]; then
  grep -qF "[A0] 先拉远端" "$S" && ok "sync_rules.sh 含 [A0] 先拉远端" || ng "sync_rules.sh 缺 [A0] 先拉远端"
  grep -qF "脱敏包先拉远端" "$S" && ok "sync_rules.sh 含脱敏包先拉远端段" || warn "sync_rules.sh 缺脱敏包先拉远端段"
  grep -qF "pull --ff-only" "$S" && ok "sync_rules.sh 用 ff-only 拉取（不会硬覆盖）" || ng "sync_rules.sh 未用 ff-only 拉取"
else
  ng "sync_rules.sh 不在 $S"
fi
if [ -f "$R" ]; then
  grep -qF "两端一律先拉后推" "$R" && ok "rule_guard.sh 含第[9]项先拉后推闸门" || warn "rule_guard.sh 缺第[9]项（版本偏旧，拉取后应自动到位）"
else
  ng "rule_guard.sh 不在 $R"
fi
echo

# 四、反向检测：不得把先拉后推只限一端
echo "[4] 错误口径反向检测"
if [ -f "$T" ] && grep -nE '主端不用拉|主端不必拉|主端只管推|从端才要拉|只有从端.*拉' "$T" 2>/dev/null \
   | grep -v '不是' | grep -v '误' | grep -v '纠正' | head -1 | grep -q .; then
  ng "出现把「先拉后推」只限一端的错误口径，须删除"
else
  ok "无把「先拉后推」只限一端的错误口径"
fi
echo

# 五、自身规则自检
echo "[5] 自身规则自检"
if [ -f "$R" ]; then
  if bash "$R" >/tmp/collab_rg.out 2>&1; then
    ok "rule_guard.sh 全绿"
  else
    ng "rule_guard.sh 有失败项，详见 /tmp/collab_rg.out"
    grep -E "MISS|ERR" /tmp/collab_rg.out | sed 's/^/    /' | head -10
  fi
fi
if [ -f "$PKG/skills/ship-platform-guide/scripts/handoff_check.sh" ]; then
  if bash "$PKG/skills/ship-platform-guide/scripts/handoff_check.sh" >/tmp/collab_hc.out 2>&1; then
    ok "handoff_check.sh 全绿（五层保险齐全）"
  else
    warn "handoff_check.sh 有失败项，详见 /tmp/collab_hc.out"
    grep -E "❌" /tmp/collab_hc.out | sed 's/^/    /' | head -10
  fi
fi
echo

echo "========================================"
if [ "$fail" -eq 0 ]; then
  echo "✅ 全绿：本端已接入统一仓库，新规矩到位，可正常办单。"
  echo "   记住：改规则 = 先 pull → 再改 → 跑 sync_rules.sh → 立刻 push。冲突取并集，严禁 --force。"
  exit 0
else
  echo "❌ 有 $fail 项异常，按上面提示修好再办单。"
  exit 1
fi
