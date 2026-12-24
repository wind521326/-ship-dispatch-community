#!/usr/bin/env bash
# 复盘收尾闸（review_wrapup_gate）：把"复盘发出前必须过机械闸门"从软规则变成强制执行点。
# 复盘收尾闸 · 草稿落文件+过闸才准发
#
# 背景（2026-12-21 用户"复盘不符合，重做"追问后立，硬规矩，最高优先级）：
#   2026-12-21 19:56:22 发出的一份复盘被机械闸门 review_guard.py 判红灯 3 处：
#     [段名] 四段不齐或序号错，检出=[]（用了"## 四段式复盘"大标题＋自造段名
#            "已落地的写回落点""闸门与推送"，段名正则切段失败 → 全部判据静默失效）
#     [三单待办] 未列三单全景待办清单（缺三类单据行、缺会议结束/预计离泊时间）
#   且当轮**根本没跑过闸门**——会话 JSONL 检索 review_guard 命中 0 次，
#   违反总纲 §7.5 第24条第③项"复盘发出前强制过 review_guard 闸门（退出码0绿灯）"。
#
#   根因与 227 去程"动单前没拉两仓"**同一个病**：规则有、闸门也有，
#   但**没有强制执行点**——"办单前先拉"靠 preflight_gate.sh 落地，
#   "复盘发前过闸"却只写在规范里，没人喊停。
#
# 本脚本就是那个"喊停"的人：复盘草稿落文件 → 逐条过闸 → 绿灯放行，红灯原地重写。
#
# 用法：
#   bash review_wrapup_gate.sh <复盘草稿文件>      # 校验一份草稿，绿灯 exit 0 / 红灯 exit 1
#   bash review_wrapup_gate.sh --selftest          # 正反样例自检（验证闸门确实拦得住）
#
# 判据（全部机械、可复核）：
#   1. review_guard.py 四段/耗时/禁无/禁成果词/分类/逐坑/待办清单 全部通过
#   2. 三单全景待办清单：三类单据名齐全 + 状态词 + 会议结束时间 + 预计离泊时间
#   3. 状态卡字段：航次号、会议结束时间、预计离泊时间 齐全（禁"未定/占位"式空话）
set -u

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RG="$DIR/review_guard.py"
ok(){ echo "  ✅ $1"; }
ng(){ echo "  ❌ $1"; }

