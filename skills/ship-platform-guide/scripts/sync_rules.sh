#!/bin/bash
# 真相源同步脚本 —— 改规则只改"真相源"，跑本脚本联动其余副本 + 漂移检测 + 自检。
#
# 设计原则（2026-12-13 用户质疑"改一条规矩为何手动动 6、7 处"后立）：
#   唯一真相源 = 实名规则包 /workspace/{{船名}}规则包/ 下的：
#     · 00-规则总纲.md（所有规则条款的唯一出处）
#     · skills/*/SKILL.md（技能细则）
#     · 用户级启动记忆 /root/.codebuddy/CODEBUDDY.md 与 rules/ship-dispatch-core.md
#   其余都是"派生副本"，本脚本负责联动或检测，禁止再人肉逐个复制。
#
# 三类副本的处理：
#   A. 启动记忆 4 处（内容应完全相同）→ 自动同步：以用户级为真源，覆盖其余 3 处。
#   B. 技能 9 个 → 已是软链指向实名包，自动生效；本脚本只校验软链不断。
#   C. 脱敏通用包 → 存在大量人工语义改写，不能机械生成；本脚本做"漂移检测"，
#      列出实名包改了而脱敏包没跟上的文件，提示人工同步对应段落（不自动覆盖）。
#
# 用法：改完真相源后跑 `bash sync_rules.sh`，看输出：
#   - A 类自动同步结果
#   - C 类漂移清单（有则人工处理脱敏包）
#   - 末尾自检绿/红

set -u
source "$(dirname "${BASH_SOURCE[0]}")/lib_path.sh"
TRUTH="$(resolve_pkg_root)"
# ★P0-①（2026-12-24 全部整改轮）：resolve_pkg_root 在私有仓返回「<仓根>/<船名>」
#   （如 /workspace/{{船名}}规则包），并非 git 仓根。而 [A0] 的 git -C 需要用仓根、
#   [A/A2] 的模板实际就在 "$TRUTH/启动记忆"。旧版误拼 "$TRUTH/{{船名}}/启动记忆" 造出嵌套空目录，
#   真模板从未参与并集 ⇒ 模板独有句（GF-26「非越红线的事，不用停下问」）被抹、[A0] 真拉被跳过。
GITROOT="$(git -C "$TRUTH" rev-parse --show-toplevel 2>/dev/null || echo "$TRUTH")"
DESENS="/workspace/船舶办单技能通用包"
UCODE="/root/.codebuddy/CODEBUDDY.md"
URULE="/root/.codebuddy/rules/ship-dispatch-core.md"
PCODE="/workspace/CODEBUDDY.md"
PRULE="/workspace/.codebuddy/rules/ship-dispatch-core.md"
DIR="$(cd "$(dirname "$0")" && pwd)"

# ★豆包专线（2026-12-23 {{船长}}船长定）：「豆包的」专用路线，与其它 AI 助手并行、互不覆盖。
#   仅当本机是豆包沙箱（$HOME≠/root 且存在 ~/.doubao，判定集中在 doubao_route.sh detect）时，
#   把"启动记忆真源"改指 $HOME/.codebuddy；CodeBuddy/Cursor/Codex 等（$HOME=/root）完全不受影响，
#   仍走 /root 原口径。本段不改任何 /root 行为。
DBROUTE="$(cd "$(dirname "$0")" && pwd)/doubao_route.sh"
IS_DOUBAO=0
if [ -f "$DBROUTE" ] && bash "$DBROUTE" detect >/dev/null 2>&1; then
  IS_DOUBAO=1
  UCODE="$HOME/.codebuddy/CODEBUDDY.md"
  URULE="$HOME/.codebuddy/rules/ship-dispatch-core.md"
fi
pass=0; fail=0; warn=0
ok(){ echo "  ✅ $1"; pass=$((pass+1)); }
ng(){ echo "  ❌ $1"; fail=$((fail+1)); }
warn(){ echo "  ⚠️  $1"; warn=$((warn+1)); }

echo "=== 真相源同步（真相源=$TRUTH）==="

