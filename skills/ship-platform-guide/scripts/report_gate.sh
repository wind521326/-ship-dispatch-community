#!/bin/bash
# 复盘报告第三段「已落地整改与提速」硬闸（2026-12-16 执行走样后定）
# 目的：把"第三段只写整改/提速、不写办单流水账、已落地须有写回证据"从软约束
#       变成出报告前必过的机械闸门——不靠记性。
# 用法：bash report_gate.sh <复盘草稿文件路径>
# 退出码：0=通过可发；1=FAIL 必须重写第三段；2=用法/文件错误
set -u
F="${1:-}"
if [ -z "$F" ] || [ ! -f "$F" ]; then
  echo "❌ 用法: bash report_gate.sh <复盘草稿文件路径>"; exit 2
fi
TXT=$(cat "$F")
fail=0
flag(){ echo "❌ $1"; fail=1; }
pass(){ echo "✅ $1"; }

echo "=== 复盘第三段硬闸自检 ==="

# 定位第三段：允许「三、」「三 ·」「第 3 段」「已落地整改与提速」等多种标题写法
SEC=$(printf '%s\n' "$TXT" | awk '
  /三[、.．]|第[[:space:]]*3[[:space:]]*段|已落地整改与提速/ {p=1}
  p && /四[、.．]|第[[:space:]]*4[[:space:]]*段|未落地项/ {exit}
  p {print}
')
if [ -z "$SEC" ]; then
  flag "未识别到第三段（需含『三、/第3段/已落地整改与提速』标题），检查草稿结构"
  echo "=========================="; [ "$fail" -eq 0 ] && echo "通过" || echo "FAIL：重写后再跑"; exit $fail
fi

# 闸1：办单过程词扎堆 —— 第三段若反复出现"办单执行结果"词汇，判为流水账
PROC_WORDS="fail 空|核对通过|oneshot|填完|整表|参与人确认|代点|升序|链接.*消失|状态变|已完结|待.*审批|读回|10\.[0-9]s"
NPROC=$(printf '%s\n' "$SEC" | grep -oE "$PROC_WORDS" | wc -l | tr -d ' ')
if [ "$NPROC" -ge 3 ]; then
  flag "第三段检出 $NPROC 个办单过程词（fail空/发起/代点/升序/整表等）——疑似写成办单流水账。这些属第1、2段，删掉或换成『改了哪个文件/下次少踩什么坑』"
else
  pass "闸1 办单过程词仅 $NPROC 个，未扎堆"
fi

# 闸2：声称"已落地/已解决/已整改"必须有写回证据（文件名 + 自检/同步字样）
if printf '%s\n' "$SEC" | grep -qE "已落地|已解决|已整改|已写回"; then
  HASFILE=$(printf '%s\n' "$SEC" | grep -oE "SKILL\.md|scripts/|\.js|\.json|总纲|规范|台账|sync_rules|自检|diff" | wc -l | tr -d ' ')
  if [ "$HASFILE" -lt 1 ]; then
    flag "第三段声称『已落地/已解决』却无任何写回文件名或自检/同步证据——按配套纪律不算落地，改列第4段"
  else
    pass "闸2 声称已落地且带写回/自检证据（命中 $HASFILE 处）"
  fi
else
  pass "闸2 未声称已落地，跳过写回证据核验"
fi

# 闸3：必须有实质内容或明确写"无提速点+理由"
CLEAN=$(printf '%s\n' "$SEC" | sed 's/^[#*|[:space:]-]*//' | tr -d '\n')
if [ "${#CLEAN}" -lt 8 ]; then
  flag "第三段内容过短（<8字），需写清整改/提速或明确写『本次无提速点及理由』"
else
  pass "闸3 第三段有实质内容"
fi

echo "=========================="
if [ "$fail" -eq 0 ]; then
  echo "✅ 三段硬闸全部通过，可发报告"
else
  echo "🚫 FAIL：必须重写第三段，再次跑本脚本通过后才发"
fi
exit $fail