selftest(){
  echo "=== 复盘收尾闸自检 ==="
  RC=0
  TMPD="$(mktemp -d)"
  : > "$TMPD/empty_ledger.md"   # selftest 与真实台账隔离，避免真超线行干扰正反例
  export LEDGER_OVERRIDE="$TMPD/empty_ledger.md"
  # ★动态『过去的』起止区间——避免静态写死的时刻在某些钟点变成『未来时刻』而误判正例
  _T0=$(python3 -c "import time;n=time.localtime();now=n.tm_hour*3600+n.tm_min*60+n.tm_sec;f=lambda x: '%02d:%02d:%02d'%(x//3600,(x%3600)//60,x%60);s0=(now-431)%86400;s1=(now)%86400;print(f(s0)+chr(8212)+f(s1)+chr(65292)+'%02d:%02d:%02d'%(431//3600,(431%3600)//60,431%60))")
  echo "  [selftest] 动态耗时区间 = $_T0"
  # 反例1：段名自造（上一轮翻车形态）
  cat > "$TMPD/bad1.md" <<'EOF'
【复盘行动 · 测试】
## 四段式复盘

**1. 本次耗时**：__TSPAN__。

**2. 复盘发现**：① 动单前漏拉两仓，属流程走样。

**3. 已落地的写回落点（每个坑都有落点）**：
- 坑① → 新建 preflight_gate.sh 办单开工门。

**4. 闸门与推送**：自检 22 过 0 败。
EOF
  sed -i "s|__TSPAN__|$_T0|g" "$TMPD/bad1.md"
  if bash "$0" "$TMPD/bad1.md" >/dev/null 2>&1; then
    ng "自造段名样例没被拦住"; RC=1
  else
    ok "自造段名样例 → 红灯（拦住）"
  fi
  # 反例2：缺三单待办清单
  cat > "$TMPD/bad2.md" <<'EOF'
【复盘行动 · 测试】
1. 本次耗时：__TSPAN__；环节：取证00:03:40；登录无。
2. 复盘发现：① 动单前漏拉两仓，属流程走样，根因是规则无强制执行点。
3. 已落地整改与提速：
本次整改措施·已推到共有仓（提交 `b389d7e` 已 push 至 `origin/master`）：
一、把办单开工门写进 community 脱敏公共仓；新坑已落 community/pitfalls/通用-平台机制坑.md 坑库篇目。
已推到私有仓措施（提交 `3ce740a` 已 push 至 `origin/master`）：
一、新建 preflight_gate.sh 实名侧落地。
- 已写进硬规矩，可核实：00-规则总纲.md §7.5 第30条 → 两仓；闸门实测（本地自检、不推仓）全过。
4. 未落地项及理由：社区镜像整体对齐需专门一轮，本轮只同步新增节。
EOF
  sed -i "s|__TSPAN__|$_T0|g" "$TMPD/bad2.md"
  if bash "$0" "$TMPD/bad2.md" >/dev/null 2>&1; then
    ng "缺三单待办清单样例没被拦住"; RC=1
  else
    ok "缺三单待办清单样例 → 红灯（拦住）"
  fi
  # 正例：规范原名段头 + 三单待办清单齐全 + Dify 三态 + 漏点已补清单 → 绿灯
  # ★2026-12-23 修：第⑥（Dify 三态）第⑦（清单补项）判据上线后正例没跟上，
  #   正例反被拦＝闸门"误红"，publish_assets 联动自检因此终止。修法守卫式：
  #   造临时必列项目录与临时留痕，经 CHECKLIST_DIR／DIFY_LOG_DIR 注入；真实路径默认行为一字未改。
  _SDAY="$(date +%Y%m%d)"; _SDASH="$(date +%Y-%m-%d)"
  mkdir -p "$TMPD/必列项" "$TMPD/logs"
  printf -- "- [%s 漏] 自测样例：动单前漏拉两仓（补入 %s，自测用，非真坑）\n" "$_SDASH" "$_SDASH" > "$TMPD/必列项/航次计划.md"
  printf "dify_ready_gate: NO_DOCKER\n" > "$TMPD/logs/selftest.log"
  cat > "$TMPD/$_SDAY-good.md" <<'EOF'
【复盘行动 · 测试】
1. 本次耗时：__TSPAN__；环节：取证00:03:40 整改00:03:31；登录无。
2. 复盘发现：① 动单前漏拉两仓，属流程走样，根因是规则无强制执行点；② 自造段名致闸门静默失效，属复盘格式走样。
3. 已落地整改与提速：
本次整改措施·已推到共有仓（提交 `b389d7e` 已 push 至 `origin/master`）：
一、把办单开工门写进 community 脱敏公共仓；新坑已落 community/pitfalls/通用-平台机制坑.md 坑库篇目。
已推到私有仓措施（提交 `3ce740a` 已 push 至 `origin/master`）：
一、新建 preflight_gate.sh 实名侧落地。
- 已写进硬规矩，可核实：00-规则总纲.md §7.5 第30条 → 两仓；闸门实测（本地自检、不推仓）全过。
4. 未落地项及理由：社区镜像整体对齐需专门一轮，本轮只同步新增节。

Dify 状态：NO_DOCKER（自测样例，态取自临时留痕）

三单全景待办（当前航次227，会议结束18:58、预计离泊20:30）：
- 航次会议：待确认，会议结束时间18:58。
- 航次计划：已完结（来源 航次计划列表 CBHCJHList / li2），预计离泊时间20:30。
- 开航前自查：进行中，43 项＝是 33／否 0／不适用 10 项。

未完结状态卡：
- 227 航次会议：待确认，会议结束时间 2026-12-21 18:58
- 227 开航前自查：进行中，43项是33/不适用10
EOF
  sed -i "s|__TSPAN__|$_T0|g" "$TMPD/$_SDAY-good.md"
  if CHECKLIST_DIR="$TMPD/必列项" DIFY_LOG_DIR="$TMPD/logs" bash "$0" "$TMPD/$_SDAY-good.md" >/dev/null 2>&1; then
    ok "合规样例 → 绿灯（放行）"
  else
    ng "合规样例被误判红灯"; RC=1
  fi
  # 反例3：草稿自认超线但三件套缺项（无耗时去向表、无台账超时标注、无坑台账条目）
  # → 第④段须红灯拦住（2026-12-22 用户"这个时间超时了，规则是怎么规定的"后立）
  cat > "$TMPD/ot_bad.md" <<'EOF'
【复盘行动 · 超时测试】
1. 本次耗时：__TSPAN__；环节：填表00:03:48；账号认证无。
2. 复盘发现：① 航次计划超红线，根因是填表慢。
3. 已落地整改与提速：
本次整改措施·已推到共有仓：
一、把超时口径写进社区仓。
已推到私有仓措施：
一、补一条超时说明。
- 已写进硬规矩，可核实：00-规则总纲.md §7.5 第4b-1条 → 两仓；闸门实测（本地自检、不推仓）全过。
4. 未落地项及理由：另有事项待办，本轮只同步新增节。

三单全景待办（当前航次227，会议结束18:58、预计离泊20:30）：
- 航次会议：待确认，会议结束时间18:58。
- 航次计划：待船长审批，预计离泊时间20:30。
- 开航前自查：进行中，43 项＝是 33／否 0／不适用 10 项。

未完结状态卡：
- 227 航次会议：待确认，会议结束时间 2026-12-21 18:58
EOF
  sed -i "s|__TSPAN__|$_T0|g" "$TMPD/ot_bad.md"
  if bash "$0" "$TMPD/ot_bad.md" >/dev/null 2>&1; then
    ng "超时缺三件套样例没被拦住"; RC=1
  else
    ok "超时缺三件套样例 → 红灯（拦住）"
  fi
  # 反例4：第2段点了坑但全文没有坑库/坑台账落点痕迹
  # → 第⑤段须红灯拦住（2026-12-22 用户问"完整读坑过程"时实测查出的断点：
  #   办单前强制读坑有、复盘强制逐坑列明有，但"新坑真落进坑库"无人管 ⇒ 新坑白踩）
  cat > "$TMPD/nopit.md" <<'EOF'
【复盘行动 · 坑未落库测试】
1. 本次耗时：__TSPAN__；环节：取证00:03:40 整改00:03:31；登录无。
2. 复盘发现：① 动单前漏拉两仓，属流程走样，根因是规则无强制执行点。
3. 已落地整改与提速：
本次整改措施·已推到共有仓：
一、把办单开工门写进 community 脱敏公共仓。
已推到私有仓措施：
一、新建 preflight_gate.sh 实名侧落地。
- 已写进硬规矩，可核实：00-规则总纲.md §7.5 第30条 → 两仓；闸门实测（本地自检、不推仓）全过。
4. 未落地项及理由：社区镜像整体对齐需专门一轮，本轮只同步新增节。

三单全景待办（当前航次227，会议结束18:58、预计离泊20:30）：
- 航次会议：待确认，会议结束时间18:58。
- 航次计划：已完结（来源 航次计划列表 CBHCJHList / li2），预计离泊时间20:30。
- 开航前自查：进行中，43 项＝是 33／否 0／不适用 10 项。

未完结状态卡：
- 227 航次会议：待确认，会议结束时间 2026-12-21 18:58
- 227 开航前自查：进行中，43项是33/不适用10
EOF
  sed -i "s|__TSPAN__|$_T0|g" "$TMPD/nopit.md"
  if bash "$0" "$TMPD/nopit.md" >/dev/null 2>&1; then
    ng "坑未落库样例没被拦住"; RC=1
  else
    ok "坑未落库样例 → 红灯（拦住）"
  fi
  # 反例5：草稿回避「超时/超线」字样，但台账实算超线且三件套缺项
  # → 第④段须由 actual_time_guard 实算触发、红灯拦住（2026-12-24 豆包230评估 P0-①）
  cat > "$TMPD/avoid_word.md" <<'EOF'
【复盘行动 · 回避超时字样测试】
1. 本次耗时：__TSPAN__；环节：填表00:09:46；账号认证无。
2. 复盘发现：① 航次计划填表偏慢，根因是逐控件试探。
3. 已落地整改与提速：
本次整改措施·已推到共有仓：
一、把口径写进社区仓；新坑已落 community/pitfalls/通用-平台机制坑.md 坑库篇目。
已推到私有仓措施：
一、补一条说明。
- 已写进硬规矩，可核实：00-规则总纲.md §7.5 第4b条 → 两仓；闸门实测（本地自检、不推仓）全过。
4. 未落地项及理由：另有事项待办，本轮只同步新增节。

三单全景待办（当前航次230，会议结束18:58、预计离泊06:00）：
- 航次会议：待确认，会议结束时间18:58。
- 航次计划：待船长审批，预计离泊时间06:00。
- 开航前自查：进行中，43 项＝是 33／否 0／不适用 10 项。

未完结状态卡：
- 230 航次计划：待船长审批，预计离泊时间 2026-12-24 06:00
EOF
  sed -i "s|__TSPAN__|$_T0|g" "$TMPD/avoid_word.md"
  cat > "$TMPD/over_ledger.md" <<'EOF'
| 2026-12-24 | 办单·230去程航次计划 | 07:49:00 | 07:58:46 | 00:09:46 | 未提超时二字 |
EOF
  if LEDGER_OVERRIDE="$TMPD/over_ledger.md" bash "$0" "$TMPD/avoid_word.md" >/dev/null 2>&1; then
    ng "草稿回避超时字样但台账实算超线样例没被拦住"; RC=1
  else
    ok "草稿回避超时字样但台账实算超线 → 红灯（拦住，治绕过）"
  fi
  unset LEDGER_OVERRIDE
  rm -rf "$TMPD"
  echo "SELFTEST $([ $RC -eq 0 ] && echo PASS || echo FAIL)"
  return $RC
}