echo "[A0] 先拉远端最新（多账号共写防覆盖：2026-12-17 用户'2个账号不应该都是先拉后推吗'定，硬规矩）"
# 背景：两个账号都能改同一真相源。若不先 pull 就 commit+push，会用本地旧版覆盖另一端刚推的条款。
# 纪律：任何账号动真相源之前先 pull；拉取遇冲突必须人工解并集，绝不 --force 强推。
if [ -d "$GITROOT/.git" ]; then
  # 拉取前先确认工作区没有未提交的改动（有则先不拉，避免覆盖本地在途修改）
  dirty=$(git -C "$GITROOT" status --porcelain 2>/dev/null | wc -l)
  if [ "$dirty" -gt 0 ]; then
    warn "真相源工作区有 $dirty 项未提交改动，本次先不拉远端（避免混合两版），请先提交或 stash 后再同步"
  else
    if git -C "$GITROOT" pull --ff-only origin master >/tmp/pull_truth.log 2>&1; then
      ok "真相源已拉取远端最新（$(git -C "$GITROOT" rev-parse --short HEAD)）"
    else
      if grep -qiE 'conflict|diverging|non-fast-forward' /tmp/pull_truth.log 2>/dev/null; then
        ng "拉取遇冲突/分叉：必须人工解冲突取并集（严禁 --force 强推），详见 /tmp/pull_truth.log"
      else
        warn "拉取未成功（可能远端不可达），继续本地同步，详见 /tmp/pull_truth.log"
      fi
    fi
  fi
else
  warn "真相源非 git 仓库，跳过拉取"
fi

echo "[A] 启动记忆 4 处联动（按条款取并集·禁整份覆盖，2026-12-23 用户「先拉后推取并集」老规矩落到同步链）"
# 真源必须存在
[ -f "$UCODE" ] || { ng "用户级 CODEBUDDY.md 不存在，无真源可同步"; exit 1; }
[ -f "$URULE" ] || { ng "用户级 rules 不存在，无真源可同步"; exit 1; }
# 病根：原 cp -f 单向覆盖，多账号共写时旧版反向抹掉新条款（实例：一.68 被抹）。
# 正解：按 ## 条款取并集（memory_union.py），同键取正文更全者、不同键全保留，谁的新条款都不丢。
UNION="$TRUTH/skills/ship-platform-guide/scripts/memory_union.py"
TPL="$TRUTH/启动记忆"
mkdir -p "$TPL"
# ★P0-①（2026-12-24 全部整改轮）：**禁止在取并集前用真源 cp -f 覆盖仓内模板**。
#   病根复现：原第82/83行先 cp -f "$UCODE" "$TPL/CODEBUDDY.md"，把模板独有句
#   「非越红线的事，不用停下问」(GF-26) 抹掉，再取并集时该句已从输入消失、救不回，
#   导致 fix_guard [16] MISS（GF-18 反向抹除同类复发）。
#   正解：模板原文必须作为并集输入之一，取完并集再于 [A2] 回拷模板、传播真源。
[ -f "$PCODE" ] || cp -f "$UCODE" "$PCODE"
[ -f "$PRULE" ] || cp -f "$URULE" "$PRULE"
python3 "$UNION" --out "$UCODE" "$UCODE" "$PCODE" "$TPL/CODEBUDDY.md" >/dev/null && ok "CODEBUDDY.md：用户级∪项目级∪仓内模板 取并集"
python3 "$UNION" --out "$URULE" "$URULE" "$PRULE" "$TPL/ship-dispatch-core.md" >/dev/null && ok "rules：三处取并集"
# 反向抹除回归闸：并集结果不得丢失任一输入的独有条款（以 GF-26 边界句为哨兵）
grep -q '非越红线的事，不用停下问' "$UCODE" && ok "并集未反向抹除：真源含 GF-26 边界句" || ng "并集反向抹除：真源丢了 GF-26 边界句"
cp -f "$UCODE" "$PCODE" && ok "CODEBUDDY.md：并集结果 → 项目级"
cp -f "$URULE" "$PRULE" && ok "rules：并集结果 → 项目级"
# 同步后校验四处一致
diff -q "$UCODE" "$PCODE" >/dev/null && ok "CODEBUDDY.md 两处一致" || ng "CODEBUDDY.md 同步后仍不一致"
diff -q "$URULE" "$PRULE" >/dev/null && ok "rules 两处一致" || ng "rules 同步后仍不一致"

