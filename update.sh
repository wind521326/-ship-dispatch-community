#!/bin/bash
# {{船名}} 规则同步器（活指针）—— 纯双仓版（2026-12-17 用户"停资料库 zip、改纯双仓"定）
# 与旧版区别：不再从资料库接手包短链下载覆盖，改为 git pull 两个仓：
#   vault（私有实名真相源 /workspace/{{船名}}规则包）+ shared（脱敏/跨平台 /workspace/ship-dispatch-shared）
# 触发时机：新会话第一次办单前 / 同一会话当天第一次执行任务前（见启动记忆）。
# 用法：
#   bash update.sh pull              # 双仓 pull + 联动自检（推荐，标准开工同步）
#   bash update.sh sync              # 兼容旧调用名，等价于 pull
#   bash update.sh check <任意>      # 兼容旧调用：检查两仓是否 git 仓
set -u
ROOT="/workspace/{{船名}}规则包"
# 共有仓：多候选名按存在性动态探测（禁只写死一个名——仓改名/换端就断链）。
# ★2026-12-21 实测取证：远端只有 ship-dispatch-community 存在，
#   ship-dispatch-public 与 ship-dispatch-shared 实测 ls-remote 均 404。
#   原名单只含 public/shared 两名 → 新沙箱 update.sh check 报 "shared MISSING"、
#   pull 拉不到共有仓最新规矩、CheckBackupReadiness 因找不到 handover-generator
#   把"出包工具 auto_config.py"误报为缺（造飞轮自检假阴性）。
#   修法：候选名单含现行权威名 community 且优先，旧名保留作他端兼容。
SHARED=""
# 按 remote 指向真正的共享仓优先（防生成的干净仓抢占候选名）
for CAND in /workspace/ship-dispatch-community /workspace/ship-dispatch-public /workspace/ship-dispatch-shared; do
  [ -d "$CAND/.git" ] || continue
  R=$(git -C "$CAND" remote get-url origin 2>/dev/null || true)
  case "$R" in *ship-dispatch-community*) SHARED="$CAND"; break;; esac
done
if [ -z "$SHARED" ]; then
  for CAND in /workspace/ship-dispatch-community /workspace/ship-dispatch-public /workspace/ship-dispatch-shared; do
    [ -d "$CAND/.git" ] && git -C "$CAND" remote get-url origin >/dev/null 2>&1 && { SHARED="$CAND"; break; }
  done
fi
[ -n "$SHARED" ] || SHARED="/workspace/ship-dispatch-community"   # 兜底名（报错提示用）
MODE="${1:-pull}"

