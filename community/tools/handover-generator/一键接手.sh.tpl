#!/bin/bash
# 一键接手.sh —— 换沙箱一条命令：办单本领 + 造飞轮本领 + 真凭证 + 推送钥匙，全部就位
#
# 【本文件是脱敏模板，由 gen_handover.py 渲染】
# 占位符 @@SHIP@@ / @@TRUTH_PKG@@ / @@SKILL_PREFIX@@ / @@SSH_KEY_NAME@@ /
#          @@COMMUNITY_DIR@@ / @@COMMUNITY_REMOTE@@ / @@TOKEN_REL@@ / @@ACC_REL@@
# 会在打包时替换成该伙伴/该船的真实值。模板本身不含任何实名。
#
# 场景：本人（非外人）换新沙箱，把本包装进去，跑本脚本即可同时恢复
#       「能办单」与「会造飞轮」两套本领。钥匙/凭证/规则均在包内，
#       不需要重新注册 Gitee、不需要单独贴 token。
#
# 用法：
#   bash 一键接手.sh                          # 标准安装到 /root 与 /workspace
#   bash 一键接手.sh --root /tmp/isolated     # 【隔离实测】安装目标重定向到临时根目录
#
# 幂等：可反复跑，只更新软链/联动/文件，不重复写规则、不覆盖凭证。

set -u
ROOT="/"
ARGS=("$@")
i=0
while [ "$i" -lt "${#ARGS[@]}" ]; do
  a="${ARGS[$i]}"
  case "$a" in
    --root) i=$((i+1)); ROOT="${ARGS[$i]:-}" ;;
    *) echo "未知参数: $a"; echo "用法: bash 一键接手.sh [--root /path]"; exit 2 ;;
  esac
  i=$((i+1))
done
# 把绝对路径拼上 ROOT 前缀（实测重定向用）
P(){ echo "${ROOT%/}$1"; }
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OK=0; NG=0
ok(){ echo "  [OK] $1"; OK=$((OK+1)); }
ng(){ echo "  [NG] $1"; NG=$((NG+1)); }

SHIP="@@SHIP@@"
TRUTH_PKG="@@TRUTH_PKG@@"
SKILL_PREFIX="@@SKILL_PREFIX@@"
SSH_KEY_NAME="@@SSH_KEY_NAME@@"
COMMUNITY_DIR="@@COMMUNITY_DIR@@"
COMMUNITY_REMOTE="@@COMMUNITY_REMOTE@@"
TOKEN_REL="@@TOKEN_REL@@"
ACC_REL="@@ACC_REL@@"

echo "=========================================="
echo " $SHIP 一键接手（办单 + 造飞轮 + 真凭证）"
echo " 包位置: $HERE"
echo " 安装根: $ROOT"
echo "=========================================="

# ---------- 1. 真相源 → 工作区（船名子目录 + 软链兼容层原样保留） ----------
echo "[1/7] 装真相源（含船名子目录 + 软链兼容层）..."
WS="$(P /workspace)"
mkdir -p "$WS"
if [ -d "$HERE/$TRUTH_PKG" ]; then
  rm -rf "$WS/$TRUTH_PKG"
  cp -a "$HERE/$TRUTH_PKG" "$WS/$TRUTH_PKG" && ok "真相源 → $WS/$TRUTH_PKG" || ng "真相源复制失败"
else
  ng "包内缺 $TRUTH_PKG/"
fi
[ -d "$WS/$TRUTH_PKG/$SHIP" ] && ok "船名子目录 $SHIP/ 在" || ng "船名子目录 $SHIP/ 缺失"