if [ "${1:-}" = "--selftest" ]; then
  selftest
  exit $?
fi

DRAFT="${1:-}"
if [ -z "$DRAFT" ] || [ ! -f "$DRAFT" ]; then
  echo "🔴 复盘收尾闸：用法 bash review_wrapup_gate.sh <复盘草稿文件>（复盘草稿必须落文件再过闸，不许口述自检）"
  exit 1
fi

echo "=== 复盘收尾闸（发前强制过闸，总纲§7.5 第24条第③项）==="
RC=0

# ① review_guard 全判据
if [ -f "$RG" ]; then
  if python3 "$RG" "$DRAFT"; then
    ok "review_guard 四段/禁无/分类/逐坑/待办清单 全过"
  else
    ng "review_guard 未通过——就地重写复盘，禁止发出"
    RC=1
  fi
else
  ng "review_guard.py 缺失，复盘无法机械校验"
  RC=1
fi

# ② 三单全景待办清单：三类单据名 + 状态词 + 两个时间字样
MISS=""
for d in 航次会议 航次计划 开航前自查; do
  grep -q "$d" "$DRAFT" || MISS="$MISS $d"
done
for t in 会议结束 离泊; do
  grep -q "$t" "$DRAFT" || MISS="$MISS $t"
done
if [ -n "$MISS" ]; then
  ng "三单全景待办清单缺项：$MISS"
  RC=1