# ---------- 启动记忆随仓自愈（2026-12-21 用户"每个伙伴自动实现备份"定，硬规矩）----------
# 背景：启动记忆不在任何 git 仓里，改了推仓也到不了伙伴大脑。机制：真相源在改规则时由
# sync_rules.sh 拷进 vault 仓内「{{船名}}/启动记忆/」模板；伙伴开工跑本脚本 pull 后，
# 用模板覆盖本地四处启动记忆——规矩（含办完即备份）自动进大脑，不靠人主动复制口令。
SyncMemoryFromVault(){
  local TPL="$ROOT/{{船名}}/启动记忆"
  if [ ! -f "$TPL/CODEBUDDY.md" ] || [ ! -f "$TPL/ship-dispatch-core.md" ]; then
    echo "  [启动记忆] ⚠️ 仓内模板缺失，跳过自愈（旧版仓或首次接手请先跑一键接手.sh）"
    return 1
  fi
  # 2026-12-23 用户「先拉后推取并集」老规矩落到启动记忆同步链：
  #   原 cp -f 整份覆盖，多账号共写时旧版反向抹掉新条款（一.68 被抹实例）。
  #   改为按 ## 条款取并集：仓内模板 ∪ 本地四处，谁的新条款都不丢。
  local UNION="$ROOT/skills/ship-platform-guide/scripts/memory_union.py"
  # ★豆包专线（2026-12-23 {{船长}}船长定）：「豆包的」专用路线，与其它 AI 助手并行、互不覆盖。
  #   仅当本机是豆包沙箱（$HOME≠/root 且存在 ~/.doubao）时改用 $HOME/.codebuddy；
  #   CodeBuddy/Cursor/Codex 等（$HOME=/root）仍走 /root 原口径，行为完全不变。
  local U=/root/.codebuddy/CODEBUDDY.md
  local UR=/root/.codebuddy/rules/ship-dispatch-core.md
  local P=/workspace/CODEBUDDY.md PR=/workspace/.codebuddy/rules/ship-dispatch-core.md
  local DBROUTE="$ROOT/skills/ship-platform-guide/scripts/doubao_route.sh"
  local IS_DOUBAO=0
  if [ -f "$DBROUTE" ] && bash "$DBROUTE" detect >/dev/null 2>&1; then
    IS_DOUBAO=1
    U="$HOME/.codebuddy/CODEBUDDY.md"; UR="$HOME/.codebuddy/rules/ship-dispatch-core.md"
  fi
  # 先建四处父目录（新沙箱 ~/.codebuddy/rules 与 .codebuddy/rules 往往不存在，
  # 原 cp -f 静默失败导致启动记忆仅 2/4、handoff_check 报"用户级/项目级规则缺失"）
  mkdir -p "$(dirname "$U")" "$(dirname "$P")" "$(dirname "$UR")" "$(dirname "$PR")" 2>/dev/null
  # 自动记忆索引兜底（前200行自动加载，五层保险第4层）：新沙箱缺 MEMORY.md 时由仓内模板落位
  local MEM_TPL="$ROOT/{{船名}}/handover_shell/MEMORY.md"
  local MEM="/root/.codebuddy/projects/workspace/memory/MEMORY.md"
  if [ ! -f "$MEM" ] && [ -f "$MEM_TPL" ]; then
    mkdir -p "$(dirname "$MEM")" 2>/dev/null
    cp -f "$MEM_TPL" "$MEM" 2>/dev/null
  fi
  [ -f "$U" ] || cp -f "$TPL/CODEBUDDY.md" "$U" 2>/dev/null
  [ -f "$P" ] || cp -f "$TPL/CODEBUDDY.md" "$P" 2>/dev/null
  [ -f "$UR" ] || cp -f "$TPL/ship-dispatch-core.md" "$UR" 2>/dev/null
  [ -f "$PR" ] || cp -f "$TPL/ship-dispatch-core.md" "$PR" 2>/dev/null
  python3 "$UNION" --out "$U" "$TPL/CODEBUDDY.md" "$U" "$P" >/dev/null 2>&1
  python3 "$UNION" --out "$UR" "$TPL/ship-dispatch-core.md" "$UR" "$PR" >/dev/null 2>&1
  cp -f "$U" "$P" 2>/dev/null; cp -f "$UR" "$PR" 2>/dev/null
  # 把并集结果回写仓内模板，防止下次 pull 又用旧条款覆盖；由 publish 正常快进推送
  cp -f "$U" "$TPL/CODEBUDDY.md" 2>/dev/null; cp -f "$UR" "$TPL/ship-dispatch-core.md" 2>/dev/null
  # 校验四处与模板一致（传播成功的唯一判据）；CODEBUDDY 查「办完即备份+一.68」，
  # core 是精简版只含「办完即复盘」不含「办完即备份」——原版对 4 处一律查「办完即备份」
  # 致永久报 2/4 自愈未成功，2026-12-23 按各文件实际锚点分别校验修正。
  local n=0
  for f in "$U" "$P"; do
    grep -q '办完即备份' "$f" 2>/dev/null && grep -q '一.68' "$f" 2>/dev/null && n=$((n+1))
  done
  for f in "$UR" "$PR"; do
    grep -q '办完即复盘' "$f" 2>/dev/null && n=$((n+1))
  done
  [ "$n" -eq 4 ] && echo "  [启动记忆] ✅ 四处按并集同步且与模板一致（CODEBUDDY含办完即备份+一.68 2/2、core含办完即复盘 2/2）" \
                 || echo "  [启动记忆] ⚠️ 仅 $n/4 处锚点齐全，请核对模板"
  [ "$n" -eq 4 ]
}

# ---------- 备份三件套自检（落点/真备份任务/触发规矩）——报告缺口，不静默 ----------
# 注意：本脚本只做"报告"，建任务/定落点由伙伴的 WorkBuddy 读启动记忆后按规矩自动补齐
# （automation 建任务、资料库上传是工具动作，shell 不越权代替）。
CheckBackupReadiness(){
  local MC=/root/.codebuddy/CODEBUDDY.md
  [ -f "$MC" ] || MC="$HOME/.codebuddy/CODEBUDDY.md"   # ★豆包专线兜底（豆包沙箱读家目录）
  echo "  [备份自检] 触发规矩(启动记忆含办完即备份)：$(grep -c '办完即备份' "$MC" 2>/dev/null) 处"
  echo "  [备份自检] 出包工具 auto_config.py：$(ls "$SHARED/community/tools/handover-generator/auto_config.py" >/dev/null 2>&1 && echo 在 || echo 缺)"
  echo "  [备份自检] 私有库落点/真备份任务：由伙伴 WorkBuddy 开工自检自动建/核（详见 onboarding 第四节），本脚本不代替工具动作"
  local gv gc
  gv=$(git -C "$ROOT" remote get-url github 2>/dev/null || echo 未配)
  gc=$(git -C "$SHARED" remote get-url github 2>/dev/null || echo 未配)
  echo "  [备份自检] GitHub 镜像兜底：vault=$gv community=$gc（未配＝按 onboarding 镜像节补，防码云封号断拉；2026-12-22 用户定）"
}

