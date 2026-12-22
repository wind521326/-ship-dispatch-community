#!/bin/bash
# qw_bootstrap.sh — QwenWork 沙箱冷启动/半路重置一键复原（2026-12-22 两轮重置实测沉淀，GP-20 落地件）
# 幂等：可反复跑；已有钥匙绝不覆盖（只补缺）。用法：bash qw_bootstrap.sh
set -u
V=/workspace/{{船名}}规则包
KEYSRC=""
for CAND in "$V/{{船名}}/handover_shell/ssh" /workspace/火种包/ssh "$HOME/.ssh"; do
  [ -f "$CAND/gitee_ed25519" ] && { KEYSRC="$CAND"; break; }
done
seed(){ # $1=目标HOME
  local H="$1" SUDO="$2"
  $SUDO mkdir -p "$H/.ssh"
  if [ ! -f "$H/.ssh/gitee_ed25519" ] && [ -n "$KEYSRC" ]; then
    $SUDO cp "$KEYSRC/gitee_ed25519" "$KEYSRC/config" "$KEYSRC/known_hosts" "$H/.ssh/" 2>/dev/null
    $SUDO chmod 700 "$H/.ssh" && $SUDO chmod 600 "$H/.ssh/gitee_ed25519" "$H/.ssh/config" "$H/.ssh/known_hosts"
    echo "  ✅ 钥匙已装入 $H/.ssh（原有未动）"
  else
    $SUDO chmod 700 "$H/.ssh" 2>/dev/null; $SUDO chmod 600 "$H/.ssh/gitee_ed25519" 2>/dev/null || true
    echo "  ℹ️ $H/.ssh 已有钥匙或无可用源，跳过不覆盖"
  fi
}
[ -d "$KEYSRC" ] || echo "  ❌ 未找到任何私钥源（火种包/仓内）——请先从私有云下载火种包解到 /workspace/火种包"
seed "$HOME" ""
seed "/root" "sudo"
sudo mkdir -p /root/.codebuddy/rules /root/.codebuddy/projects/workspace/memory
sudo test -f /root/.codebuddy/CODEBUDDY.md || sudo cp "$V/{{船名}}/启动记忆/CODEBUDDY.md" /root/.codebuddy/CODEBUDDY.md
sudo test -f /root/.codebuddy/rules/ship-dispatch-core.md || sudo cp "$V/{{船名}}/启动记忆/ship-dispatch-core.md" /root/.codebuddy/rules/ship-dispatch-core.md
sudo test -f /root/.codebuddy/projects/workspace/memory/MEMORY.md || sudo cp "$V/{{船名}}/handover_shell/MEMORY.md" /root/.codebuddy/projects/workspace/memory/MEMORY.md
cd "$V" && sudo env HOME=/root bash install.sh >/tmp/qwb_install.log 2>&1 && echo "  ✅ install.sh 完成（技能链9软链）" || { echo "  ❌ install.sh 失败:"; tail -3 /tmp/qwb_install.log; }
sudo env HOME=/root bash "$V/update.sh" pull 2>&1 | grep -E "pull OK|启动记忆|SYNCED" | head -4
echo "  ---- 五层保险复核 ----"
sudo env HOME=/root bash "$V/skills/ship-platform-guide/scripts/handoff_check.sh" 2>&1 | tail -1
