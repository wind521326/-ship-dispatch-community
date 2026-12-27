#!/bin/bash
# doubao_route.sh ——【豆包专用路线】只服务豆包沙箱（普通用户 user，无 /root 写权限）。
#
# ★本文件是「豆包的」，2026-12-23 陈政船长定，硬边界：
#   不得把其它 AI 助手（CodeBuddy / Cursor / Codex / Claude Code 等）使用的 /root/.codebuddy 口径改掉。
#   两条路线并行、互不覆盖：
#     路线A（原口径 · /root/.codebuddy/**）：其它 AI 助手继续用；本脚本【只读体检、绝不改写】。
#     路线B（豆包专线 · $HOME/.codebuddy/** + 豆包用户技能目录）：本脚本负责同步与自检。
#   判定：$HOME 不是 /root 且存在 ~/.doubao（或显式 DOUBAO_SANDBOX=1）＝走豆包路线；
#         其它情况一律不介入，原脚本行为不变。
#
# 用法：
# ★豆包专线（2026-12-23 陈政船长定）：豆包专用，与其它 AI 助手并行，绝不改 /root 原口径。
#   bash doubao_route.sh detect   # 是否豆包沙箱（返回 0=是，1=否）
#   bash doubao_route.sh sync     # 装/同步豆包路线（9 技能软链 + 启动记忆四处 + 记忆索引）
#   bash doubao_route.sh check    # 豆包路线自检（五层保险 + 文首第一句 + 路线A 只读体检）
#
# 幂等：可反复跑，只更新软链/并集，不重复写规则。
set -u
TAG="【豆包路线】"
DOUBAO_HOME="$HOME/.codebuddy"
ROOT_PKG="/workspace/昌汇688规则包"
SUB="$ROOT_PKG/昌汇688"
UCODE="$DOUBAO_HOME/CODEBUDDY.md"
URULE="$DOUBAO_HOME/rules/ship-dispatch-core.md"
PCODE="/workspace/CODEBUDDY.md"
PRULE="/workspace/.codebuddy/rules/ship-dispatch-core.md"
MEM="$DOUBAO_HOME/projects/workspace/memory/MEMORY.md"
TPL="$SUB/启动记忆"
SKILL_LIST="changhui688-platform-guide changhui688-login changhui688-voyage-plan changhui688-pre-departure-selfcheck changhui688-pre-voyage-meeting changhui688-nautical-knowledge changhui688-port-report changhui688-emergency-drill changhui688-monthly-maintenance changhui688-regulations"

public_repo(){
  # ★公开仓路径禁写死旧名（2026-12-27 实测：本函数两处写死 /workspace/ship-dispatch-shared，
  #   而现行权威副本名是 public（remote=ship-dispatch-community），于是自检恒报「仅 1/2 仓装了 pre-push 钩子」假红。
  #   按 remote 指向 ship-dispatch-community 优先，多候选存在性兜底，与 prework_gate/lib_path 同口径。
  for CAND in /workspace/ship-dispatch-community /workspace/ship-dispatch-public /workspace/ship-dispatch-shared; do
    [ -d "$CAND/.git" ] || continue
    CR=$(git -C "$CAND" remote get-url origin 2>/dev/null || true)
    case "$CR" in *ship-dispatch-community*) echo "$CAND"; return 0 ;; esac
  done
  for CAND in /workspace/ship-dispatch-community /workspace/ship-dispatch-public /workspace/ship-dispatch-shared; do
    [ -d "$CAND/.git" ] && { echo "$CAND"; return 0; }
  done
  return 1
}

detect(){
  [ "$HOME" != "/root" ] || return 1
  [ -d "$HOME/.doubao" ] || [ -n "${DOUBAO_SANDBOX:-}" ] || return 1
  [ -d "$SUB/skills" ] || return 1
  return 0
}

# 豆包技能根目录（多个候选按存在性探测，不写死单一名字）
doubao_skill_roots(){
  for d in "$HOME/.doubao/agent_mode/workspace/.user_skills" \
           "$HOME/.doubao/agent_mode/workspace/.skills"; do
    [ -d "$d" ] && echo "$d"
  done
}