echo "[A2] 启动记忆随仓传播模板（2026-12-21 用户'每个伙伴自动实现备份'定，硬规矩；取并集不覆盖）"
# 根因：启动记忆原本是各沙箱本地孤立文件、不在任何 git 仓里，改了推仓也到不了伙伴大脑。
# 机制：把真源（已是并集）拷进 vault 仓内「启动记忆/」模板，随仓 pull 传播；伙伴开工跑 update.sh
#       pull 时由该脚本用模板与本地四处取并集——规矩自动进大脑，且旧版不抹新版。
cp -f "$UCODE" "$TPL/CODEBUDDY.md" && ok "仓内模板 CODEBUDDY.md 随并集真源更新（供伙伴 pull 同步）"
cp -f "$URULE" "$TPL/ship-dispatch-core.md" && ok "仓内模板 ship-dispatch-core.md 随并集真源更新"
grep -q '办完即备份' "$TPL/CODEBUDDY.md" && ok "仓内模板含办完即备份（伙伴 pull 后自动获得）" || ng "仓内模板缺办完即备份，传播断链"
grep -q '一.68' "$TPL/CODEBUDDY.md" && ok "仓内模板含一.68 Dify 开工自动建" || ng "仓内模板缺一.68，传播断链"

echo "[B] 技能软链校验（应自动生效，无需同步）"
# ★豆包专线：豆包沙箱查 $HOME/.codebuddy/skills；其它 AI 助手仍查 /root（原口径不动）
SKILLS_HOME="/root/.codebuddy/skills"
[ "$IS_DOUBAO" -eq 1 ] && SKILLS_HOME="$HOME/.codebuddy/skills"
n=0
for d in ship-platform-guide ship-voyage-plan ship-pre-departure-selfcheck ship-pre-voyage-meeting ship-nautical-knowledge ship-port-report ship-emergency-drill ship-monthly-maintenance ship-regulations; do
  [ -f "$SKILLS_HOME/$d/SKILL.md" ] && n=$((n+1))
done
[ "$n" -eq 9 ] && ok "9 个技能软链全部可达（改技能即自动生效）" || ng "仅 $n/9 技能可达，软链断裂需重建"

echo "[C] 脱敏通用包一键重生成（2026-12-13 起，不再人工翻译）"
# 脱敏包改由 gen_desens.py 从实名包机械生成：规则条款逐字保留、只替换敏感实体、
# 自带泄露扫描。改规则后跑本脚本即自动重生成，朋友拿到的规则永远和实名包同步。
echo "[C0] 脱敏包先拉远端（多账号共写防覆盖：另一端也可能推过脱敏包，先拉再生成再推，别用旧版覆盖）"
# 生成前先拉远端最新（多账号共写防覆盖：另一端也可能推过脱敏包，先拉再生成再推，别用旧版覆盖）
if [ -d "$DESENS/.git" ]; then
  ddirty=$(git -C "$DESENS" status --porcelain 2>/dev/null | wc -l)
  if [ "$ddirty" -gt 0 ]; then
    warn "脱敏包工作区有 $ddirty 项未提交改动，本次先不拉远端（避免混合两版）"
  elif ! git -C "$DESENS" remote get-url origin >/dev/null 2>&1; then
    ok "脱敏包无远端（旧共享仓 ship-dispatch-shared 已删除，本地留档模式），跳过拉取"
  elif git -C "$DESENS" pull --ff-only origin master >/tmp/pull_desens.log 2>&1; then
    ok "脱敏包已拉取远端最新（$(git -C "$DESENS" rev-parse --short HEAD)）"
  else
    if grep -qiE 'conflict|diverging|non-fast-forward' /tmp/pull_desens.log 2>/dev/null; then
      ng "脱敏包拉取遇冲突/分叉：必须人工解冲突取并集（严禁 --force 强推）"
    else
      warn "脱敏包拉取未成功（可能远端不可达），继续本地生成"
    fi
  fi
else
  warn "脱敏包非 git 仓库，跳过拉取"