# ---------- 2. 启动记忆 4 处（造飞轮闭环随文件装入，一开局自动加载） ----------
echo "[2/7] 装启动记忆（含造飞轮闭环）..."
CB="$(P /root/.codebuddy)"
mkdir -p "$CB/rules" "$CB/projects/workspace/memory"
put(){ mkdir -p "$(dirname "$2")"; cp -a "$1" "$2" 2>/dev/null && ok "$(basename "$2") 就位" || ng "$(basename "$2") 安装失败"; }
put "$HERE/CODEBUDDY.md"          "$CB/CODEBUDDY.md"
put "$HERE/ship-dispatch-core.md" "$CB/rules/ship-dispatch-core.md"
put "$HERE/CODEBUDDY.md"          "$WS/CODEBUDDY.md"
put "$HERE/ship-dispatch-core.md" "$WS/.codebuddy/rules/ship-dispatch-core.md"
[ -f "$HERE/MEMORY.md" ] && put "$HERE/MEMORY.md" "$CB/projects/workspace/memory/MEMORY.md"
# 校验造飞轮闭环确实装进去了
grep -q '造飞轮闭环' "$CB/CODEBUDDY.md" && ok "用户级启动记忆含造飞轮闭环" || ng "启动记忆缺造飞轮闭环"
grep -q '造飞轮闭环' "$CB/rules/ship-dispatch-core.md" && ok "核心规则含造飞轮闭环" || ng "核心规则缺造飞轮闭环"
# 办完即备份：每个伙伴办完任务自动备份到自己私有资料库，零操作（2026-12-21）
grep -q '办完即备份' "$CB/CODEBUDDY.md" && ok "用户级启动记忆含办完即备份" || ng "启动记忆缺办完即备份"
grep -q '办完即备份' "$CB/rules/ship-dispatch-core.md" && ok "核心规则含办完即备份" || ng "核心规则缺办完即备份"

# ---------- 3. 技能软链 9 个 ----------
# 兼容两种真相源布局：船名子目录（物理技能在 $TRUTH_PKG/$SHIP/skills）与仓根（$TRUTH_PKG/skills）。
# 新版真相源物理移入船名子目录、仓根只留软链；zip 不保留软链，故必须优先取船名子目录。
echo "[3/7] 注册技能软链..."
mkdir -p "$CB/skills"
SKILLS_DIR="$WS/$TRUTH_PKG/skills"
if [ -z "$(ls -A "$SKILLS_DIR"/"$SKILL_PREFIX"-* 2>/dev/null)" ]; then
  [ -d "$WS/$TRUTH_PKG/$SHIP/skills" ] && SKILLS_DIR="$WS/$TRUTH_PKG/$SHIP/skills"
fi
n=0
for d in "$SKILLS_DIR"/"$SKILL_PREFIX"-*; do
  [ -d "$d" ] || continue
  ln -sfn "$d" "$CB/skills/$(basename "$d")" && n=$((n+1))
done
[ "$n" -ge 9 ] && ok "技能软链 $n 个（来源 $SKILLS_DIR）" || ng "技能软链仅 $n 个"

