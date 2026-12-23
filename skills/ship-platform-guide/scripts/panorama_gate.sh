#!/usr/bin/env bash
# 三单全景双闸门（2026-12-16 用户两次追问后定）
# 目的：把"开工报三单全景""收尾附未完结状态卡"从软规则变成机械闸门——不靠记性。
#   开工闸（kickoff）：登录第一账号后、办第一张单前，必须已输出三单全景三行。
#   收尾闸（wrapup）：四段复盘后，必须附未完结状态卡，逐条带 航次号 / 航次计划预离时间 / 航次会议结束时间。
# 合办闸（heban）：办完一张单准备收尾时，若同航次仍有未办任务（返程=自查/计划互合；去程=再加会议），
#   必须已一并办完或有正当理由（用户点名不加/红线停手），否则 FAIL——防"办完计划就收工、忘了合办自查"。
# 用法：
#   bash panorama_gate.sh kickoff <开工报告草稿文件>
#   bash panorama_gate.sh wrapup  <复盘报告草稿文件>
#   bash panorama_gate.sh heban   <收尾报告草稿文件>
# 退出码：0=通过；1=FAIL 必须补齐；2=用法错误
set -u
MODE="${1:-}"; F="${2:-}"
if [ "$MODE" != "kickoff" ] && [ "$MODE" != "wrapup" ] && [ "$MODE" != "heban" ]; then
  echo "❌ 用法: bash panorama_gate.sh kickoff|wrapup|heban <草稿文件>"; exit 2
fi
if [ ! -f "$F" ]; then echo "❌ 文件不存在: $F"; exit 2; fi
TXT=$(cat "$F")
fail=0
flag(){ echo "❌ $1"; fail=1; }
pass(){ echo "✅ $1"; }

echo "=== 三单全景闸门自检 [$MODE] ==="

if [ "$MODE" = "kickoff" ]; then
  # 开工闸：三类单据必须都在场
  for kw in "航次会议" "航次计划" "开航前自查"; do
    printf '%s' "$TXT" | grep -qF "$kw" && pass "开工全景含『$kw』" || flag "开工三单全景缺『$kw』一行——必须三类列全（已办/未办/待用户点）"
  done
  # 必须有状态标识
  if printf '%s' "$TXT" | grep -qE "已办|未办|待用户|待点|已完结|待.*审批|待.*确认"; then
    pass "开工全景含状态标识"
  else
    flag "开工三行缺状态标识（已办/未办/待用户点）——光列单据名不算全景"
  fi