fi
if [ -f "$DIR/gen_desens.py" ]; then
  GEN_OUT=$(python3 "$DIR/gen_desens.py" --out "$DESENS" 2>&1)
  GEN_RC=$?
  echo "$GEN_OUT" | sed 's/^/     /'
  [ "$GEN_RC" -eq 0 ] && ok "脱敏包已从真相源重生成（规则逐字同步、泄露扫描通过）" || { ng "脱敏包生成失败(rc=$GEN_RC)，检查上面泄露报告"; }
else
  ng "gen_desens.py 缺失，无法生成脱敏包"
fi

echo "[D] 跨平台通用包一键生成（2026-12-16 起，不再手动补位）"
# 跨平台包 = 脱敏主体 + 注入脚本【跨平台提醒】头 + 3 个平台专属配置文件（真源 assets/platform-migration/）。
# 改规则后跑本脚本即自动重生成，规则随实名包同步、特有层由生成器注入，全程无人工 cp/Edit。
CP="/workspace/船舶办单技能跨平台通用包"
if [ -f "$DIR/gen_crossplatform.py" ]; then
  CP_OUT=$(python3 "$DIR/gen_crossplatform.py" --out "$CP" 2>&1)
  CP_RC=$?
  echo "$CP_OUT" | sed 's/^/     /'
  [ "$CP_RC" -eq 0 ] && ok "跨平台包已从真相源一键生成（规则同步+提醒头+专属配置+泄露扫描通过）" || { ng "跨平台包生成失败(rc=$CP_RC)"; }
else
  ng "gen_crossplatform.py 缺失，无法生成跨平台包"
fi

echo "[D2] 派生包本地提交（让下次能正常拉远端）"
# 背景：脱敏包/跨平台包每次重生成都会在工作区留下改动；若不提交，下次跑本脚本时
# [C0]/[D0] 段会因"工作区有未提交改动"而跳过拉远端 —— 生成物把拉取永久挡住了。
# 处置：生成完成后在派生包内本地 commit（只提交不推送，推送仍由定时任务/人工把关），
# 保证工作区干净、下一次能正常 pull --ff-only 取另一端的新条款。
for PKG in "$DESENS" "$CP"; do
  if [ -d "$PKG/.git" ]; then
    pdirty=$(git -C "$PKG" status --porcelain 2>/dev/null | wc -l)
    if [ "$pdirty" -gt 0 ]; then
      if git -C "$PKG" add -A >/dev/null 2>&1 && git -C "$PKG" commit -q -m "自动生成同步：规则随真相源更新（$(date +%Y%m%d)）" >/dev/null 2>&1; then
        ok "$(basename "$PKG") 生成物已本地提交（$pdirty 项，未推送）"
      else
        warn "$(basename "$PKG") 生成物本地提交失败，下次拉取可能被挡住"
      fi
    else
      ok "$(basename "$PKG") 工作区干净，无需提交"
    fi
  fi
done

if [ -f "$DIR/dify_ready_gate.sh" ]; then
  bash "$DIR/dify_ready_gate.sh" --selftest >/tmp/drg.out 2>&1 && ok "dify_ready_gate 开工自检闸门通过（就绪/缺/无docker三态＋不可达不误报）" || { ng "dify_ready_gate 闸门失效"; cat /tmp/drg.out; }
else
  warn "dify_ready_gate.sh 缺失，Dify 开工自动建无自检点"
fi

echo "[E] 全套自检"
if [ -f "$DIR/lib_path.sh" ]; then
  bash "$DIR/lib_path.sh" selftest >/tmp/lp.out 2>&1 && ok "lib_path 统一路径解析自检通过（非标准克隆路径不假红灯）" || { ng "lib_path 路径解析失效"; cat /tmp/lp.out; }
fi
if [ -f "$DIR/pitfall_visit_gate.py" ]; then
  python3 "$DIR/pitfall_visit_gate.py" --selftest >/tmp/pvg.out 2>&1 && ok "pitfall_visit_gate 开工门读坑回访自检通过" || { ng "pitfall_visit_gate 读坑回访失效"; cat /tmp/pvg.out; }
fi
if [ -f "$DIR/time_budget_guard.py" ]; then
  python3 "$DIR/time_budget_guard.py" check 航次会议 160 >/tmp/tbg.out 2>&1 && grep -q '80%' /tmp/tbg.out && ok "time_budget_guard 80%前置预警自检通过" || { ng "time_budget_guard 80%预警失效"; cat /tmp/tbg.out; }