# ---------- 4. SSH 钥匙（用自己 WorkBuddy 现成的那把，绝不覆盖；包内仅兜底） ----------
echo "[4/7] 配 SSH 推送钥匙（用自己现成的，不覆盖）..."
SSH="$(P /root/.ssh)"
mkdir -p "$SSH"
# 探测目标环境现成的钥匙：① config 里的 IdentityFile ② 候选名存在性
LIVE_KEY=""
if [ -f "$SSH/config" ]; then
  LIVE_KEY=$(grep -iE '^\s*IdentityFile\s+' "$SSH/config" | head -1 | awk '{print $2}' | sed "s|~|$HOME|g")
  # relative path (no leading /) → prefix with $SSH
  case "$LIVE_KEY" in
    /*) ;;
    *)  [ -n "$LIVE_KEY" ] && LIVE_KEY="$SSH/$LIVE_KEY" ;;
  esac
fi
if [ -z "$LIVE_KEY" ] || [ ! -f "$LIVE_KEY" ]; then
  for k in "$SSH_KEY_NAME" id_ed25519 id_rsa; do
    [ -f "$SSH/$k" ] && { LIVE_KEY="$SSH/$k"; break; }
  done
fi
if [ -n "$LIVE_KEY" ] && [ -f "$LIVE_KEY" ]; then
  ok "用你自己现成的钥匙：$(basename "$LIVE_KEY")（未覆盖、未改动）"
else
  # 目标环境确实一把钥匙都没有 → 才从包内兜底恢复（本人换全新沙箱场景）
  if [ -f "$HERE/ssh/$SSH_KEY_NAME" ]; then
    cp -a "$HERE/ssh/$SSH_KEY_NAME" "$SSH/$SSH_KEY_NAME"
    cp -a "$HERE/ssh/config" "$SSH/config"
    [ -f "$HERE/ssh/known_hosts" ] && cp -a "$HERE/ssh/known_hosts" "$SSH/known_hosts"
    chmod 600 "$SSH/$SSH_KEY_NAME" "$SSH/config" 2>/dev/null
    ok "目标环境无钥匙→从包内兜底恢复 $SSH_KEY_NAME（权限600）"
  else
    ng "目标环境无钥匙且包内无兜底 → 飞轮最后一环推不动；请先在 WorkBuddy 配好能推共有仓的 SSH 钥匙"
  fi
fi

# ---------- 5. 共有仓本地副本（能直接 pull/push） ----------
echo "[5/7] 装共有仓本地副本..."
if [ -d "$HERE/$COMMUNITY_DIR" ]; then
  rm -rf "$WS/$COMMUNITY_DIR"
  cp -a "$HERE/$COMMUNITY_DIR" "$WS/$COMMUNITY_DIR" && ok "共有仓 → $WS/$COMMUNITY_DIR" || ng "共有仓复制失败"
  [ "$(cd "$WS/$COMMUNITY_DIR" 2>/dev/null && git remote get-url origin 2>/dev/null)" = "$COMMUNITY_REMOTE" ] \
    && ok "共有仓 remote 指向正确" || ng "共有仓 remote 异常（期望 $COMMUNITY_REMOTE）"
else
  ng "包内缺共有仓副本 $COMMUNITY_DIR/"
fi

# ---------- 6. 真凭证就位（只看存在与大小，不显示内容） ----------
echo "[6/7] 验真凭证..."
# 凭证可能在船名子目录或仓根，取实际存在的那处
TOK="$WS/$TRUTH_PKG/$TOKEN_REL"
[ -s "$TOK" ] || TOK="$WS/$TRUTH_PKG/$SHIP/$TOKEN_REL"
ACC="$WS/$TRUTH_PKG/$ACC_REL"
[ -s "$ACC" ] || ACC="$WS/$TRUTH_PKG/$SHIP/$ACC_REL"
[ -s "$TOK" ] && ok "token 台账在包内（$(wc -c < "$TOK")字节）" || ng "token 台账缺失: $TOKEN_REL"
[ -s "$ACC" ] && ok "账号口令在包内（$(wc -c < "$ACC")字节）" || ng "账号口令缺失: $ACC_REL"

# ---------- 7. 五层自检 ----------
echo "[7/7] 五层自检..."
CHECK=""
for c in "$WS/$TRUTH_PKG/skills/$SKILL_PREFIX-platform-guide/scripts/handoff_check.sh" \
         "$WS/$TRUTH_PKG/$SHIP/skills/$SKILL_PREFIX-platform-guide/scripts/handoff_check.sh"; do
  [ -f "$c" ] && { CHECK="$c"; break; }
done
if [ -n "$CHECK" ]; then
  bash "$CHECK" 2>&1 | tail -4
  ok "handoff_check 已执行"
else
  ng "自检脚本缺失"
fi

echo "=========================================="
echo " 安装完成：$OK 项成功，$NG 项失败"
if [ "$NG" -eq 0 ]; then
  echo " ✅ 办单本领 + 造飞轮本领 + 真凭证 + 推送钥匙，全部就位。"
else
  echo " ⚠️ 有 $NG 项失败，请按上面 [NG] 逐项核对。"
fi
echo " 提醒：① 登录后新开会话让记忆生效；② token 过期按唤醒卡重登一次。"
echo "=========================================="
[ "$NG" -eq 0 ]
