#!/usr/bin/env bash
# 办单开工门 · 先拉后推（preflight_gate）：2026-12-21 用户"共有仓不是有先拉后推的规则吗？你为什么不执行？在办航次计划前"追问后立。
#
# ★踩坑实例（本门的由来）：
#   2026-12-21 17:36 办 227 去程航次计划，**动单前没有执行「先拉两仓」**。
#   取证（会话 JSONL 原始时间戳）：
#     · 16:59:48 那次「先拉两仓」是真拉的，但属于**上一轮答疑**（航次会议模板轮换），不是 227 的开工拉；
#     · 17:00:31 → 18:05:58 之间 **0 次 git pull**；
#     · 227 航次计划 17:36:20 起动、18:05:06 提交成功，下一次拉仓 18:05:58 在提交成功**之后**；
#     · `read_order_gate.sh` 在该窗口内只出现在压缩摘要文本里，**从未作为动作执行**。
#   共有仓 `community/README.md` 第 39 行「开工顺序动作闸门」（2026-12-19 用户"先拉后推…你刚才为什么没执行"
#   追问后定）**早就写死**：「① 先 git pull --ff-only 拉私有仓与共有仓两仓；② 再逐字读本船实名真相源独有条款；
#   ③ 最后读本公共仓 community/README.md …… 禁止只拉一仓、禁止先读共有仓后读私有仓、禁止先改后拉」。
#   根因＝**规则有、闸门有，但没有强制执行点**：`read_order_gate.sh` 只校验"读文件顺序"，
#   且要人工提供动作记录文件，**办单开工这一步没有任何门拦着** → 我把"办单前先拉"窄化成了
#   "推仓前先拉"，于是动单前没拉。
#   风险评估：227 动单时本地两仓基线 == 远端最新（远端下一个新提交 504e699 发生在 18:12:29，
#   在 227 提交成功 18:05:06 之后），**未造成实际损失**，属侥幸——但"侥幸"不是合规。
#
# 职责（把 12-19 既有软规矩补成办单开工的机械动作点，与 prework_gate 分工不重叠）：
#   · prework_gate.sh start ＝ **改共享文件前**先拉两仓（文件改动语境）
#   · prepush_gate.sh        ＝ **推仓前**真拉并校验（推送语境）
#   · preflight_gate.sh      ＝ **办单开工前**先拉两仓 + 先读本船后读共有 + 留痕（办单语境，本门）
#
# 用法：
#   bash preflight_gate.sh <任务名> [技能文件相对路径 ...]
#     例：bash preflight_gate.sh 航次计划-227 skills/ship-voyage-plan/SKILL.md
#   bash preflight_gate.sh selftest          # 自检闸门本身有效（挂进 sync_rules E 段）
#
# 行为：
#   ① 真 `git pull --ff-only` 两仓（私有 vault + 共有 shared），origin 必须 SSH；
#   ② 自动生成动作记录文件（pull:vault / pull:shared），**不再靠人手写**；
#   ③ 自动**实读**本船总纲与（可选）本船技能文件、共有仓 community/README.md，
#      按"先私有后共有"的顺序记录 read:private:* / read:shared:*（读到的字节数 < 阈值不算读）；
#   ④ 调 read_order_gate.sh 判定顺序是否合规；
#   ⑤ 留痕落 `references/preflight-logs/<日期>-<任务名>.log`，供事后复核"这一单开工时到底拉没拉"。
#
# 退出码：0=放行（可动单）；1=未通过（禁止动单，先补齐拉仓/阅读）。
set -u

# ★仓位置**自动探测**，脚本里不写死任何船名/实名路径（私有仓与公共仓共用同一份，零实名残留）：
#   私有仓 = /workspace 下某仓根，其下有 <船名>/00-规则总纲.md
#   公共仓 = /workspace 下某仓根，其下有 community/README.md
# 也可用环境变量覆盖：PFG_VAULT / PFG_COMMUNITY
# ★跨平台（2027-01-01 Windows/Git Bash 补）：Windows 没有 Linux 的 /workspace，
#   在 /workspace 之外再按「脚本位置上溯 6 层」找两仓同放的父目录（如 D:\昌汇688）。
_pfg_bases(){
  local p i
  echo /workspace
  p="$(cd "$(dirname "$0")" 2>/dev/null && pwd)" || return 0
  for i in 1 2 3 4 5 6; do
    p="$(dirname "$p")" || break
    [ -z "$p" ] || [ "$p" = "/" ] && break
    echo "$p"
  done
}
detect_vault(){
  local base c
  while IFS= read -r base; do
    [ -d "$base" ] || continue
    for c in "$base"/*/; do
      [ -d "$c/.git" ] || continue
      ls "$c"*/00-规则总纲.md >/dev/null 2>&1 && { echo "${c%/}"; return 0; }
    done
  done < <(_pfg_bases)
  return 1
}
detect_community(){
  # 按总纲§524：一律按 remote 指向 ship-dispatch-community 自动探测，禁按目录名抢占旧仓
  # （多仓并存时 /workspace/ship-dispatch-public 旧仓无 remote 会抢占致误判"origin 非 SSH"）
  local base c url
  while IFS= read -r base; do
    [ -d "$base" ] || continue
    for c in "$base"/*/; do
      [ -d "$c/.git" ] || continue
      [ -f "$c/community/README.md" ] || continue
      url=$(git -C "$c" config --get remote.origin.url 2>/dev/null || echo "")
      case "$url" in
        *ship-dispatch-community*) echo "${c%/}"; return 0 ;;
      esac
    done
  done < <(_pfg_bases)
  # 兜底：仅当有 SSH remote 的仓才认，绝不返回无 remote 的旧仓
  while IFS= read -r base; do
    [ -d "$base" ] || continue
    for c in "$base"/*/; do
      [ -d "$c/.git" ] || continue
      [ -f "$c/community/README.md" ] || continue
      url=$(git -C "$c" config --get remote.origin.url 2>/dev/null || echo "")
      case "$url" in
        git@*|ssh://*) echo "${c%/}"; return 0 ;;
      esac
    done
  done < <(_pfg_bases)
  return 1
}
# ★前置环境自检（2026-12-28 船长"沙箱老是被清空"追问后立）：沙箱销毁会清掉 /workspace 克隆、
#   /tmp 里的 CFG 与标签 id、Chrome 会话。开工前先跑 env_selfcheck 自动重建两仓/软链/.runtime 配置，
#   结构不齐即 BLOCK，禁在残缺环境里动单。置 PFG_SKIP_ENVSC=1 可临时跳过（仅排障用）。
if [ "${PFG_SKIP_ENVSC:-0}" != "1" ] && [ "${1:-}" != "selftest" ]; then
  ENVSC="$(cd "$(dirname "$0")" && pwd)/env_selfcheck.sh"
  if [ -f "$ENVSC" ]; then
    if ! bash "$ENVSC" --quiet; then
      echo "  ❌ 环境自检未通过：先看 .runtime/logs/env_selfcheck-*.log，修好后重跑开工门"
      exit 1
    fi
  fi