fi
bash "$DIR/rule_guard.sh" >/tmp/rg.out 2>&1 && ok "rule_guard 规则自检通过" || { ng "rule_guard 失败"; cat /tmp/rg.out; }
# ★豆包专线（2026-12-23 船长定）：豆包沙箱改跑豆包路线自检；handoff_check.sh 的 /root 口径
# 原样保留给其它 AI 助手，本分支不修改它、也不因豆包环境影响它。
if [ "$IS_DOUBAO" -eq 1 ] && [ -f "$DBROUTE" ]; then
  bash "$DBROUTE" check >/tmp/dbr.out 2>&1 && ok "handoff 接手自检通过（豆包路线·家目录口径）" || { ng "handoff 失败（豆包路线）"; tail -25 /tmp/dbr.out; }
else
  bash "$DIR/handoff_check.sh" >/tmp/hc.out 2>&1 && ok "handoff 接手自检通过" || { ng "handoff 失败"; cat /tmp/hc.out; }
fi
if [ -f "$DIR/fix_guard.py" ] && [ -f "$DIR/fixes.json" ]; then
  python3 "$DIR/fix_guard.py" verify >/tmp/fg.out 2>&1 && ok "fix_guard 整改落地核验通过（声称=命中、无漏项）" || { ng "fix_guard 发现整改漏项，禁止声称已落地"; cat /tmp/fg.out; }
else
  ng "fix_guard.py 或 fixes.json 缺失"
fi
if [ -f "$DIR/crosscheck.py" ]; then
  python3 "$DIR/crosscheck.py" >/tmp/cc.out 2>&1 && ok "crosscheck 跨文件口径一致（改一处另一处没打架）" || { ng "crosscheck 发现口径冲突，禁止打包"; cat /tmp/cc.out; }
else
  ng "crosscheck.py 缺失，无法校验跨文件口径"
fi
if [ -f "$DIR/read_order_gate.sh" ]; then
  bash "$DIR/read_order_gate.sh" selftest >/tmp/rog.out 2>&1 && ok "read_order_gate 开工顺序闸门自检通过（先拉两仓+先私有后共有）" || { ng "read_order_gate 闸门失效"; cat /tmp/rog.out; }
else
  ng "read_order_gate.sh 缺失，开工顺序闸门无法兜底"
fi
if [ -f "$DIR/prepush_gate.sh" ]; then
  bash "$DIR/prepush_gate.sh" selftest >/tmp/ppg.out 2>&1 && ok "prepush_gate push前真拉闸门自检通过（禁查落后=0代替真拉）" || { ng "prepush_gate 闸门失效"; cat /tmp/ppg.out; }
else
  ng "prepush_gate.sh 缺失，push前真拉闸门无法兜底"
fi
# 开工先拉闸门（2026-12-21 用户"先拉后推，你刚才执行任务前，有没有拉？"追问后立，总纲§7.5 第28条）
# prepush 只拦"没拉就推"，拦不住"没拉就改"——start 管改之前基底，check 管改完之后远端又变。
if [ -f "$DIR/prework_gate.sh" ]; then
  bash "$DIR/prework_gate.sh" selftest >/tmp/pwg.out 2>&1 && ok "prework_gate 开工先拉闸门自检通过（改共享文件前必须真拉两仓）" || { ng "prework_gate 闸门失效"; cat /tmp/pwg.out; }
else
  ng "prework_gate.sh 缺失，开工先拉闸门无法兜底"
fi
# 办单开工门（2026-12-21 用户"共有仓不是有先拉后推的规则吗？你为什么不执行？在办航次计划前"追问后立，总纲§7.5 第30条）
# prework 管"改文件前拉"、prepush 管"推之前拉"，两者都拦不住"办单动单前没拉"——本门专治办单语境。
if [ -f "$DIR/preflight_gate.sh" ]; then
  bash "$DIR/preflight_gate.sh" selftest >/tmp/pfg.out 2>&1 && ok "preflight_gate 办单开工门自检通过（办单前必须先拉两仓+先私有后共有）" || { ng "preflight_gate 办单开工门失效"; cat /tmp/pfg.out; }