elif [ "$MODE" = "wrapup" ]; then
  # 收尾闸：未完结状态卡
  # 情况A：整张卡没有任何具体未完结条目（航次号+状态词同行），且有明确"无未完结"声明，才放行
  # 注意：不能见到"无未完结项"字样就短路——一张卡里可能某类单据无未完结、另一类有未办条目。
  HAS_ITEM=$(printf '%s' "$TXT" | grep -E "[0-9]{3}B?.*(待|未办|未完结|审批|确认)|(待|未办).*[0-9]{3}B?" | wc -l | tr -d ' ')
  if [ "$HAS_ITEM" -eq 0 ] && printf '%s' "$TXT" | grep -qE "无未完结|全部已完结|无待办|均已完结"; then
    pass "收尾明示『无未完结』且无任何具体未完结条目"
  else
    # 情况B：有具体未完结条目——必须带航次号、时间字段
    HAS_HC=$(printf '%s' "$TXT" | grep -oE "[0-9]{3}B?" | wc -l | tr -d ' ')
    if [ "$HAS_HC" -ge 1 ]; then pass "未完结卡含航次号"; else flag "未完结状态卡缺航次号（如 224B/224）"; fi
    # 航次计划行必须带预离时间
    if printf '%s' "$TXT" | grep -qE "航次计划"; then
      if printf '%s' "$TXT" | grep -qE "预离|预计离泊|预计离泊时间|预离时间"; then
        pass "航次计划行带『预离时间』"
      else
        flag "未完结卡提到航次计划却没带『预计离泊时间』——用户要求航次计划必带预离"
      fi
      if printf '%s' "$TXT" | grep -qE "[0-9]{1,2}:[0-9]{2}"; then
        pass "航次计划行含具体时刻 HH:MM"
      else
        flag "未完结卡缺具体时刻（HH:MM）——预离时间不能只写『明天』"
      fi
    fi
    # 航次会议行必须带会议结束时间
    if printf '%s' "$TXT" | grep -qE "航次会议"; then
      if printf '%s' "$TXT" | grep -qE "会议结束|结束时间|结束[0-9]|会议起.*结束|结束[[:space:]]*[0-9]{1,2}:[0-9]{2}"; then
        pass "航次会议行带『会议结束时间』"
      else
        flag "未完结卡提到航次会议却没带『会议结束时间』——用户要求航次会议必带结束时刻"
      fi
    fi
    # ★实读边界（2026-12-23 船长定，总纲§7.5第44条）：非办单任务（未登录平台）不要求实读，
    #   须标明「非实读」，状态沿用上次办单已知结论 → 豁免下方"必须真读平台"类占位判据；
    #   清单制式/三类单据/两时间/自查不适用项数仍照常强制。
    if printf '%s' "$TXT" | grep -q '非实读'; then
      pass "已标『非实读』（非办单任务·未登录平台）——豁免本轮实读要求，沿用上次办单已知状态（清单制式照常强制）"
    else
      # ★禁猜测占位符（2026-12-21）：状态卡出现"未定/本次未办/未办会议"等占位措辞
      # = 没真读平台就下结论，必须真读对应列表据实改写（会议结束=jlsj、确认栏=chj_optime_2）
      # 只扫『未完结状态卡』标题之后的部分——正文整改描述会引用这些词，不能误拦
      CARD_TXT=$(printf '%s\n' "$TXT" | sed -n '/未完结状态卡/,$p')
      if printf '%s' "$CARD_TXT" | grep -qE "未定|本次未办|未办会议|未读|猜测|推断"; then
        flag "未完结状态卡出现『未定/本次未办/未办会议』占位措辞——禁凭本次操作推断已办/未办，必须真读平台对应列表据实改写（会议结束=jlsj、确认栏=chj_optime_2、自查须真读列表项数）；若本轮为非办单任务未登录平台，请在清单处标明『非实读』豁免"
      else
        pass "状态卡无猜测占位符"
      fi
    fi

    # ★清单制式校验（2026-12-22 用户"看看你写的什么狗屁东西／搞这么多文字是存心给我添堵吗"
    # 追问后定，硬规矩，与 review_guard.py 的 [清单制式] 判据同源、两道门一起管）：
    #   ① 三单全景待办块内一类单据只许一行
    #   ② 清单行单行硬上限 60 字
    #   ③ 清单行禁夹带取证细节（来源列表名/操作列/统计口径/逐项列举/他人账号视角/历史噪音）
    # 坑实例：上一份复盘把三个航次三类单据揉成三大段散文，单段近 300 字、全篇超 900 字，
    #         船长要的是一眼能扫的待办驱动表，不是取证报告。
    echo "--- 清单制式校验 ---"
    # 切两块：全景块（标题→未完结状态卡）与状态卡块（未完结状态卡→文末）
    PANO=$(printf '%s\n' "$TXT" | sed -n '/三单全景待办/,/未完结状态卡/p')
    CARD2=$(printf '%s\n' "$TXT" | sed -n '/未完结状态卡/,$p')
    [ -z "$PANO" ] && PANO=$(printf '%s\n' "$TXT" | sed -n '/三单全景待办/,$p')
    [ -z "$CARD2" ] && CARD2=""
    # 内容行：去掉空行、标题行、围栏
    _rows() { printf '%s\n' "$1" | grep -v '^[[:space:]]*$' | grep -v '^```' \
        | grep -v '三单全景待办（' | grep -v '^未完结状态卡' | grep -v '^#'; }
    PANO_ROWS=$(_rows "$PANO")
    CARD_ROWS=$(_rows "$CARD2")
    ALL_ROWS=$(printf '%s\n%s\n' "$PANO_ROWS" "$CARD_ROWS")
    # ① 一类单据只许一行（仅全景块）
    for doc in "航次会议" "航次计划" "开航前自查"; do
      cnt=$(printf '%s\n' "$PANO_ROWS" | grep -c "$doc")
      if [ "$cnt" -gt 1 ]; then
        flag "三单全景待办里『$doc』出现 $cnt 行——一类单据只许一行；跨航次未完结项请归『未完结状态卡』逐条列"
      else
        pass "三单全景待办『$doc』一行"
      fi
    done
    # ② 单行 60 字上限（两块都管）
    # 注意：awk 的 length() 在多数实现下按字节计，中文会算成 3 倍 → 必须用字符数。
    # 用 python3 按 Unicode 字符数统计，locale 不受 LC_ALL 影响。
    OVERLONG=$(printf '%s\n' "$ALL_ROWS" | python3 -c '
import sys
LIMIT = 60
bad = []
for ln in sys.stdin.read().split("\n"):
    s = ln.strip()
    if not s:
        continue
    n = len(s)
    if n > LIMIT:
        bad.append("%d字:%s" % (n, s[:50]))
print(" | ".join(bad))
')
    if [ -n "$OVERLONG" ]; then
      flag "清单行超 60 字上限——待办清单是给船长一眼看的驱动表，一行一句、只写『状态＋时间』，取证细节一律不进清单。超限行：$(printf '%s' "$OVERLONG" | python3 -c 'import sys; print(sys.stdin.read().strip()[:300])')"
    else
      pass "清单各行均 ≤60 字"
    fi
    # ③ 取证细节词表
    EVID="来源|操作列|radio|真读|回读|逐项|统计口径|CBHYJLList|khqzclist|CBHCJHList|CBHCZLList|确认 回退|回退 终止|终止 查看|及更早|视图|通用 4|散货船 10|空载返程不适用"
    EVIDHIT=$(printf '%s\n' "$ALL_ROWS" | grep -nE "$EVID" | grep -vE "航次计划.*(已完结|已完成)" || true)
    if [ -n "$EVIDHIT" ]; then
      flag "清单行夹带取证细节（来源列表名/操作列/统计口径/逐项列举/他人账号视角/历史噪音）——属取证过程，不属待办清单，请删。命中行：$(printf '%s' "$EVIDHIT" | python3 -c 'import sys; print(sys.stdin.read().strip()[:300])')"
    else
      pass "清单行无取证细节"
    fi
  fi

elif [ "$MODE" = "heban" ]; then
  # 合办闸：检查"办完一张就收尾"时，同航次另一张该合办的单是否漏掉。
  # 判据：草稿里若有"计划已发起/已办"但同为返程 B 号的自查却标"未办"或压根没出现 → FAIL。
  echo "（合办闸：返程 计划+自查 必须合办；去程 计划+自查+会议 必须合办）"
  PLAN_DONE=$(printf '%s' "$TXT" | grep -cE "航次计划.{0,30}(发起|已办|进行中|待.*审批|已完成)|(发起|已办).{0,30}航次计划")
  SELF_MENTION=$(printf '%s' "$TXT" | grep -cE "开航前自查|自查")
  SELF_TODO=$(printf '%s' "$TXT" | grep -E "自查" | grep -cE "未办|未做|待办|未执行")
  REASON=$(printf '%s' "$TXT" | grep -cE "用户点名|用户未点|不合办|红线停手|按口径跳过|返程会议.*跳过|已一并办|已合办")
  if [ "$PLAN_DONE" -ge 1 ] && [ "$SELF_TODO" -ge 1 ] && [ "$REASON" -eq 0 ]; then
    flag "计划已办但自查标『未办』且无正当理由——返程/去程均须直接合办自查，不得办完计划就收工"
  elif [ "$PLAN_DONE" -ge 1 ] && [ "$SELF_MENTION" -eq 0 ] && [ "$REASON" -eq 0 ]; then
    flag "计划已办但收尾报告压根没提自查——合办自查被漏掉，必须补办或写明理由"
  else
    pass "合办闸：无漏办（计划/自查状态一致或有正当理由）"
  fi
fi

echo "=============================="
if [ "$fail" -eq 0 ]; then
  echo "✅ 三单全景闸门通过"
else
  echo "🚫 FAIL：必须补齐对应环节，再跑本脚本通过"
fi
exit $fail