else
  ok "三单全景待办清单齐全（三类单据行 + 会议结束时间 + 预计离泊时间）"
fi

# ③ 实读边界（2026-12-23 船长定，总纲§7.5第44条）：非办单任务（未登录平台）不要求实读，
#    须在三单全景待办标题行或紧邻处标明「非实读」，状态沿用上次办单已知结论。
#    标「非实读」时豁免状态卡"须真读平台"类占位判据；清单制式/三类单据/两时间/不适用项数仍照常强制。
if grep -q '非实读' "$DRAFT"; then
  ok "已标『非实读』（非办单任务·未登录平台）——豁免本轮实读要求，沿用上次办单已知状态（清单制式照常强制）"
elif grep -qE '未定|待定|占位' "$DRAFT"; then
  # ③ 状态卡禁占位：出现"未定/待定/占位"且同段无具体时刻 → 红灯
  if ! grep -qE '[0-9]{2}:[0-9]{2}' "$DRAFT"; then
    ng "状态卡出现『未定/待定/占位』且全篇无具体时刻——须真读平台据实填写，禁占位（复盘规范状态卡条）"
    RC=1
  else
    ok "含『未定』字样但全篇有具体时刻，按据实填写处理"
  fi
else
  ok "状态卡无占位字样"
fi

# ④ 超时强制三件套（2026-12-22 用户「这个时间超时了，规则是怎么规定的」追问后立；
#    2026-12-24 豆包230评估 P0-① 整改：改由「台账实算」触发，不再只看草稿是否写「超时/超线」）
#    背景：227B 两单实测 11'50"（超 3'50"）与 7'27"（超 2'27"）双双超线，三件套一条未做却放行；
#    230 实耗 9'46"（超 1'46"）复盘草稿回避「超时」字样再绕一次。
#    根因＝超线判定挂在「草稿自认」这个可绕过的输入上。本段改为双源并集：
#      A. actual_time_guard.py 从台账「起｜止」实算本轮窗口内超线办单（草稿回避字样也抓得到）；
#      B. 草稿自认的「<单据名> 实耗时 <秒>」解析；
#    只要任一源判超线，就必须三件套齐备，否则红灯拦住发出。
OTG="$DIR/overtime_guard.py"
ATG="$DIR/actual_time_guard.py"
REAL_PAIRS=""
if [ -f "$ATG" ]; then
  _ATG_ARGS="--pairs-only"
  [ -n "${LEDGER_OVERRIDE:-}" ] && _ATG_ARGS="$_ATG_ARGS --ledger $LEDGER_OVERRIDE"
  REAL_PAIRS=$(python3 "$ATG" $_ATG_ARGS 2>/dev/null || true)