else
  ng "preflight_gate.sh 缺失，办单前先拉两仓无法兜底"
fi
# 复盘收尾闸（2026-12-21 用户"复盘不符合，重做"追问后立，总纲§7.5 第31条）
# review_guard 只判复盘文本，"复盘草稿落文件+发前过闸"此前无强制执行点 → 新增收尾闸。
if [ -f "$DIR/review_wrapup_gate.sh" ]; then
  bash "$DIR/review_wrapup_gate.sh" --selftest >/tmp/rwg.out 2>&1 && ok "review_wrapup_gate 复盘收尾闸自检通过（草稿落文件+发前过闸+三单待办齐全）" || { ng "review_wrapup_gate 复盘收尾闸失效"; cat /tmp/rwg.out; }
else
  ng "review_wrapup_gate.sh 缺失，复盘发出前无强制过闸执行点"
fi
if [ -f "$DIR/review_guard.py" ]; then
  python3 "$DIR/review_guard.py" --selftest >/tmp/rvg.out 2>&1 && ok "review_guard 复盘闸门自检通过（含搪塞词/流程坑双写拦截）" || { ng "review_guard 闸门失效"; cat /tmp/rvg.out; }
else
  ng "review_guard.py 缺失，复盘闸门无法兜底"
fi
# 超时强制三件套闸门（2026-12-22 用户"这个时间超时了，规则是怎么规定的"当场质问后立，总纲§7.5 第4b-1条）
# 227B 两单实测超线 3'50" 与 2'27"、三件套一条未做却绿灯放行——超时三件套此前无强制执行点。
if [ -f "$DIR/overtime_guard.py" ]; then
  python3 "$DIR/overtime_guard.py" --selftest >/tmp/otg.out 2>&1 && ok "overtime_guard 超时三件套闸门自检通过（超线缺项即红灯拦住收尾）" || { ng "overtime_guard 超时三件套闸门失效"; cat /tmp/otg.out; }
else
  ng "overtime_guard.py 缺失，超线单据无三件套强制执行点"
fi
if [ -f "$DIR/probe_budget_gate.py" ]; then
  python3 "$DIR/probe_budget_gate.py" --selftest >/tmp/pbg.out 2>&1 && ok "probe_budget_gate 探测预算闸门自检通过（重复探测占比/读写比可判）" || { ng "probe_budget_gate 闸门失效"; cat /tmp/pbg.out; }
else
  ng "probe_budget_gate.py 缺失，探测预算闸门无法兜底"
fi
# 坑库机械闸门（2026-12-22 用户"共有仓的坑越来越多，你有没有整理归类好？下次办单前能不能读到
# 相关单子的坑和技能？不要把这些放在共有仓里当摆设。规则有，就是没执行"追问后立，总纲§7.5 第37条）
# 坑此前散在 4 处且办单开工门一个坑文件都不读 ⇒ 坑再多也只是摆设。本闸门守三线：
#   结构线（编号唯一/三要素齐/条数与索引一致/落点文件存在）、执行线（开工门确实接了读坑）、防漂移线。
if [ -f "$DIR/pitfall_index_guard.py" ]; then
  python3 "$DIR/pitfall_index_guard.py" --selftest >/tmp/pig.out 2>&1 && ok "pitfall_index_guard 坑库闸门自检通过（编号唯一/三要素齐/开工门接读坑）" || { ng "pitfall_index_guard 坑库闸门失效"; cat /tmp/pig.out; }
  python3 "$DIR/pitfall_index_guard.py" >/tmp/pig_v.out 2>&1 && ok "坑库结构核验通过（按单据归类·条数与索引一致）" || { ng "坑库结构核验未通过"; cat /tmp/pig_v.out; }
else
  ng "pitfall_index_guard.py 缺失，坑库无强制执行点（坑又成摆设）"