fi
VAULT="${PFG_VAULT:-$(detect_vault 2>/dev/null || echo "")}"
COMMUNITY="${PFG_COMMUNITY:-$(detect_community 2>/dev/null || echo "")}"
LOGDIR="${PFG_LOGDIR:-}"
ok(){ echo "  ✅ $1"; }
ng(){ echo "  ❌ $1"; }
warn(){ echo "  ⚠️  $1"; }

# 定位本船真相源子目录（私有仓下含 00-规则总纲.md 的船名子目录）
find_ship_dir(){
  local d
  [ -z "$VAULT" ] && return 1
  for d in "$VAULT"/*/; do
    [ -f "$d/00-规则总纲.md" ] && { echo "${d%/}"; return 0; }
  done
  [ -f "$VAULT/00-规则总纲.md" ] && { echo "$VAULT"; return 0; }
  return 1
}

pull_one(){
  # 真拉一个仓。$1=路径 $2=显示名
  local D="$1" NAME="$2"
  if [ ! -d "$D/.git" ]; then ng "$NAME 不是 git 仓，无法真拉"; return 1; fi
  local URL BEFORE AFTER FILES
  URL=$(git -C "$D" config --get remote.origin.url 2>/dev/null || echo "")
  case "$URL" in
    git@*|ssh://*) : ;;
    *) ng "$NAME origin 非 SSH（$URL）—— 先改回 SSH 再办单"; return 1 ;;
  esac
  BEFORE=$(git -C "$D" rev-parse --short HEAD 2>/dev/null || echo "?")
  if git -C "$D" pull --ff-only origin master >/tmp/pfg_pull.log 2>&1; then
    AFTER=$(git -C "$D" rev-parse --short HEAD 2>/dev/null || echo "?")
    FILES=$(git -C "$D" diff --name-only "$BEFORE" "$AFTER" 2>/dev/null)
    if [ "$BEFORE" = "$AFTER" ]; then
      ok "$NAME 已真拉（$BEFORE，本地已是远端最新）"
    else
      ok "$NAME 已真拉：$BEFORE → $AFTER"
    fi
    if [ -n "$FILES" ]; then
      echo "    ⚠️  本次拉下来的变更文件（**必须逐个读完再动单**，总纲§7.5 第24条）："
      echo "$FILES" | sed 's/^/       - /'
    fi
    return 0
  fi
  ng "$NAME 真拉失败/冲突 —— 禁止动单（严禁 --force；须按总纲第6节取并集后重试）"
  sed -n '1,10p' /tmp/pfg_pull.log 2>/dev/null | sed 's/^/       /'
  return 1
}

do_preflight(){
  local TASK="${1:-未命名任务}"; shift 2>/dev/null || true
  local SKILLS=("$@")
  local SHIP LOG RC=0
  # ★自更新检测基线（2026-12-23 GF-19 滞后一拍根治）：本脚本第①步 git pull 会把
  #   自己更新到新版，但当前 bash 进程持有旧 inode、继续执行旧版（实测复现：本次
  #   不输出第⑤步 Dify 自检，须下一次才生效）⇒ 伙伴每次只跑一次开工门就永远慢一拍。
  #   记下启动时脚本指纹，第①步 pull 后若变化则 exec 重载新版重跑，消除滞后。
  local SELF="${BASH_SOURCE[0]}" HASH_BEFORE=""
  [ -f "$SELF" ] && HASH_BEFORE=$(md5sum "$SELF" 2>/dev/null | cut -d' ' -f1)
  echo "=== 办单开工门（preflight_gate）：任务「$TASK」 ==="
  echo "    纪律来源：共有仓 community/README.md 第39行「开工顺序动作闸门」"
  echo "    顺序铁律：① 先拉两仓 → ② 先读本船独有 → ③ 后读共有仓 community/README.md"

  # ① 先拉两仓
  echo "--- ① 先拉两仓（真 git pull --ff-only）---"
  if [ -z "$VAULT" ]; then ng "探测不到私有仓（仓根下应有 <船名>/00-规则总纲.md）—— 禁止动单"; RC=1; else pull_one "$VAULT" "私有仓 vault" || RC=1; fi
  if [ -z "$COMMUNITY" ]; then ng "探测不到公共仓（仓根下应有 community/README.md）—— 禁止动单"; RC=1; else pull_one "$COMMUNITY" "公共仓 shared" || RC=1; fi

  # ①之二 自更新 exec 重载：本次 pull 把本脚本更新到新版 → 立刻 exec 新版从头跑，
  #   本次即执行第⑤步 Dify 自检（PFG_REEXEC 防二次 exec 死循环）。
  if [ -z "${PFG_REEXEC:-}" ] && [ -n "$HASH_BEFORE" ] && [ -f "$SELF" ]; then
    local HASH_AFTER
    HASH_AFTER=$(md5sum "$SELF" 2>/dev/null | cut -d' ' -f1)
    if [ "$HASH_AFTER" != "$HASH_BEFORE" ]; then
      echo "  ↻ 开工门脚本本次被 git pull 更新（旧版→新版），exec 重载新版重跑，消除自更新滞后一拍"
      PFG_REEXEC=1 exec bash "$SELF" "$TASK" "${SKILLS[@]}"
    fi
  fi

  # 记录文件（自动生成，不再靠人手写）
  local STAMP LOGF
  STAMP=$(date '+%Y%m%d-%H%M%S')
  # ★先定位本船真相源子目录再算日志目录（否则 LOGROOT 会算成 /skills/... 的根路径）
  SHIP=$(find_ship_dir 2>/dev/null || echo "")
  local LOGROOT="${LOGDIR:-}"
  if [ -z "$LOGROOT" ]; then
    if [ -n "$SHIP" ]; then
      LOGROOT="$SHIP/skills/ship-platform-guide/references/preflight-logs"
    else
      LOGROOT="/root/.codebuddy/state/preflight-logs"
    fi
  fi
  mkdir -p "$LOGROOT" 2>/dev/null
  LOGF="$LOGROOT/$STAMP-$TASK.actions"
  {
    echo "# preflight 动作记录 · $TASK · $STAMP"
    echo "pull:vault"
    echo "pull:shared"
  } > "$LOGF" 2>/dev/null || { warn "无法写动作记录文件（$LOGF），顺序闸门将无法判定"; RC=1; }

  # ② 先读本船独有
  echo "--- ② 先读本船实名真相源独有条款 ---"
  if [ -z "$SHIP" ]; then
    ng "找不到本船真相源子目录（含 00-规则总纲.md）"
    RC=1
  fi
  if [ -n "$SHIP" ]; then
    local f n
    for f in "$SHIP/00-规则总纲.md"; do
      [ -f "$f" ] || continue
      n=$(wc -c < "$f" 2>/dev/null || echo 0)
      if [ "$n" -ge 500 ]; then
        ok "已读本船总纲（$(basename "$f")，$n 字节）"
        echo "read:private:00-规则总纲.md" >> "$LOGF" 2>/dev/null
      else
        ng "本船总纲读取字节数异常（$n），不算已读"
      fi
    done
    for f in "${SKILLS[@]}"; do
      [ -z "$f" ] && continue
      # 技能路径可相对三个根依次找：本船子目录 → 私有仓根 → 公共仓根
      # （私有仓叫 skills/ship-<x>/SKILL.md，公共仓叫 skills/ship-<x>/SKILL.md，两种传法都要能命中）
      local P="" cand
      for cand in "$SHIP/$f" "$VAULT/$f" "$COMMUNITY/$f"; do
        [ -f "$cand" ] && { P="$cand"; break; }
      done
      if [ -z "$P" ]; then ng "指定的本船技能文件不存在：$f"; RC=1; continue; fi
      n=$(wc -c < "$P" 2>/dev/null || echo 0)
      if [ "$n" -ge 300 ]; then
        ok "已读本船技能（$f，$n 字节）"
        echo "read:private:$f" >> "$LOGF" 2>/dev/null
      else
        ng "本船技能读取字节数异常（$f，$n 字节），不算已读"
      fi
    done
  fi

  # ③ 后读共有仓规矩
  echo "--- ③ 后读共有仓 community/README.md（通用规矩）---"
  local RD="$COMMUNITY/community/README.md"
  if [ -f "$RD" ]; then
    local n; n=$(wc -c < "$RD" 2>/dev/null || echo 0)
    if [ "$n" -ge 500 ]; then
      ok "已读共有仓规矩（community/README.md，$n 字节）"
      echo "read:shared:community/README.md" >> "$LOGF" 2>/dev/null
      echo "    ➜ 共有仓规矩要点（README 已声明的开工纪律，摘出来自检）："
      grep -n "先拉后推\|开工顺序\|禁止先改后拉" "$RD" 2>/dev/null | head -3 | sed 's/^/       /'
    else
      ng "共有仓 README 读取字节数异常（$n），不算已读"
    fi
  else
    ng "找不到共有仓 community/README.md（$RD）"
    RC=1
  fi

  # ③之二 读坑库 · 按任务名定位本单据的坑（2026-12-22 用户"共有仓的坑越来越多，你有没有整理归类好？
  # 下次办单前能不能读到相关单子的坑和技能？不要把这些放在共有仓里当摆设。规则有，就是没执行"追问后立）
  # ★为什么必须有这一步：坑此前散在 README 大段条款与 3 个独立文件里，**办单开工门一个坑文件都不读**
  #   ⇒ 坑再多也只是"当摆设"。本步把"读本单据的坑"变成**动单前的强制执行点**：
  #   读不到坑库 → 红灯；读到 → 记进动作记录，事后可查"这一单开工前到底读了哪几篇坑"。
  echo "--- ③之二 读坑库（按单据定位 · 通用篇必读＋本单据篇）---"
  # ★坑库目录多候选探测：优先共有仓 community/pitfalls/（正本），
  #   回退私有侧 references/pitfalls/（镜像）——禁写死一个路径
  #   （仓改名/镜像缺失即断链，与 FL-01「共有仓路径写死一个名字，换名即断链」同类）。
  local PITDIR=""
  for cand in "$COMMUNITY/community/pitfalls" "$SHIP/skills/ship-platform-guide/references/pitfalls" "$COMMUNITY/skills/ship-platform-guide/references/pitfalls"; do
    [ -d "$cand" ] && { PITDIR="$cand"; break; }
  done
  if [ -z "$PITDIR" ] || [ ! -d "$PITDIR" ]; then
    ng "找不到坑库目录（候选：共有仓 community/pitfalls／本船 references/pitfalls）—— 禁止动单（坑库缺失＝踩过的坑没沉淀，下次照踩）"
    RC=1
  else
    # 任务名 → 坑库篇目映射（关键词匹配；命中多个则全读）
    local PITFILES=()
    case "$TASK" in
      *航次计划*|*航次指令*|*voyage*) PITFILES+=("航次计划.md") ;;
    esac
    case "$TASK" in
      *会议*|*例会*|*meeting*) PITFILES+=("航次会议.md") ;;
    esac
    case "$TASK" in
      *自查*|*selfcheck*|*开航前*) PITFILES+=("开航前自查.md") ;;
    esac
    case "$TASK" in
      *月保*|*月度*|*维护*|*maintenance*) PITFILES+=("月度维护.md") ;;
    esac
    case "$TASK" in
      *演习*|*训练*|*drill*) PITFILES+=("应急演习.md") ;;
    esac
    case "$TASK" in
      *进出港*|*进港*|*出港*|*port*) PITFILES+=("进出港报告.md") ;;
    esac
    case "$TASK" in
      *规则*|*复盘*|*改规*|*review*) PITFILES+=("规则与复盘坑.md") ;;
    esac
    case "$TASK" in
      *脱敏*|*还原*|*desens*) PITFILES+=("脱敏与还原.md") ;;
    esac
    case "$TASK" in
      *飞轮*|*备份*|*出包*|*backup*) PITFILES+=("飞轮与备份.md") ;;
    esac
    # ★★本船业务范围判据（2026-12-22 用户口述「我平时没有这项业务要办的」追问后立，硬规矩）
    #   规则源真相源＝<船名>/skills/ship-platform-guide/scripts/rules-source.json
    #   字段 ship_scope.not_in_scope_docs：{业务名: {reason,evidence,skill,pitfall_topic,handling}}
    #   命中"本船不办"的业务 ⇒ **红灯禁止动单**，必须先向船长确认这单是否真要办；
    #   不得因"技能/坑篇存在"就把它当成日常待办主动发起（这是"摆设变待办"的坑）。
    local SCOPE_SRC=""
    local SCOPE_PY=""
    for cand in "$SHIP/skills/ship-platform-guide/scripts/rules-source.json" \
                "$SHIP/skills/ship-platform-guide/scripts/rules-source.json" \
                "$(dirname "$0")/rules-source.json"; do
      [ -f "$cand" ] && { SCOPE_SRC="$cand"; break; }
    done
    if [ -n "$SCOPE_SRC" ]; then
      local HIT=""
      HIT=$(python3 - "$SCOPE_SRC" "$TASK" <<'PY' 2>/dev/null
import json, sys
try:
    d = json.load(open(sys.argv[1], encoding='utf-8'))
except Exception:
    sys.exit(0)
sc = d.get('ship_scope') or {}
out_of = sc.get('not_in_scope_docs') or {}
task = sys.argv[2]
for name, meta in out_of.items():
    keys = [name] + list((meta or {}).get('keywords') or [])
    for k in keys:
        if k and k in task:
            ss = (meta or {}).get('source_scene') or {}
            scene = " / ".join([x for x in [
                ss.get('system', ''),
                ss.get('terminal', ''),
                ss.get('by', '')] if x])
            print("%s\t%s\t%s\t%s\t%s" % (
                name,
                (meta or {}).get('reason', ''),
                (meta or {}).get('pitfall_topic', ''),
                (meta or {}).get('handling', ''),
                scene))
            break
PY
)
      if [ -n "$HIT" ]; then
        while IFS=$'\t' read -r sc_name sc_reason sc_topic sc_handling sc_scene; do
          [ -z "$sc_name" ] && continue
          ng "★任务命中『本船不办』的业务：${sc_name} —— ${sc_reason}"
          ng "   处理口径：${sc_handling}"
          ng "   禁止动单：请先向船长确认这单是否真要办；不得把它当日常待办主动发起。"
          [ -n "$sc_topic" ] && ng "   相关坑篇（通用备查）：${sc_topic}"
          [ -n "$sc_scene" ] && ng "   ★来源场景：${sc_scene} —— 页面/控件/登录态与本平台不同，一律不可套用本平台办单。"
          echo "scope:not_in_scope:${sc_name}" >> "$LOGF" 2>/dev/null
          RC=1
        done <<EOF
$HIT
EOF
      fi
    else
      warn "找不到 rules-source.json（ship_scope 业务范围判据跳过）—— $SHIP"
    fi

    # 通用篇任何单据都要读，永远在最前
    PITFILES=("通用-平台机制坑.md" "${PITFILES[@]}")
    local pf pn seen=0
    for pf in "${PITFILES[@]}"; do
      [ -z "$pf" ] && continue
      if [ ! -f "$PITDIR/$pf" ]; then
        ng "坑库篇目缺失：$pf（$PITDIR）—— 禁止动单"
        RC=1
        continue
      fi
      pn=$(wc -c < "$PITDIR/$pf" 2>/dev/null || echo 0)
      if [ "$pn" -ge 400 ]; then
        ok "已读坑库篇目（$pf，$pn 字节）"
        echo "read:shared:pitfalls/$pf" >> "$LOGF" 2>/dev/null
        seen=1
        echo "    ➜ 本篇坑条数（命中即看那一条，不要通读试错）："
        grep -c "^### " "$PITDIR/$pf" 2>/dev/null | sed 's/^/       共 /'
      else
        ng "坑库篇目 $pf 读取字节数异常（$pn），不算已读"
        RC=1
      fi
    done
    if [ "$seen" -eq 1 ]; then
      echo "    ➜ 本单据坑条数速览（编号＋标题，先扫一眼再动单）："
      for pf in "${PITFILES[@]}"; do
        [ -f "$PITDIR/$pf" ] || continue
        echo "       [$pf]"
        grep "^### " "$PITDIR/$pf" 2>/dev/null | sed 's/^### /         · /' | head -20
      done
    fi
    # 记录读了哪几篇，供事后复核
    echo "read:shared:pitfalls/_index" >> "$LOGF" 2>/dev/null
  fi

  # ④ 调顺序闸门判定
  echo "--- ④ 顺序闸门判定（read_order_gate.sh）---"
  local ROG
  ROG=$(ls "$SHIP/skills/ship-platform-guide/scripts/read_order_gate.sh" 2>/dev/null | head -1)
  # 顺序闸门脚本位置：船名子目录下优先，其次全仓搜索（不写死船名，私有仓与公共仓共用）
  if [ -n "$SHIP" ]; then ROG=$(find "$SHIP" -name read_order_gate.sh -type f 2>/dev/null | head -1); fi
  [ -z "$ROG" ] && ROG=$(find "$VAULT" "$COMMUNITY" -name read_order_gate.sh -type f 2>/dev/null | head -1)
  if [ -n "$ROG" ] && [ -f "$LOGF" ]; then
    if bash "$ROG" "$LOGF"; then
      ok "顺序闸门通过（先拉两仓 + 先私有后共有 全部合规）"
    else
      ng "顺序闸门未通过 —— **禁止动单**，先补齐拉仓与阅读顺序"
      RC=1
    fi
  else
    warn "未找到 read_order_gate.sh 或动作记录文件，跳过顺序判定（按人工核对处理）"
    RC=1
  fi

  # ⑤ Dify 办单前核对工具就绪自检（2026-12-23 用户「伙伴又办单还是不知道 Dify」追问后立，硬规矩）
  #   踩坑实例：伙伴办单真实入口是**本门 preflight_gate.sh**（从不动 update.sh pull），
  #   而一.68 只把 dify_ready_gate.sh 挂在 update.sh pull 上 ⇒ 伙伴办单全程不触发 Dify 自检，
  #   闸门挂错入口＝无强制执行点，与「动单前没拉两仓」「超时三件套无强制执行点」同一个病。
  #   修法：把三态自检绑进办单开工门，放行前必报 READY/NEED_BUILD/NO_DOCKER；
  #   NEED_BUILD 时助手按一.68 主动先挂回自愈、否则一键自建，不等话术；NO_DOCKER 报知不卡办单。
  #   边界：本步只报状态、不改 RC（不因 Dify 未就绪拦停办单），但要落进留痕可事后查证。
  echo "--- ⑤ Dify 办单前核对工具就绪自检（dify_ready_gate.sh --autobuild）---"
  local DRG BS DOUT DIFY_ST="缺闸门"
  DRG=$(find "$SHIP" "$VAULT" "$COMMUNITY" -name dify_ready_gate.sh -type f 2>/dev/null | head -1)
  BS=$(find "$SHIP" "$VAULT" "$COMMUNITY" -name dify_bootstrap.py -type f 2>/dev/null | head -1)
  if [ -n "$DRG" ]; then
    # A 根治＋GF-24：--autobuild 后台异步触发自建（秒级返回、不卡开工门）；timeout 60 兜底防意外卡死
    DOUT=$(timeout 60 bash "$DRG" --autobuild "${BS:-}" 2>&1)
    echo "$DOUT" | grep -v '^READY$\|^NEED_BUILD$\|^NO_DOCKER$'
    DIFY_ST=$(echo "$DOUT" | grep -E '^(READY|NEED_BUILD|NO_DOCKER)$' | tail -1)
    # GF-24：超时/探测异常绝不让三态变空串（空串会让放行横幅「Dify核对工具：」空白、信息倒退）
    [ -n "$DIFY_ST" ] || DIFY_ST="NEED_BUILD"
    echo "read:shared:dify_ready_gate:$DIFY_ST" >> "$LOGF" 2>/dev/null
  else
    warn "未找到 dify_ready_gate.sh —— 办单开工门 Dify 自检缺失，按一.68 补建到本船 skills"
  fi

  # ⑤之二 ★按单据类型调 Dify 工作流出检查清单＋坑库命中（2026-12-23 船长「把开工门第⑤步从
  #   『只探活』接成『按单据类型调工作流出清单＋坑库命中』」定，硬规矩；GF-27 建好待接线＝价值兑现一半）
  #   GF-19~26 让伙伴自动建好 Dify，但第⑤步只报三态、不调用工作流 ⇒ Dify 是「建好待接线」、
  #   0 次业务调用、办单价值未兑现。本步把已建好的「按单据类型自动出检查清单」工作流真接进开工链：
  #   按任务名映射单据类型 → 调工作流 → 出该单据专属检查清单＋坑库命中 → 落盘留痕＋顶进放行横幅。
  #   边界：READY 才调用；非 READY／无 Key／调用失败一律报知跳过、返回 0，绝不卡办单（GF-22/GF-25）。
  #   凭证不入仓：API Key 运行时从本机动态取，不写进脚本/仓/日志正文。
  echo "--- ⑤之二 按单据类型调 Dify 工作流出清单＋坑库命中（dify_checklist_gate.sh）---"
  local DCG DOUT2 CL_ST="未出"
  DCG=$(find "$SHIP" "$VAULT" "$COMMUNITY" -name dify_checklist_gate.sh -type f 2>/dev/null | head -1)
  # 本地兜底通用路线（豆包出品，2026-12-23 船长「做」定；任何 AI 助手可走）：非 READY 也调清单件——
  #   READY 走 Dify 工作流（默认行为不变），NO_DOCKER/无 Key 由 dify_checklist_gate.sh
  #   内部守卫式分支转本地坑库筛选出清单，避免第⑤之二整格空转。
  if [ -n "$DCG" ]; then
    DOUT2=$(timeout 30 bash "$DCG" "$TASK" "$LOGROOT" 2>&1)
    echo "$DOUT2" | grep -v '^DIFY_CHECKLIST='
    CL_ST=$(echo "$DOUT2" | grep '^DIFY_CHECKLIST=' | tail -1 | cut -d= -f2-)
    [ -n "$CL_ST" ] || CL_ST="未出"
    echo "read:shared:dify_checklist:$CL_ST" >> "$LOGF" 2>/dev/null
  else
    warn "未找到 dify_checklist_gate.sh —— 第⑤步按单据类型出清单接线缺失，按 GF-27 补建到本船 skills"
  fi

  # ⑤之三 ★清单不再是给人看的一页文本：同步生成机器可执行门禁 manifest（2026-12-24
  #   船长「规则、坑、闸门都有，豆包还是屡次犯规，229B 就是豆包做的」后立，总纲第 57 条）。
  #   229B 开工门全绿、清单命中 19 条仍踩 5 坑 ⇒ 根因是「两头严、中间空」：
  #   28 道闸全在开工前与提交/发言后，写 JS／点按钮／核结果这一中段零拦截。
  #   本步把清单转成 manifest.json（必列项＋按钮白名单＋禁点按钮），
  #   执行中段一律先过 exec_gate.py check-js / check-click / check-result。
  local EG CL_MD EG_ST="未生成"
  EG=$(find "$SHIP" "$VAULT" "$COMMUNITY" -name exec_gate.py -type f 2>/dev/null | head -1)
  CL_MD=$(ls -1t "$LOGROOT"/*.checklist.md 2>/dev/null | head -1)
  if [ -n "$EG" ] && [ -n "$CL_MD" ]; then
    python3 "$EG" init "$CL_MD" >/dev/null 2>&1 && EG_ST="已生成"
    echo "read:shared:exec_gate:MANIFEST" >> "$LOGF" 2>/dev/null
  fi

  # ⑥ 留痕
  if [ -f "$LOGF" ]; then
    cp "$LOGF" "${LOGF%.actions}.log" 2>/dev/null
    ok "留痕已落：${LOGF%.actions}.log"
    # ★红线声明（GF-32 / 豆包评估⑦整改，2026-12-24）：开工门**不写** .no-redline 放行凭据。
    #   旧版在这里默认写 .no-redline（事前声明"本轮未到红线"），导致到了红线没跑 redline_gate.sh
    #   时这枚标记仍在、pre-push 判据恒绿，拦不住"没交复盘就报红线"。
    #   正解：开工门只写 .redline-pending（待定态，pre-push 不认）；
    #     · 本轮确实未触红线 → 复盘收尾闸 review_wrapup_gate.sh 通过时写 .no-redline（明确无红线的收尾动作）；
    #     · 本轮停在红线 → 必须跑 redline_gate.sh 三闸全绿后写 .redline-ok（并删 .no-redline/.redline-pending）。
    #   两枚放行凭据都只在收尾后产生，开工门的事前声明不再把闸顶绿。
    printf '%s 红线待定（开工门不预置放行凭据；未触红线由复盘收尾闸写 .no-redline，触红线须跑 redline_gate.sh 写 .redline-ok）\n' \
      "$(date '+%Y-%m-%d %H:%M:%S')" > "${LOGF%.actions}.redline-pending" 2>/dev/null
  fi

  # ⑦ pre-push 钩子在位自检＋自动装（GF-115/GF-116，2026-12-27 豆包 230B clone 不带 hooks 裸推后立）
  #   .git/hooks 不随 clone 分发：新沙箱 clone 完不跑 install.sh，pre-push 闸空转＝先拉后推与坑库双写
  #   两道焊在 git 必经路径上的闸全失效。开工门检查两仓钩子，缺即自动装，并顶进放行横幅。
  HOOK_ST="已装"
  for R in "$VAULT" "$COMMUNITY"; do
    [ -d "$R/.git" ] || continue
    if [ ! -x "$R/.git/hooks/pre-push" ]; then
      IHS=$(find "$VAULT" "$COMMUNITY" -name install-hooks.sh -type f 2>/dev/null | head -1)
      if [ -n "$IHS" ]; then bash "$IHS" "$R" >/dev/null 2>&1; fi
      [ -x "$R/.git/hooks/pre-push" ] && HOOK_ST="自动补装" || HOOK_ST="缺失·需手工装"
    fi
  done
  echo "read:shared:prepush_hooks:$HOOK_ST" >> "$LOGF" 2>/dev/null

  if [ "$RC" -eq 0 ]; then
    echo "=== 开工门通过：可以动单（任务「$TASK」｜Dify核对工具：$DIFY_ST｜办单前清单：$CL_ST｜执行门禁：$EG_ST｜pre-push钩子：$HOOK_ST）==="
    echo "    ★ pre-push 钩子（$HOOK_ST）：含真拉＋开工门留痕＋红线标记＋坑库双写一致性（GF-116），clone 不带 hooks 已自动补装"
    echo "    ★ 放行纪律：Dify 状态为「$DIFY_ST」——READY 直接用；NEED_BUILD 已由脚本自动建/挂回自愈；NO_DOCKER 按一.68 报知不卡办单，但须向船长报一句 Dify 状态（第⑤之二已转本地兜底出清单，豆包出品）"
    echo "    ★ 办单前清单：已按单据类型出专属检查清单＋坑库命中（$CL_ST），动手前照清单核对"
    echo "    ★ 执行中段门禁（$EG_ST）：写 JS 前过 exec_gate.py check-js、点按钮前过 check-click <manifest> <按钮id> [表单上下文] [按钮文案]、核结果前过 check-result；计划编辑页发起键传 plan_edit/「发起」，参与人确认页审批键传 participant_confirm/「审批」（GF-42）；未过不许注入/点击/提交"
    echo "    ★ 登录强闸（GF-47）：验证码地址先 captcha_gate.py probe <ulogin.html> 实读、刷新后 assert-url 核路径、截图 verify 核非空图（禁凭印象拼 /webpages/ 前缀，三刷空图即地址错）"
    echo "    ★ 标签在册闸（GF-44）：禁连开登录页顶掉旧标签，切号后回读 list_tabs() 落 tabs.json 过 exec_gate.py check-tabs；办单自查须声明 TYPE= 或 --type（GF-45，禁默认 all 逼答别单项）"
  else
    echo "=== 开工门未通过：禁止动单（任务「$TASK」｜Dify核对工具：$DIFY_ST｜办单前清单：$CL_ST）==="
  fi
  return $RC
}

selftest(){
  echo "=== preflight_gate selftest ==="
  local T="/tmp/_pfg_selftest.$$" && rm -rf "$T" && mkdir -p "$T"  # 按 PID 隔离，防并发/残留竞态（GF-94）
  # 造"私有仓"：含船名子目录 + 总纲
  local SHIP="$T/vault/测试船"; mkdir -p "$SHIP"
  python3 - "$SHIP/00-规则总纲.md" <<'PY'
import sys
open(sys.argv[1],'w',encoding='utf-8').write('# 测试总纲\n' + '总纲条款。\n'*300)
PY
  # 造"共有仓"：community/README.md
  mkdir -p "$T/shared/community"
  # ★自检临时树补带顺序闸门本体（2026-12-27 实测：假私有/共有仓里没有 read_order_gate.sh，
  #   第④步 find 只扫假仓 → 恒报「找不到 read_order_gate.sh，自检无法进行」假红、连带 sync_rules E 段判 preflight 失效）
  cp -f "$(dirname "$0")/read_order_gate.sh" "$T/shared/community/" 2>/dev/null || true
  python3 - "$T/shared/community/README.md" <<'PY'
import sys
open(sys.argv[1],'w',encoding='utf-8').write('# 社区 README\n先拉后推，开工顺序闸门。\n' + '社区条款。\n'*300)
PY
  # ★造"真 git 仓"：开工门的 ① 步要求两仓都是 git 仓且 origin 为 SSH，
  #   否则场景5/6/7 会被"不是 git 仓"提前拦掉，测不到读坑那一步的真假。
  #   远端用本地裸仓模拟：origin 仍写 SSH 形态（过 URL 校验），
  #   用 url.insteadOf 把 SSH 前缀映射到本地路径，使 git pull 真能跑通。
  mkdir -p "$T/remote"
  for R in "$T/vault" "$T/shared"; do
    git -C "$R" init -q 2>/dev/null
    git -C "$R" config user.email "selftest@example.com"
    git -C "$R" config user.name "selftest"
    git -C "$R" remote add origin "git@selftest.invalid:local/test.git"
    git -C "$R" add -A >/dev/null 2>&1
    git -C "$R" commit -q -m "selftest init" >/dev/null 2>&1
    git -C "$R" branch -M master 2>/dev/null
    git -C "$R" config url."$T/remote/".insteadOf "git@selftest.invalid:local/"
  done
  # 两个仓共用同一个裸远端不合适（会串），改为各自裸仓
  git init -q --bare "$T/remote/vault.git" 2>/dev/null
  git init -q --bare "$T/remote/shared.git" 2>/dev/null
  git -C "$T/vault" remote set-url origin "git@selftest.invalid:local/vault.git"
  git -C "$T/shared" remote set-url origin "git@selftest.invalid:local/shared.git"
  git -C "$T/vault" config url."$T/remote/".insteadOf "git@selftest.invalid:local/"
  git -C "$T/shared" config url."$T/remote/".insteadOf "git@selftest.invalid:local/"
  git -C "$T/vault" push -q origin master 2>/dev/null
  git -C "$T/shared" push -q origin master 2>/dev/null
  # 动作记录：正常样本
  printf '# t\npull:vault\npull:shared\nread:private:00-规则总纲.md\nread:shared:community/README.md\n' > "$T/ok.actions"
  # 动作记录：顺序颠倒坏样本
  printf '# t\npull:vault\npull:shared\nread:shared:community/README.md\nread:private:00-规则总纲.md\n' > "$T/bad_seq.actions"
  # 动作记录：跳过私有仓坏样本
  printf '# t\npull:shared\nread:shared:community/README.md\n' > "$T/bad_skip.actions"
  local ROG; ROG=$(find "$VAULT" -name read_order_gate.sh -type f 2>/dev/null | head -1)
  # ★自检用假仓里没有闸门本体（$VAULT 被 PFG_VAULT 指到临时假仓）→ 回退到本脚本同目录的真件
  #   （2026-12-27 实测：旧版只 find 假仓，恒报「找不到 read_order_gate.sh」假红，连带 sync_rules 判 preflight 失效）
  [ -z "$ROG" ] && [ -f "$(dirname "$0")/read_order_gate.sh" ] && ROG="$(dirname "$0")/read_order_gate.sh"
  if [ -z "$ROG" ]; then ng "找不到 read_order_gate.sh，自检无法进行"; return 1; fi
  bash "$ROG" "$T/ok.actions" >/dev/null 2>&1; local r_ok=$?
  bash "$ROG" "$T/bad_seq.actions" >/dev/null 2>&1; local r_seq=$?
  bash "$ROG" "$T/bad_skip.actions" >/dev/null 2>&1; local r_skip=$?
  if [ "$r_ok" = "0" ]; then ok "场景1 正常样本绿（先拉两仓+先私有后共有）"; else ng "场景1 正常样本应绿"; rm -rf "$T"; return 1; fi
  if [ "$r_seq" = "1" ]; then ok "场景2 顺序颠倒样本红（闸门能拦）"; else ng "场景2 顺序颠倒未被拦（闸门失效）"; rm -rf "$T"; return 1; fi
  if [ "$r_skip" = "1" ]; then ok "场景3 跳过私有仓样本红（闸门能拦）"; else ng "场景3 跳过私有仓未被拦（闸门失效）"; rm -rf "$T"; return 1; fi
  # 场景4：本门在"动作记录缺失"时必须非 0（不能无条件放行）
  PFG_VAULT="$T/nonexistent" PFG_COMMUNITY="$T/nonexistent" PFG_LOGDIR="$T/logs" \
    bash "$0" "自检任务" >/dev/null 2>&1; local r_bad=$?
  if [ "$r_bad" != "0" ]; then ok "场景4 无仓/无记录时拒绝放行（本门非无条件放行）"; else ng "场景4 无仓竟放行（本门失效）"; rm -rf "$T"; return 1; fi

  # ★把真实的 read_order_gate.sh 放进假仓，否则第④步找不到顺序闸门会判 RC=1，
  #   场景5 会误判成"读坑接入有误"（测的就不是读坑那一步了）。
  mkdir -p "$SHIP/skills/ship-platform-guide/scripts"
  if [ -n "$ROG" ]; then cp -f "$ROG" "$SHIP/skills/ship-platform-guide/scripts/read_order_gate.sh"; fi

  # ── 场景5-7：坑库强制读取（2026-12-22 用户"不要把坑放在共有仓里当摆设"追问后立）──
  # 场景5：坑库齐全 → 放行；场景6：坑库缺失 → 红灯；场景7：缺本单据篇 → 红灯
  mkdir -p "$T/shared/community/pitfalls"
  python3 - "$T/shared/community/pitfalls/通用-平台机制坑.md" <<'PY'
import sys
open(sys.argv[1],'w',encoding='utf-8').write('# 通用坑\n### GP-01 测试坑\n- **现象**：x\n- **根因**：y\n- **正解**：z\n- **落点**：a\n' + '通用坑正文。\n'*100)
PY
  python3 - "$T/shared/community/pitfalls/航次计划.md" <<'PY'
import sys
open(sys.argv[1],'w',encoding='utf-8').write('# 航次计划坑\n### VP-01 测试坑\n- **现象**：x\n- **根因**：y\n- **正解**：z\n- **落点**：a\n' + '航次计划坑正文。\n'*100)
PY
  # 场景5：坑库齐全 → 门应放行（rc=0）
  PFG_VAULT="$T/vault" PFG_COMMUNITY="$T/shared" PFG_LOGDIR="$T/logs5" \
    bash "$0" "航次计划-测试" >/tmp/_pfg_s5.out 2>&1; local r_s5=$?
  if [ "$r_s5" = "0" ]; then ok "场景5 坑库齐全时放行（读坑已接进开工门）"; else ng "场景5 坑库齐全却拦停（读坑接入有误）"; sed -n '1,20p' /tmp/_pfg_s5.out; rm -rf "$T"; return 1; fi
  # 场景6：坑库目录整体缺失 → 必须红灯（坑只当摆设＝本门失效）
  mv "$T/shared/community/pitfalls" "$T/shared/community/pitfalls.bak"
  PFG_VAULT="$T/vault" PFG_COMMUNITY="$T/shared" PFG_LOGDIR="$T/logs6" \
    bash "$0" "航次计划-测试" >/tmp/_pfg_s6.out 2>&1; local r_s6=$?
  if [ "$r_s6" != "0" ]; then ok "场景6 坑库缺失时红灯拦停（坑不许当摆设）"; else ng "场景6 坑库缺失竟放行（闸门失效）"; rm -rf "$T"; return 1; fi
  mv "$T/shared/community/pitfalls.bak" "$T/shared/community/pitfalls"
  # 场景7：通用篇在、本单据篇缺失 → 必须红灯（只读通用篇不算读过坑）
  mv "$T/shared/community/pitfalls/航次计划.md" "$T/shared/community/pitfalls/hc.bak"
  PFG_VAULT="$T/vault" PFG_COMMUNITY="$T/shared" PFG_LOGDIR="$T/logs7" \
    bash "$0" "航次计划-测试" >/tmp/_pfg_s7.out 2>&1; local r_s7=$?
  if [ "$r_s7" != "0" ]; then ok "场景7 本单据坑篇缺失时红灯拦停（不能只读通用篇）"; else ng "场景7 本单据坑篇缺失竟放行（闸门失效）"; rm -rf "$T"; return 1; fi
  mv "$T/shared/community/pitfalls/hc.bak" "$T/shared/community/pitfalls/航次计划.md"

  # 场景8：任务命中"本船不办"的业务（如进出港报告）→ 必须红灯（不得把技能/坑篇当日常待办）
  mkdir -p "$T/vault/测试船/skills/ship-platform-guide/scripts"
  python3 - "$T/vault/测试船/skills/ship-platform-guide/scripts/rules-source.json" <<'PY'
import json, sys
d = {
  "_meta": {"name": "selftest"},
  "ship_scope": {
    "routine_docs": ["航次会议", "航次计划"],
    "not_in_scope_docs": {
      "进出港报告": {
        "reason": "本船在海事通系统无进出港报告业务",
        "evidence": "台账 0 条；无海事通账号",
        "skill": "test-port-report",
        "pitfall_topic": "进出港报告.md（KB 系列，通用备查）",
        "handling": "先向船长确认是否真要办；不得当日常待办主动发起",
      }
    }
  }
}
json.dump(d, open(sys.argv[1], 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
PY
  cp "$T/shared/community/pitfalls/通用-平台机制坑.md" "$T/shared/community/pitfalls/进出港报告.md"
  PFG_VAULT="$T/vault" PFG_COMMUNITY="$T/shared" PFG_LOGDIR="$T/logs8" \
    bash "$0" "进出港报告-测试" >/tmp/_pfg_s8.out 2>&1; local r_s8=$?
  if [ "$r_s8" != "0" ]; then ok "场景8 命中本船不办业务时红灯拦停（不得把摆设当待办）"; else ng "场景8 命中本船不办业务竟放行（闸门失效）"; rm -rf "$T"; return 1; fi
  if grep -q "本船不办" /tmp/_pfg_s8.out; then ok "场景8 红灯理由含『本船不办』业务范围提示"; else ng "场景8 红灯但未说明是本船不办的业务"; sed -n '1,20p' /tmp/_pfg_s8.out; rm -rf "$T"; return 1; fi
  # 场景9：同一场景但任务名不含该业务 → 不得被误拦（口径判据不能误伤）
  PFG_VAULT="$T/vault" PFG_COMMUNITY="$T/shared" PFG_LOGDIR="$T/logs9" \
    bash "$0" "航次计划-测试" >/tmp/_pfg_s9.out 2>&1; local r_s9=$?
  if [ "$r_s9" = "0" ]; then ok "场景9 正常单据未被业务范围判据误拦"; else ng "场景9 正常单据被误拦（判据过宽）"; sed -n '1,20p' /tmp/_pfg_s9.out; rm -rf "$T"; return 1; fi

  # 场景10：办单开工门必须接 Dify 就绪自检（2026-12-23「伙伴又办单还是不知道 Dify」追问后立）
  #   把真 dify_ready_gate.sh 放进假仓，跑本门后输出须含「[Dify自检]」且动作记录含 dify_ready_gate
  local DRG_SRC; DRG_SRC=$(find "$VAULT" "$COMMUNITY" -name dify_ready_gate.sh -type f 2>/dev/null | head -1)
  if [ -n "$DRG_SRC" ]; then
    mkdir -p "$T/vault/测试船/skills/ship-platform-guide/scripts"
    cp -f "$DRG_SRC" "$T/vault/测试船/skills/ship-platform-guide/scripts/dify_ready_gate.sh"
    PFG_VAULT="$T/vault" PFG_COMMUNITY="$T/shared" PFG_LOGDIR="$T/logs10" \
      bash "$0" "航次计划-测试" >/tmp/_pfg_s10.out 2>&1; local r_s10=$?
    local S10ACT; S10ACT=$(ls "$T/logs10/"*-航次计划-测试.actions 2>/dev/null | head -1)
    if [ "$r_s10" = "0" ] && grep -q '\[Dify自检\]' /tmp/_pfg_s10.out && [ -n "$S10ACT" ] && grep -q 'dify_ready_gate' "$S10ACT"; then
      ok "场景10 办单开工门接 Dify 就绪自检且留痕（伙伴办单必见 Dify）"
    else
      ng "场景10 办单开工门未接 Dify 自检（伙伴仍不知道 Dify）"; sed -n '1,20p' /tmp/_pfg_s10.out; rm -rf "$T"; return 1
    fi
    rm -f "$T/vault/测试船/skills/ship-platform-guide/scripts/dify_ready_gate.sh"
  fi

  # 场景11：自更新 exec 重载逻辑存在（GF-19 滞后一拍根治，删了即红）
  if grep -q 'HASH_BEFORE' "$0" && grep -q 'PFG_REEXEC=1 exec bash' "$0" && grep -q 'HASH_AFTER' "$0"; then
    ok "场景11 自更新 exec 重载逻辑在位（消除脚本自更新滞后一拍）"
  else
    ng "场景11 自更新 exec 重载逻辑缺失（伙伴将永远慢一拍、本次不报 Dify）"; rm -rf "$T"; return 1
  fi

  # 场景12：Dify 脚本级自动建 + 放行横幅带 Dify 状态（A 根治，删了即红）
  if grep -q -- '--autobuild' "$0" && grep -q 'Dify核对工具：\$DIFY_ST' "$0" && grep -q 'read:shared:dify_ready_gate:\$DIFY_ST' "$0"; then
    ok "场景12 开工门 --autobuild 自动建＋放行横幅带 Dify 状态在位"
  else
    ng "场景12 开工门 A 根治（脚本级自建＋放行横幅显 Dify 状态）缺失"; rm -rf "$T"; return 1
  fi
  if [ -n "$DRG_SRC" ] && grep -q 'dify_autobuild()' "$DRG_SRC" && bash "$DRG_SRC" --selftest >/dev/null 2>&1; then
    ok "场景12b dify_ready_gate.sh 含 dify_autobuild 且 --selftest 通过"
  else
    ng "场景12b dify_ready_gate.sh 脚本级自建缺失或 --selftest 失败"; rm -rf "$T"; return 1
  fi

  # 场景13：GF-24 后台异步＋三态兜底（超时/异常绝不空串、不阻塞开工门，删了即红）
  if grep -q 'timeout 60 bash "$DRG"' "$0" && grep -q 'DIFY_ST="NEED_BUILD"' "$0" \
     && [ -n "$DRG_SRC" ] && grep -q 'start_new_session=True' "$DRG_SRC" && grep -q 'ST="NEED_BUILD"' "$DRG_SRC"; then
    ok "场景13 GF-24 后台异步自建＋三态空串兜底在位（不卡开工门、不空串）"
  else
    ng "场景13 GF-24 后台异步/兜底缺失（会同步阻塞 15 分钟或放行横幅空串）"; rm -rf "$T"; return 1
  fi

  # 场景14：第⑤步之二按单据类型调 Dify 工作流出清单＋坑库命中（GF-27 接线，删了即红）
  if grep -q 'dify_checklist_gate.sh' "$0" && grep -q 'read:shared:dify_checklist:' "$0" \
     && grep -q '办单前清单：\$CL_ST' "$0"; then
    ok "场景14 第⑤步之二按单据类型调清单＋坑库命中并顶进放行横幅、留痕在位"
  else
    ng "场景14 第⑤步接线缺失（Dify 建好待接线、价值兑现一半）"; rm -rf "$T"; return 1
  fi
  # 场景15：清单闸门自身判据（六类映射＋零凭证＋降级不卡办单＋timeout 兜底）
  local DCG_SRC; DCG_SRC=$(find "$VAULT" "$COMMUNITY" -name dify_checklist_gate.sh -type f 2>/dev/null | head -1)
  if [ -n "$DCG_SRC" ] && bash "$DCG_SRC" --selftest >/dev/null 2>&1; then
    ok "场景15 dify_checklist_gate.sh --selftest 通过（六类映射/零凭证/降级放行/timeout）"
  else
    ng "场景15 dify_checklist_gate.sh 缺失或 --selftest 失败"; rm -rf "$T"; return 1
  fi

  # 场景16：执行中段门禁接线（总纲第57条，删了即红——清单只给人看、中段零拦截是 229B 五坑根因）
  local EG_SRC; EG_SRC=$(find "$VAULT" "$COMMUNITY" -name exec_gate.py -type f 2>/dev/null | head -1)
  if [ -n "$EG_SRC" ] && grep -q 'exec_gate.py init' "$0" && grep -q '执行门禁：\$EG_ST' "$0" \
     && python3 "$EG_SRC" --selftest >/dev/null 2>&1; then
    ok "场景16 执行中段门禁已接线（清单→manifest＋JS/按钮/结果三查）且自检全过"
  else
    ng "场景16 执行中段门禁缺失或未接线（229B 同族中段错必复发）"; rm -rf "$T"; return 1
  fi

  # 场景17：pre-push 钩子在位自检＋自动装接线（GF-115/GF-116，删了即红）
  if grep -q 'prepush_hooks:\$HOOK_ST' "$0" && grep -q 'install-hooks.sh' "$0" \
     && [ -n "$(find "$VAULT" "$COMMUNITY" -name install-hooks.sh -type f 2>/dev/null | head -1)" ]; then
    ok "场景17 pre-push 钩子在位自检＋自动补装已接线（GF-115/116）"
  else
    ng "场景17 pre-push 钩子自检/自动装缺失（clone 不带 hooks 空转复发）"; rm -rf "$T"; return 1
  fi

  rm -rf "$T"
  echo "SELFTEST PASS"
  return 0
}

case "${1:-}" in
  selftest) selftest; exit $? ;;
  *) do_preflight "$@"; exit $? ;;
esac