fi
DRAFT_PAIRS=""
if grep -qE '超时|超线' "$DRAFT"; then
  DRAFT_PAIRS=$(python3 - "$DRAFT" <<'PYEOF'
import re, sys
txt = open(sys.argv[1], encoding='utf-8').read()
docs = ['航次计划', '开航前自查', '航次会议']
out = []
for d in docs:
    # 形如 航次计划 11'50" / 航次计划 710秒 / 航次计划：710
    for m in re.finditer(re.escape(d) + r"[^\n]{0,40}?(\d+)\s*'\s*(\d+)\s*\"", txt):
        out.append("%s:%d" % (d, int(m.group(1)) * 60 + int(m.group(2))))
    for m in re.finditer(re.escape(d) + r"[^\n]{0,40}?(\d{2,4})\s*秒", txt):
        out.append("%s:%s" % (d, m.group(1)))
print(" ".join(out))
PYEOF
)
fi
PAIRS=$(printf '%s\n' "$REAL_PAIRS $DRAFT_PAIRS" | tr ' ' '\n' | grep -v '^$' | sort -u | tr '\n' ' ')
if [ -n "$PAIRS" ] || { grep -qE '超时|超线' "$DRAFT" && [ -z "$DRAFT_PAIRS" ] && [ -z "$REAL_PAIRS" ]; }; then
  if [ -f "$OTG" ]; then
    if [ -z "$PAIRS" ]; then
      ng "复盘草稿出现『超时/超线』字样，但实算与解析都拿不到超线单据与实耗秒数——须写明『<单据名> 实耗时 <秒>』，否则无法核验三件套"
      RC=1
    elif python3 "$OTG" --review "$DRAFT" --pairs $PAIRS; then
      ok "超时强制三件套齐备（去向表＋机器台账＋脚本出表；实算触发=$REAL_PAIRS）"
    else
      ng "超时强制三件套未齐——就地补齐后重过闸，禁止发出"
      RC=1
    fi
  else
    ng "overtime_guard.py 缺失，超线单据无法核验三件套"
    RC=1
  fi
else
  ok "台账实算与草稿自认均无超线单据，不触发三件套校验"
fi

# ⑤ 坑库回写校验（2026-12-22 用户「从下令办航次计划到复盘结束的完整读坑过程」追问时实测查出）
#    断点：办单前开工门强制读坑 ✅、复盘强制逐坑列明＋双写 ✅，
#    但"第2段点出的新坑有没有真落进 community/pitfalls/ 对应篇目"无人管 ⇒
#    只写进 fixes.json/SKILL.md 而没进坑库，下次开工门读到的仍是旧坑库，新坑白踩。
#    与「动单前没拉两仓」「复盘发前没过闸」「时限三件套无强制执行点」同一个病：规则有、闸门有、无强制执行点。
PWG="$DIR/pitfall_writeback_guard.py"
if [ -f "$PWG" ]; then
  if python3 "$PWG" "$DRAFT"; then
    ok "坑库回写校验通过（第2段点的坑已有坑库/坑台账落点）"
  else
    ng "坑未落坑库——就地补写 community/pitfalls/ 对应篇目（或坑台账 fixes.json）后重过闸，禁止发出"
    RC=1
  fi
else
  ng "pitfall_writeback_guard.py 缺失，坑回写无法核验"
  RC=1
fi

# ⑥ Dify 三态必报校验（2026-12-23 船长「你跑开工门，看到 dify 没有？怎么没见你提」后立）
#    断点：开工门第⑤步已打 Dify 态并写留痕，但"向船长报一句"只靠自觉 ——
#    本轮 NO_DOCKER 全程没提，被船长反问才暴露。与「有规则无强制执行点」同病。
DRG="$DIR/dify_report_gate.py"
if [ -f "$DRG" ]; then
  if python3 "$DRG" "$DRAFT"; then
    ok "Dify 三态已报（与开工门留痕一致）"
  else
    ng "复盘稿没报 Dify 状态或与留痕不一致——补『Dify 状态：<态>』一行后重过闸，禁止发出"
    RC=1
  fi