fi
# 坑库回写闸门（2026-12-22 用户问「完整读坑过程」时实测查出的断点）：
#   开工门强制读坑 ✅、复盘强制逐坑列明 ✅，但"新坑真落进坑库篇目"无人管 ⇒ 新坑白踩。
if [ -f "$DIR/pitfall_writeback_guard.py" ]; then
  python3 "$DIR/pitfall_writeback_guard.py" --selftest >/tmp/pwg.out 2>&1 && ok "pitfall_writeback_guard 坑库回写闸门自检通过（点坑必落坑库/坑台账）" || { ng "pitfall_writeback_guard 闸门失效"; cat /tmp/pwg.out; }
else
  ng "pitfall_writeback_guard.py 缺失，坑只活在会话里（下次照踩）"
fi
# 闸门拦截对象盘点闸（总纲第50条「指不出拦截对象的纯工程件不挂办单必经路径」，2026-12-24 豆包评估④整改）
if [ -f "$DIR/gates_inventory_guard.py" ]; then
  python3 "$DIR/gates_inventory_guard.py" --selftest >/tmp/gig.out 2>&1 && ok "gates_inventory_guard 盘点闸自检通过（红绿双向）" || { ng "gates_inventory_guard 自检失效"; cat /tmp/gig.out; }
  python3 "$DIR/gates_inventory_guard.py" >/tmp/gig_v.out 2>&1 && ok "闸门拦截对象盘点通过（无未登记闸/备查件未混入必经路径）" || { ng "闸门拦截对象盘点未通过（第50条违背）"; cat /tmp/gig_v.out; }
else
  ng "gates_inventory_guard.py 缺失，第50条无强制执行点（闸门又越堆越多）"
fi
# 复盘草稿目录唯一性闸（豆包230评估 P2-⑦，2026-12-24）
if [ -f "$DIR/draft_dir_guard.py" ]; then
  python3 "$DIR/draft_dir_guard.py" --selftest >/tmp/ddg.out 2>&1 && ok "draft_dir_guard 目录唯一性自检通过（红绿双向）" || { ng "draft_dir_guard 自检失效"; cat /tmp/ddg.out; }
  python3 "$DIR/draft_dir_guard.py" >/tmp/ddg_v.out 2>&1 && ok "复盘草稿目录唯一（仓根 docs/复盘/，无双目录并存）" || { ng "复盘草稿双目录并存"; cat /tmp/ddg_v.out; }
else
  ng "draft_dir_guard.py 缺失，复盘草稿双目录无强制执行点"
fi
# 逐单成对/实算超时/一致性闸自检（豆包230评估 P0-①②③，2026-12-24）
bash "$DIR/wrapup_required_gate.sh" --selftest >/tmp/wrg.out 2>&1 && ok "wrapup_required_gate 按航次·单据名逐单成对自检通过" || { ng "wrapup_required_gate 自检失效"; cat /tmp/wrg.out; }
python3 "$DIR/actual_time_guard.py" --selftest >/tmp/atg.out 2>&1 && ok "actual_time_guard 台账实算超时触发自检通过" || { ng "actual_time_guard 自检失效"; cat /tmp/atg.out; }
python3 "$DIR/consistency_guard.py" --selftest >/tmp/csg.out 2>&1 && ok "consistency_guard 复盘与真相源一致性自检通过" || { ng "consistency_guard 自检失效"; cat /tmp/csg.out; }
python3 "$DIR/local_checklist.py" --selftest >/tmp/lcl.out 2>&1 && ok "local_checklist 清单覆盖过滤/去重自检通过" || { ng "local_checklist 自检失效"; cat /tmp/lcl.out; }
if [ -f "$DIR/contract_probe.js" ]; then
  if command -v node >/dev/null 2>&1; then
    node --check "$DIR/contract_probe.js" >/tmp/cpb.out 2>&1 && ok "contract_probe 契约探针语法自检通过" || { ng "contract_probe 语法错"; cat /tmp/cpb.out; }
  else
    warn "无 node，contract_probe 语法自检跳过"
  fi
else
  ng "contract_probe.js 缺失，填表前契约探针无法兜底"
fi

echo "========================================"
echo "通过 $pass / 失败 $fail / 提醒 $warn"
if [ "$fail" -eq 0 ]; then
  echo "✅ 联动完成。改规则记住一条：只改真相源（总纲/技能/用户级启动记忆），跑本脚本，其余自动。"
else
  echo "❌ 有 $fail 项失败，按上面提示修复。"
fi
exit $fail
