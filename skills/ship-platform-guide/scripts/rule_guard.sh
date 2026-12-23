#!/usr/bin/env bash
# 规则一致性自检（2026-11-29 用户要求：改规则必须落成唯一现行版本）
# 用法：bash scripts/rule_guard.sh
# 退出码 0 = 无残留；1 = 发现旧口径残留，需删除或标注“已废止”。

set -u
source "$(dirname "${BASH_SOURCE[0]}")/lib_path.sh"
PKG="$(resolve_pkg_root)"
SKILLS_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$SKILLS_ROOT" || exit 1

fail=0

# 一、旧停手口径残留（航次计划曾被错写成“办到待岸基确认即止”）
OLD_STOP='待岸基确认即止|办到“?待岸基确认”?[^。]*算[成本]次办完|到待岸基确认）'

echo "[1] 旧停手口径残留："
hits=$(grep -rnE "$OLD_STOP" --include=*.md --include=*.json . 2>/dev/null | grep -v '已废止')
if [ -n "$hits" ]; then
  echo "$hits"
  fail=1
else
  echo "  OK 无残留"
fi

# 二、停手口径三件套必须在场（缺一条即视为规则丢失）
echo "[2] 停手口径三件套："
check_has() { # $1=文件 $2=关键短语 $3=说明
  if grep -qF "$2" "$1" 2>/dev/null; then
    echo "  OK $3"
  else
    echo "  MISS $3（$1 未含“$2”）"
    fail=1
  fi
}
check_has "ship-voyage-plan/SKILL.md"               "船长审批"                    "航次计划：船长审批留用户"
check_has "ship-pre-voyage-meeting/SKILL.md"        "停手口径与自查一致"          "航次会议：按已完结按钮停"
check_has "ship-pre-departure-selfcheck/SKILL.md"    "点击后单据即变为"            "开航前自查：按已完结按钮停"
check_has "ship-platform-guide/references/kickoff-checklist.md" "航次会议（确认环节）"  "检查表：会议与自查同口径"