case "${1:-check}" in
  detect)
    detect && { echo "DOUBAO_ROUTE"; exit 0; } || { echo "NOT_DOUBAO"; exit 1; }
    ;;

  sync)
    detect || { echo "$TAG 非豆包沙箱，跳过（路线A 原样不动）"; exit 0; }
    echo "$TAG 同步开始（只写 \$HOME/.codebuddy，不碰 /root）"
    # 1) 9 技能软链：豆包用户技能目录 + 豆包家目录副本
    n=0
    for d in "$SUB"/skills/changhui688-*; do
      [ -d "$d" ] || continue
      base="$(basename "$d")"
      for SR in $(doubao_skill_roots); do ln -sfn "$d" "$SR/$base"; done
      mkdir -p "$DOUBAO_HOME/skills"; ln -sfn "$d" "$DOUBAO_HOME/skills/$base"
      n=$((n+1))
    done
    echo "$TAG 已软链 $n 个技能（豆包技能目录 + \$HOME/.codebuddy/skills）"
    # 2) 启动记忆四处（取并集，禁整份覆盖；真源缺失才落模板）
    mkdir -p "$DOUBAO_HOME/rules" "$(dirname "$PRULE")"
    UNION="$SUB/skills/changhui688-platform-guide/scripts/memory_union.py"
    [ -f "$UCODE" ] || cp -f "$TPL/CODEBUDDY.md" "$UCODE"
    [ -f "$URULE" ] || cp -f "$TPL/ship-dispatch-core.md" "$URULE"
    [ -f "$PCODE" ] || cp -f "$UCODE" "$PCODE"
    [ -f "$PRULE" ] || cp -f "$URULE" "$PRULE"
    if [ -f "$UNION" ]; then
      python3 "$UNION" --out "$UCODE" "$UCODE" "$PCODE" "$TPL/CODEBUDDY.md" >/dev/null 2>&1
      python3 "$UNION" --out "$URULE" "$URULE" "$PRULE" "$TPL/ship-dispatch-core.md" >/dev/null 2>&1
    fi
    cp -f "$UCODE" "$PCODE"; cp -f "$URULE" "$PRULE"
    echo "$TAG 启动记忆四处已按并集同步（$UCODE / $PCODE / $URULE / $PRULE）"
    # 3) 自动记忆索引
    if [ ! -f "$MEM" ] && [ -f "$SUB/handover_shell/MEMORY.md" ]; then
      mkdir -p "$(dirname "$MEM")"; cp -f "$SUB/handover_shell/MEMORY.md" "$MEM"
      echo "$TAG 自动记忆索引已落位"
    else
      echo "$TAG 自动记忆索引已在位"
    fi
    # 4) ★装到位＝闸门真正在位（2026-12-24 总纲第57条）：
    #    豆包只软链技能、不装 git hooks → pre-push 闸在豆包沙箱形同虚设（GF-34）。
    #    此处真装两仓 pre-push 钩子（幂等，通用路线脚本，不碰 /root 口径）。
    HINST="$SUB/skills/changhui688-platform-guide/scripts/git-hooks/install-hooks.sh"
    for R in "/workspace/昌汇688规则包" "$(public_repo)"; do
    [ -n "$R" ] || { ng "公开仓未找到（/workspace 下无 community/public/shared 副本）"; continue; }
      [ -d "$R/.git" ] || continue
      [ -f "$HINST" ] && bash "$HINST" "$R" 2>/dev/null | tail -1
    done
    # 5) 环境适配卡：豆包沙箱浏览器工具名/路径与 /root 口径不同，坑库命令不能盲抄
    CARD="/workspace/豆包环境适配卡.md"
    {
      echo "# 豆包环境适配卡（ doubao_route.sh sync 自动生成）"
      echo
      echo "- HOME：$HOME（豆包路线 B，与 /root 路线 A 并行，互不覆盖）"
      echo "- 浏览器工具：$(command -v agent-browser 2>/dev/null || echo '未找到 agent-browser；按豆包侧实际工具名换算，禁照抄 /root 路径')"
      echo "- python3：$(command -v python3 2>/dev/null || echo 缺失)"
      echo "- node：$(command -v node 2>/dev/null || echo 缺失)"
      echo "- 执行中段门禁：$(ls "$SUB/skills/changhui688-platform-guide/scripts/exec_gate.py" >/dev/null 2>&1 && echo '已就位，办单写 JS/点按钮/核结果前必过 exec_gate.py' || echo '缺失')"
      echo "- 装好自检：bash \"$SUB/skills/changhui688-platform-guide/scripts/doubao_route.sh\" check"
      echo "- 办单口令：办单先跑 preflight_gate.sh，横幅报「执行门禁：已生成」后按 manifest 白名单执行"
    } > "$CARD"
    echo "$TAG 环境适配卡已落位：$CARD"
    ;;

  check)
    pass=0; fail=0
    ok(){ echo "  ✅ $1"; pass=$((pass+1)); }
    ng(){ echo "  ❌ $1"; fail=$((fail+1)); }
    echo "=== 豆包路线自检（Doubao only｜/root 口径原样保留，仅只读体检）==="
    if ! detect; then
      echo "$TAG 当前不是豆包沙箱，本路线不适用（路线A 照常）"
      exit 0
    fi
    echo "[1/7] 10 技能可达（豆包技能目录）"
    n=0
    for SR in $(doubao_skill_roots); do
      c=0
      for d in $SKILL_LIST; do [ -f "$SR/$d/SKILL.md" ] && c=$((c+1)); done
      [ "$c" -gt "$n" ] && n=$c
    done
    [ "$n" -eq 10 ] && ok "10 个技能在豆包技能目录全部可达" || ng "仅 $n/10 可达（跑 sync 重链）"
    echo "[2/7] 用户级启动记忆（豆包家目录）"
    [ -f "$UCODE" ] && grep -q "收到，陈政船长，我这就办" "$UCODE" && ok "用户级 CODEBUDDY.md 含第一句" || ng "用户级 CODEBUDDY.md 缺失或无第一句"
    echo "[3/7] 用户级 + 项目级 alwaysApply 规则"
    [ -f "$URULE" ] && grep -q "alwaysApply: true" "$URULE" && ok "用户级规则 alwaysApply" || ng "用户级规则缺失"
    [ -f "$PRULE" ] && grep -q "alwaysApply: true" "$PRULE" && ok "项目级规则 alwaysApply" || ng "项目级规则缺失"
    echo "[4/7] 自动记忆索引"
    [ -f "$MEM" ] && grep -q "办航次计划" "$MEM" && ok "自动记忆含办单触发词" || ng "自动记忆索引缺失或无触发词"
    echo "[5/7] 技能文首第一句 + 启动记忆锚点"
    c=$(cd "$SUB/skills" && grep -l '收令第一句固定回应' changhui688-*/SKILL.md 2>/dev/null | wc -l)
    [ "$c" -ge 10 ] && ok "10 个技能文首均含第一句" || ng "仅 $c/10 个技能含第一句"
    grep -q '造飞轮闭环' "$UCODE" && grep -q '办完即备份' "$UCODE" && ok "启动记忆含造飞轮闭环+办完即备份" || ng "启动记忆缺造飞轮闭环/办完即备份"
    echo "[6/7] 路线A（/root）只读体检 —— 不改动，仅告知状态"
    if [ -f /root/.codebuddy/CODEBUDDY.md ] 2>/dev/null; then
      ok "路线A 可用（其它 AI 助手口径健全，本脚本未改动）"
    else
      echo "  ℹ️  路线A 在本沙箱不可见（无 /root 权限）——属正常，其它 AI 助手环境不受影响"
    fi
    echo "[7/7] 执行中段门禁与 pre-push 钩子在位（总纲第57条：装好必须真能拦）"
    EG="$SUB/skills/changhui688-platform-guide/scripts/exec_gate.py"
    [ -f "$EG" ] && python3 "$EG" --selftest >/dev/null 2>&1 && ok "exec_gate 中段门禁自检 18/18 全过（GF-42 表单上下文＋GF-44 标签在册）" || ng "exec_gate 缺失或自检失败（中段零拦截，229B 同族必复发）"
    CG="$SUB/skills/changhui688-platform-guide/scripts/captcha_gate.py"
    [ -f "$CG" ] && python3 "$CG" --selftest >/dev/null 2>&1 && ok "captcha_gate 验证码硬闸自检 5/5 全过（GF-47 治 GP-32 重犯）" || ng "captcha_gate 缺失或自检失败（验证码空图三刷必复发）"
    DG="$SUB/skills/changhui688-platform-guide/scripts/dispatch_guard.py"
    [ -f "$DG" ] && python3 "$DG" --selftest >/dev/null 2>&1 && ok "dispatch_guard 自查闸自检全过（GF-45 强制声明 TYPE）" || ng "dispatch_guard 缺失或自检失败"
    HN=0
    for R in "/workspace/昌汇688规则包" "$(public_repo)"; do
    [ -n "$R" ] || { ng "公开仓未找到（/workspace 下无 community/public/shared 副本）"; continue; }
      [ -f "$R/.git/hooks/pre-push" ] && [ -x "$R/.git/hooks/pre-push" ] && HN=$((HN+1))
    done
    [ "$HN" -eq 2 ] && ok "两仓 pre-push 钩子均已装位（跑 sync 自动装）" || ng "仅 $HN/2 仓装了 pre-push 钩子（跑 sync 补装）"
    echo "========================================"
    if [ "$fail" -eq 0 ]; then echo "✅ 豆包路线全绿：七层齐全，本沙箱可完整接手。"; exit 0
    else echo "❌ 豆包路线有 $fail 项异常，先跑 sync 再自检。"; exit 1; fi
    ;;

  *)
    echo "用法: bash doubao_route.sh detect|sync|check"; exit 2 ;;
esac