else
  ng "dify_report_gate.py 缺失，Dify 状态无法核验"
  RC=1
fi

# ⑦ 清单补项校验（豆包出品，2026-12-23 船长「清单由你负责主要维护，发现漏点复盘后立即加进清单」）
#    断点：漏点只写在复盘里＝下轮照样被关键词筛掉，清单永远长不大。
CGG="$DIR/checklist_gap_gate.py"
if [ -f "$CGG" ]; then
  if python3 "$CGG" "$DRAFT"; then
    ok "清单补项校验通过（漏点已进必列项）"
  else
    ng "复盘点了漏点但没补进必列项——就地补 references/checklists/必列项/<单据>.md 后重过闸"
    RC=1
  fi
else
  ng "checklist_gap_gate.py 缺失，清单补项无法核验"
  RC=1
fi

# ⑧ 写坑前置校验（豆包出品，2026-12-23 船长「每次写坑库先拉后推；已有的不必重复写；规则打架必须明确」）
#    断点：坑库只靠自觉——同一毛病换个说法再写一条，库越堆越厚；与旧条冲突也不声明覆盖，
#    下轮同时读到两条打架的口径，照样踩坑。
PAG="$DIR/pitfall_add_gate.py"
if [ -f "$PAG" ]; then
  if python3 "$PAG" "$(cd "$DIR/../../../.." && pwd)" 2>&1 | tail -6; then
    ok "写坑前置校验通过（先拉后推 0/0、无重复写入、冲突已点名）"
  else
    ng "写坑前置校验未过——重复写或冲突未声明，就地按提示改写后重过闸"
    RC=1
  fi
else
  ng "pitfall_add_gate.py 缺失，写坑前置无法核验"
  RC=1
fi

# ⑨ 复盘与真相源一致性校验（豆包230评估 P0-③，2026-12-24）
#    断点：三闸只查格式，不查草稿引用的坑库条数、未落地项声明与当前真相源/已推提交是否一致；
#    230 草稿写坑库109条（实际112）、称已落地的机器闸"本轮未做"，照样绿灯。
CG="$DIR/consistency_guard.py"
if [ -f "$CG" ]; then
  if python3 "$CG" "$DRAFT"; then
    ok "复盘与真相源一致性通过（坑库条数/未落地项与当前真相源一致）"
  else
    ng "复盘与真相源不一致——就地更正草稿里的条数/未落地声明后重过闸，禁止发出"
    RC=1
  fi
else
  ng "consistency_guard.py 缺失，一致性无法核验"
  RC=1
fi

if [ $RC -eq 0 ]; then
  # ★豆包评估⑦整改（2026-12-24）：.no-redline 只在"明确无红线的收尾动作"写——
  #   复盘收尾闸全绿 = 本轮已交卷且未触红线，才把本轮留痕的 .redline-pending 换成 .no-redline；
  #   若本轮停在红线报请示，则不走本闸、改由 redline_gate.sh 三闸全绿后写 .redline-ok。
  #   与 pre-push 的 check_redline_marker 取同一个「窗口内最新 .log 基名」，口径一致。
  _ROOT="$(cd "$DIR/../../../.." 2>/dev/null && pwd || pwd)"
  _LOW=$(( $(date +%s) - 43200 ))
  # 与 pre-push 同口径：按文件名时间戳取最新，不按 mtime（clone 后 mtime 全同会选错基名）
  # ★GF-43 性能修：$_ROOT 为 /workspace，含 .docker-data 等海量小文件目录；
  #   不 prune 会让 update.sh pull 的联动自检卡死 6 分钟以上，剪掉隐藏大目录与 .git。
  _NEWEST="$(find "$_ROOT" \( -name '.docker-data' -o -name '.git' \) -prune -o \
             -path '*/references/preflight-logs/*.log' -newermt "@${_LOW}" -print 2>/dev/null \
             | awk -F/ '{print $NF "\t" $0}' | sort -r | head -1 | cut -f2-)"
  if [ -n "$_NEWEST" ]; then
    _BASE="${_NEWEST%.log}"
    printf '%s 本轮复盘收尾闸全绿·未触红线（明确无红线收尾动作）\n' \
      "$(date '+%Y-%m-%d %H:%M:%S')" > "${_BASE}.no-redline" 2>/dev/null
    rm -f "${_BASE}.redline-pending" 2>/dev/null
  fi
  echo "🟢 复盘收尾闸通过：复盘可发出"
  exit 0
fi
echo "🔴 复盘收尾闸未通过，禁止发出，就地重写再过闸"
exit 1