GitPull(){
  local D="$1" NAME="$2"
  if [ -d "$D/.git" ]; then
    before=$(git -C "$D" rev-parse --short HEAD 2>/dev/null || echo '?')
    if git -C "$D" pull --ff-only origin master >/tmp/up_pull_$NAME.log 2>&1; then
      after=$(git -C "$D" rev-parse --short HEAD 2>/dev/null || echo '?')
      echo "  [$NAME] pull OK $before → $after"
    else
      if grep -qiE 'conflict|diverging|non-fast-forward' /tmp/up_pull_$NAME.log 2>/dev/null; then
        echo "  [$NAME] ⚠️ 拉取遇冲突/分叉：必须人工取并集解冲突，严禁 --force 强推"
      else
        echo "  [$NAME] ⚠️ pull 未成功（远端不可达？），用本地现有规则继续；详见 /tmp/up_pull_$NAME.log"
      fi
    fi
  else
    echo "  [$NAME] ⚠️ 非 git 仓或未 clone：$D（新沙箱请先 git clone 两仓）"
  fi
}

case "$MODE" in
  pull|sync)
    echo "=== 开工同步（纯双仓 git pull）==="
    echo "  [共有仓] 实际拉取路径：$SHARED"
    GitPull "$ROOT" vault
    GitPull "$SHARED" shared
    # 启动记忆随仓自愈：用 vault 仓内模板覆盖本地四处，规矩自动进大脑（不靠人主动复制口令）
    echo "=== 启动记忆随仓自愈 ==="
    SyncMemoryFromVault || echo "  [启动记忆] 自愈未成功，按上面提示处理"
    # ★豆包专线（2026-12-23 船长定）：豆包沙箱额外同步 $HOME/.codebuddy 四处；其它 AI 助手不触发。
    if [ -f "$ROOT/skills/ship-platform-guide/scripts/doubao_route.sh" ] && \
       bash "$ROOT/skills/ship-platform-guide/scripts/doubao_route.sh" detect >/dev/null 2>&1; then
      echo "=== 豆包路线启动记忆（Doubao only｜/root 口径不动）==="
      bash "$ROOT/skills/ship-platform-guide/scripts/doubao_route.sh" sync
    fi
    # 备份三件套自检：报告缺口，由伙伴 WorkBuddy 读启动记忆后自动补齐
    echo "=== 备份就绪自检 ==="
    CheckBackupReadiness
    # pre-push 钩子随开工同步刷新（2026-12-23 定：换沙箱后钩子不在＝裸 push 又能绕过先拉后推与开工门留痕，见坑 GF-31）
    echo "=== pre-push 钩子刷新 ==="
    HOOK_SH="$ROOT/skills/ship-platform-guide/scripts/git-hooks/install-hooks.sh"
    if [ -f "$HOOK_SH" ]; then
      bash "$HOOK_SH" "$ROOT" 2>/dev/null | tail -1
      [ -n "$SHARED" ] && [ -d "$SHARED/.git" ] && bash "$HOOK_SH" "$SHARED" 2>/dev/null | tail -1
    else
      echo "  ⚠️ 找不到 $HOOK_SH：本沙箱裸 push 不受拦，请检查仓完整性"
    fi
    # Dify 办单前核对工具就绪自检（2026-12-23 用户选 A 定：开工自检→缺就自动建，不等话术）
    echo "=== 工具就绪自检 ==="
    bash "$ROOT/skills/ship-platform-guide/scripts/dify_ready_gate.sh" 2>&1 | grep -v '^READY$\|^NEED_BUILD$\|^NO_DOCKER$'
    # 联动自检（启动记忆四处联动 + 脱敏包/跨平台包重生成 + 全套闸门）
    echo "=== 联动自检 ==="
    bash "$ROOT/skills/ship-platform-guide/scripts/sync_rules.sh" 2>&1 | tail -12
    echo "=== 开工补推（本地已改动未推内容 → 自检 → 补推；无改动秒退）==="
    bash "$ROOT/skills/ship-platform-guide/scripts/auto_push.sh" 2>&1 | tail -20
    ap_rc=${PIPESTATUS[0]}
    if [ "$ap_rc" -ne 0 ]; then
      echo "⚠️ 开工补推未成功（auto_push 退出码 $ap_rc）：vault 可能有未提交/未推改动，禁止把本行当成同步成功——按上面报错处理（取并集/先提交再 pull）后再办单，严禁 --force"
    else
      echo "SYNCED 双仓已对齐、联动自检完成、本地未推改动已补推"
    fi
    ;;
  check)
    [ -d "$ROOT/.git" ] && echo "vault OK" || echo "vault MISSING"
    [ -d "$SHARED/.git" ] && echo "shared OK" || echo "shared MISSING"
    ;;
  *) echo "用法: bash update.sh pull|sync|check" ;;
esac