# 三、地名红线残留（东口线/去程不得出现{{西口航道地标}}）
echo "[3] 东口线、去程的“{{西口航道地标}}”残留："
hits=$(grep -rn "{{西口航道地标}}" ship-voyage-plan/references/templates/*.json 2>/dev/null \
  | grep -E 'A[1-6]|B[1-6]' | grep -v '已废止')
if [ -n "$hits" ]; then
  echo "$hits"
  fail=1
else
  echo "  OK 无残留"
fi

# 四、复盘第三段硬闸措施在场（2026-12-16 执行走样后固化）
echo "[4] 复盘第三段硬闸措施："
GATE="ship-platform-guide/scripts/report_gate.sh"
if [ -x "$GATE" ]; then
  echo "  OK report_gate.sh 存在且可执行"
else
  echo "  MISS report_gate.sh 缺失或不可执行"
  fail=1
fi
check_has "$GATE" "办单过程词" "硬闸脚本含办单流水账拦截逻辑"
check_has "ship-platform-guide/references/wrapup-checklist.md" "第三段硬闸" "收尾表含第三段硬闸条目"
if grep -qF "机械自检" "../复盘行动规范-供豆包照办.md" 2>/dev/null; then
  echo "  OK 复盘规范含机械自检条款"
else
  echo "  MISS 复盘规范含机械自检条款"
  fail=1
fi

# 五、三单全景双闸门在场（2026-12-16 用户追问开工全景未执行后固化）
echo "[5] 三单全景双闸门措施："
PG="ship-platform-guide/scripts/panorama_gate.sh"
if [ -x "$PG" ]; then
  echo "  OK panorama_gate.sh 存在且可执行"
else
  echo "  MISS panorama_gate.sh 缺失或不可执行"
  fail=1
fi
check_has "$PG" "预计离泊时间" "收尾闸含预离时间字段检查"
check_has "$PG" "会议结束时间" "收尾闸含会议结束时间字段检查"
check_has "ship-platform-guide/references/kickoff-checklist.md" "panorama_gate.sh kickoff" "开工检查表含全景闸调用"
check_has "ship-platform-guide/references/wrapup-checklist.md" "未完结状态卡" "收尾检查表含未完结状态卡条目"
check_has "$PG" "heban" "合办闸 heban 模式在场"

# 六、2026-12-17 用户19条核对后的防走样纪律在场（第4/10/11/16条：软规则靠记性必走样、整改脚本说了算）
echo "[6] 2026-12-17 防走样纪律条款在场："
T="${PKG:-/workspace/规则包}/00-规则总纲.md"
if grep -qF "〔锚点:RG-19LIST〕" "$T" || grep -qF "2026-12-17 用户 19 条核对入册" "$T" 2>/dev/null; then
  echo "  OK 总纲含 2026-12-17 19条核对清单"
else
  echo "  MISS 总纲缺 2026-12-17 19条核对清单"
  fail=1
fi
check_has "ship-platform-guide/scripts/report_gate.sh" "闸2" "第三段硬闸含写回证据核验"
if grep -qF "〔锚点:RG-PART-ASC〕" "$T" || grep -qF "参与人确认同样严格按航次号升序" "$T" 2>/dev/null; then
  echo "  OK 总纲含参与人确认升序条款"
else
  echo "  MISS 总纲缺参与人确认升序条款"
  fail=1
fi
if grep -qF "〔锚点:RG-OVERTIME-LEDGER〕" "$T" || grep -qF "超时整改留痕＝机器台账＋脚本出表" "$T" 2>/dev/null; then
  echo "  OK 总纲含机器台账+脚本出表条款"
else
  echo "  MISS 总纲缺机器台账+脚本出表条款"
  fail=1
fi

# 七、2026-12-17 多账号共改真相源：权限口径不得写反（6.6节／第20条）
# 防两类走样：①条款丢失 ②出现"从端只准pull不准改/只有主端能改"这类把并发风险误当权限限制的说法
echo "[7] 2026-12-17 多账号共改真相源权限口径："
if grep -qF "〔锚点:RG-DUAL-EDIT〕" "$T" 2>/dev/null && grep -qF "两边都有权直接改规则" "$T" 2>/dev/null; then
  echo "  OK 总纲含多账号共改条款（两边都有权改）"
else
  echo "  MISS 总纲缺多账号共改条款（两边都有权改）"
  fail=1
fi
if grep -qF "〔锚点:RG-NO-FORCE〕" "$T" 2>/dev/null || grep -qF "严禁 \`--force\` 强推覆盖" "$T" || grep -qF "严禁 \`git push --force\`" "$T" 2>/dev/null; then
  echo "  OK 总纲含禁止强推覆盖条款"
else
  echo "  MISS 总纲缺禁止强推覆盖条款"
  fail=1
fi
# 反向检测：不得出现把从端写成"只准pull/不准改/不得改"的权限限制口径
if grep -nE '只准 ?pull|不准改总纲|不得改总纲|从端不得改|禁止改总纲' "$T" 2>/dev/null | grep -v '不许说' | grep -v '误' | head -1 | grep -q .; then
  echo "  ERR 总纲出现把从端限制成只读的错误权限口径"
  fail=1
else
  echo "  OK 无把从端限制成只读的错误口径"
fi

# 八、2026-12-17 台账结构：多端共写时不得黏行、不得违反"最新在最上"、末尾须留换行
# 起因：第二账号接手时用" || "把新记录拼在末行行尾，挤成一行两段，且加在表尾违反排序惯例
echo "[8] 2026-12-17 台账结构（多端共写防黏行）："
LG_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd || echo "")"
if [ -z "$LG_DIR" ] || [ ! -f "$LG_DIR/ledger_guard.sh" ]; then
  LG_DIR="${PKG:-/workspace/规则包}/skills/ship-platform-guide/scripts"
fi
if [ -f "$LG_DIR/ledger_guard.sh" ]; then
  if bash "$LG_DIR/ledger_guard.sh" 2>&1 | sed 's/^/  /'; then
    :
  else
    fail=1
  fi
else
  echo "  MISS 缺台账结构闸门脚本 ledger_guard.sh"
  fail=1
fi

# 九、2026-12-17 两端一律"先拉后推"：条款必须在场 + 机制兜底在位 + 反向拦截错误口径
# 起因：用户"2个账号不应该都是先拉后推吗"纠正。此前只写了"主端推/从端拉"的错峰口径，
# 容易被误读成"主端不用拉"。硬规矩：两个账号都是"先拉 → 再改 → 再推"，无一例外。
echo "[9] 2026-12-17 两端一律先拉后推："
COLLAB_SH="$SKILLS_ROOT/ship-platform-guide/scripts/collab_check.sh"
# 9.0 第二账号接入核验脚本必须在位（拉完远端后自检新规矩到没到位）
if [ -f "$COLLAB_SH" ]; then
  echo "  OK 第二账号接入核验脚本 collab_check.sh 在位"
else
  echo "  MISS 缺 collab_check.sh（第二账号拉完无法自检新规矩到位）"
  fail=1
fi
SYNC_SH="$SKILLS_ROOT/ship-platform-guide/scripts/sync_rules.sh"
# 9.1 条款在场：总纲须含"两个账号同等适用/无一例外"与"主端改规则前也要先 pull"类表述
if grep -qF "两个账号同等适用" "$T" 2>/dev/null || grep -qF "无一例外" "$T" 2>/dev/null; then
  echo "  OK 总纲含'两账号同等适用先拉后推'条款"
else
  echo "  MISS 总纲缺'两账号同等适用先拉后推'条款"
  fail=1
fi
if grep -qF "主端改规则前也要先 pull" "$T" 2>/dev/null; then
  echo "  OK 总纲明确'主端改规则前也要先 pull'"
else
  echo "  MISS 总纲未明确'主端改规则前也要先 pull'"
  fail=1
fi
# 9.2 机制兜底在位：sync_rules.sh 必须有 [A0] 先拉远端 与 [C] 脱敏包先拉远端
if [ -f "$SYNC_SH" ]; then
  if grep -qF "[A0] 先拉远端" "$SYNC_SH" 2>/dev/null && grep -qF "pull --ff-only" "$SYNC_SH" 2>/dev/null; then
    echo "  OK sync_rules.sh 含 [A0] 先拉远端 + ff-only 拉取"
  else
    echo "  MISS sync_rules.sh 缺 [A0] 先拉远端 / ff-only 拉取"
    fail=1
  fi
  if grep -qF "脱敏包先拉远端" "$SYNC_SH" 2>/dev/null; then
    echo "  OK sync_rules.sh 含脱敏包先拉远端段（[C0]）"
  else
    echo "  MISS sync_rules.sh 缺脱敏包先拉远端段（[C0]）"
    fail=1
  fi
  if grep -qF "严禁 --force 强推" "$SYNC_SH" 2>/dev/null || grep -qiF "严禁 \`--force\`" "$SYNC_SH" 2>/dev/null; then
    echo "  OK sync_rules.sh 冲突时明写'严禁 --force 强推'"
  else
    echo "  MISS sync_rules.sh 冲突时未明写'严禁 --force 强推'"
    fail=1
  fi
else
  # sync_rules.sh 为私有仓专属双仓同步脚本，公开仓不含，缺失不算缺陷、不计 fail
  echo "  · sync_rules.sh 为私有仓专属脚本，公开仓不校验在位"
fi
# 9.3 反向检测：不得出现"主端不用拉/主端只管推/从端才要拉"这类把先拉后推只限一端的错误口径
if grep -nE '主端不用拉|主端不必拉|主端只需推|主端只管推|从端才要拉|只有从端.*拉' "$T" "$SKILLS_ROOT"/*/SKILL.md "${PKG:-/workspace/规则包}/手册柜总索引.md" 2>/dev/null \
   | grep -v '不是' | grep -v '误' | grep -v '纠正' | head -1 | grep -q .; then
  echo "  ERR 出现把'先拉后推'只限一端的错误口径"
  fail=1
else
  echo "  OK 无把'先拉后推'只限一端的错误口径"
fi

echo
if [ "$fail" -eq 0 ]; then
  echo "全部通过。"
else
  echo "存在不一致：先修文件，再汇报改了哪几处。"
fi
exit "$fail"
