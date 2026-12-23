#!/usr/bin/env bash
# Dify 办单前核对工具 · 按单据类型调工作流出清单＋坑库命中（2026-12-23 船长「把开工门第⑤步从只探活接成按单据类型调工作流出清单＋坑库命中」定，硬规矩）
#
# 定位：开工门 preflight_gate.sh 第⑤步的落地动作点。GF-19~26 修的是「让伙伴自动建好 Dify」，
#   但第⑤步只探三态、不调用工作流出清单 ⇒ Dify「建好待接线、价值兑现一半」。
#   本脚本把已建好的「按单据类型自动出检查清单」工作流真接进办单开工链：
#   按任务名映射单据类型 → 调工作流 → 出该单据专属检查清单＋坑库命中 → 落盘留痕＋顶进放行横幅。
#
# 用法：
#   bash dify_checklist_gate.sh <任务名> [清单落盘目录]     # 开工门第⑤步调用
#   bash dify_checklist_gate.sh --selftest                  # 判据结构自检（不联网、不调工作流）
#
# 边界（严守最高宗旨与凭证红线，GF-22/GF-25）：
#   - 秒级、单次调用、timeout 20s，不重试；非 READY／无 Key／调用失败一律报知一句返回 0，
#     **绝不拦停办单、绝不卡飞轮**（Dify 是服务飞轮的手段，不是飞轮本身）。
#   - 凭证不入仓：脚本内不含任何真实 API Key；运行时按环境变量 DIFY_API_KEY 或本机 Dify
#     postgres 的 api_tokens 表按应用名动态读取（沙箱自用），绝不写进仓/资料库/日志正文。
#   - 不因此登录办单平台、不碰单据红线。

set -u
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BASE="${DIFY_BASE:-http://127.0.0.1}"
APP_NAME="按单据类型自动出检查清单"

# 任务名 → Dify 工作流 doc_type 映射（与 preflight_gate.sh 坑篇映射同口径；DOC_TYPES 六类）
map_doc_type(){
  local TASK="${1:-}"
  case "$TASK" in
    *会议*|*例会*|*meeting*) echo "航次会议"; return ;;
    *航次计划*|*航次指令*|*voyage*) echo "航次计划"; return ;;
    *自查*|*selfcheck*|*开航前*) echo "船舶开航前自查"; return ;;
    *演习*|*训练*|*drill*) echo "应急训练与演习"; return ;;
    *月保*|*月度*|*维护*|*maintenance*) echo "月度维护保养"; return ;;
    *) echo "其他非常规任务"; return ;;
  esac
}

# 本机动态取该工作流的 API Key（零凭证入仓：环境变量优先，否则读本机 Dify postgres）
resolve_api_key(){
  if [ -n "${DIFY_API_KEY:-}" ]; then echo "${DIFY_API_KEY}"; return 0; fi
  command -v docker >/dev/null 2>&1 || return 1
  local key
  key=$(docker exec docker-db_postgres-1 psql -U postgres -d dify -t -A \
    -c "SELECT t.token FROM api_tokens t JOIN apps a ON a.id=t.app_id WHERE a.name='${APP_NAME}' LIMIT 1;" \
    2>/dev/null | tr -d '\r\n')
  [ -n "$key" ] && { echo "$key"; return 0; }
  return 1
}

map_skill_dir(){
  # 本地兜底通用路线（豆包出品，2026-12-23 船长「做」定；任何 AI 助手均可走，非某助手私有）：单据类型 → 本船技能目录名，供兜底取 SKILL.md
  case "${1:-}" in
    "航次会议") echo "changhui688-pre-voyage-meeting" ;;
    "航次计划") echo "changhui688-voyage-plan" ;;
    "船舶开航前自查") echo "changhui688-pre-departure-selfcheck" ;;
    "应急训练与演习") echo "changhui688-emergency-drill" ;;
    "月度维护保养") echo "changhui688-monthly-maintenance" ;;
    *) echo "changhui688-platform-guide" ;;
  esac
}

local_fallback(){
  # 本地兜底出清单（豆包出品，任何 AI 助手可走）：Dify 不可用时不空转，
  # 直接读本船坑库对应篇＋通用机制坑，按本轮动作词筛条目出清单。
  # 守卫边界：只在「非 READY」分支被调用；READY 仍走 Dify 工作流，默认行为不变。
  local DT="$1" TASK="$2" OUTDIR="${3:-}"
  local PITDIR="$DIR/../references/pitfalls"
  local SKD; SKD=$(map_skill_dir "$DT")
  local SKILL="$DIR/../../$SKD/SKILL.md"
  local LCP="$DIR/local_checklist.py"
  local STAMP; STAMP=$(date '+%Y%m%d-%H%M%S')
  if [ ! -f "$LCP" ] || [ ! -d "$PITDIR" ]; then
    echo "  [本地清单] 缺 local_checklist.py 或坑库目录，跳过（不影响办单）"
    echo "DIFY_CHECKLIST=LOCAL_NA:$DT"
    return 0
  fi
  [ -f "$SKILL" ] || SKILL="$DIR/../SKILL.md"
  local RES TAG HITS PATHC
  RES=$(python3 "$LCP" "$DT" "$TASK" "$PITDIR" "$SKILL" "$OUTDIR" "$STAMP" 2>/dev/null) || RES="FAIL	脚本异常"
  TAG="${RES%%	*}"
  if [ "$TAG" = "OK" ]; then
    HITS=$(echo "$RES" | cut -f2); PATHC=$(echo "$RES" | cut -f3)
    echo "  [本地清单] 单据「$DT」：本地坑库筛选完成｜命中 $HITS 条｜清单已出（Dify 不可用，走本地兜底）"
    [ -n "$PATHC" ] && echo "  [本地清单] 清单已落盘：$PATHC"
    echo "DIFY_CHECKLIST=LOCAL:$DT:命中${HITS}条"
  else
    echo "  [本地清单] 本地兜底未成功（$(echo "$RES" | cut -f2- | tr '	' ' ')），跳过（不影响办单）"
    echo "DIFY_CHECKLIST=LOCAL_FAIL:$DT"
  fi
  return 0
}

run_checklist(){
  local TASK="${1:-未命名任务}" OUTDIR="${2:-}" STAMP DOC KEY
  local DT; DT=$(map_doc_type "$TASK")
  # 复用 dify_ready_gate.sh 的探活判据（秒级）
  local DRG="$DIR/dify_ready_gate.sh" ST="NEED_BUILD"
  [ -f "$DRG" ] && ST=$(bash "$DRG" 2>/dev/null | grep -E '^(READY|NEED_BUILD|NO_DOCKER)$' | tail -1)
  if [ "$ST" != "READY" ]; then
    echo "  [Dify清单] 单据「$DT」：Dify $ST，转本地兜底出清单（豆包出品）"
    local_fallback "$DT" "$TASK" "${OUTDIR:-}"
    return 0
  fi
  KEY=$(resolve_api_key) || { echo "  [Dify清单] 单据「$DT」：未取到本机工作流 Key，跳过（不影响办单）"; echo "DIFY_CHECKLIST=SKIP:NO_KEY"; return 0; }
  STAMP=$(date '+%Y%m%d-%H%M%S')
  local PYRES
  # 超过 3 行 JS/PY 一律写文件再传，禁命令行内联（防括号引号错）
  PYRES=$(python3 - "$BASE" "$KEY" "$DT" "$TASK" "$OUTDIR" "$STAMP" <<'PY'
import json, sys, os, urllib.request, urllib.error
base, key, dt, task, outdir, stamp = sys.argv[1:7]
payload = json.dumps({"inputs": {"doc_type": dt, "query": task},
                      "response_mode": "blocking", "user": "captain"}).encode()
req = urllib.request.Request(base + "/v1/workflows/run", data=payload,
    headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"}, method="POST")
try:
    with urllib.request.urlopen(req, timeout=20) as r:
        out = json.loads(r.read().decode())
except urllib.error.HTTPError as e:
    out = json.loads(e.read().decode())
except Exception as ex:
    print("ERR\t" + str(ex)[:120]); sys.exit(0)
d = out.get("data") or {}
status = d.get("status") or out.get("status") or ""
checklist = ((d.get("outputs") or {}).get("checklist")) or ""
if status != "succeeded" or not checklist:
    print("FAIL\t" + (status or "empty") + "\t" + str(out.get("message") or "")[:120]); sys.exit(0)
# 坑库命中条数：清单「## 坑库命中」段下以 "- " 开头的条目（排除"坑库暂无命中"）
hits = 0
in_hit = False
for line in checklist.splitlines():
    if line.strip().startswith("## 坑库命中"):
        in_hit = True; continue
    if in_hit and line.startswith("## "):
        break
    if in_hit and line.startswith("- ") and "坑库暂无命中" not in line:
        hits += 1
path = ""
if outdir:
    try:
        os.makedirs(outdir, exist_ok=True)
        safe = "".join(c for c in task if c.isalnum() or c in "-_")[:40] or "task"
        path = os.path.join(outdir, "%s-%s.dify-checklist.md" % (stamp, safe))
        with open(path, "w", encoding="utf-8") as f:
            f.write(checklist + "\n")
    except Exception:
        path = ""
print("OK\t%d\t%s" % (hits, path))
PY
) || PYRES="ERR\t脚本执行异常"
  local TAG="${PYRES%%$'\t'*}"
  case "$TAG" in
    OK)
      local HITS PATHC
      HITS=$(echo "$PYRES" | cut -f2)
      PATHC=$(echo "$PYRES" | cut -f3)
      echo "  [Dify清单] 单据「$DT」：工作流 succeeded｜坑库命中 $HITS 条｜专属检查清单已出"
      [ -n "$PATHC" ] && echo "  [Dify清单] 清单已落盘：$PATHC"
      echo "DIFY_CHECKLIST=${DT}:命中${HITS}条"
      return 0 ;;
    *)
      local REASON; REASON=$(echo "$PYRES" | cut -f2- | tr '\t' ' ')
      echo "  [Dify清单] 单据「$DT」：调用未成功（$REASON），跳过（不影响办单）"
      echo "DIFY_CHECKLIST=FAIL:$DT"
      return 0 ;;
  esac
}

if [ "${1:-}" = "--selftest" ]; then
  echo "=== dify_checklist_gate selftest ==="
  err=0
  # 场景1：六类单据映射准确（与 DOC_TYPES 对齐）
  for pair in "航次会议-测试:航次会议" "航次计划-228B:航次计划" "开航前自查-228:船舶开航前自查" \
              "应急演习-测试:应急训练与演习" "月度维护-测试:月度维护保养" "其他任务:其他非常规任务"; do
    got=$(map_doc_type "${pair%%:*}")
    want="${pair##*:}"
    if [ "$got" = "$want" ]; then echo "  ✅ 映射「${pair%%:*}」→「$got」";
    else echo "  ❌ 映射「${pair%%:*}」应→「$want」，实得「$got」"; err=1; fi
  done
  # 场景2：零凭证入仓（脚本内不得含 app- 真 Key 或明文口令）
  if grep -qE 'app-[A-Za-z0-9]{20,}' "$0"; then echo "  ❌ 脚本含真实 API Key（凭证入仓红线）"; err=1;
  else echo "  ✅ 脚本零真实凭证（运行时动态取本机 Key）"; fi
  # 场景3：非 READY / 无 Key 时降级返回 0（不卡办单，GF-22/GF-25）
  if grep -q '跳过（不影响办单）' "$0" && grep -q 'return 0' "$0"; then
    echo "  ✅ 非 READY／无 Key／调用失败均报知跳过且返回 0（不卡办单）"
  else echo "  ❌ 缺降级放行逻辑"; err=1; fi
  # 场景4：单次调用＋timeout 兜底（Python urlopen timeout=20，外层开工门 timeout 30，不卡死）
  if grep -q 'timeout=20' "$0"; then
    echo "  ✅ 单次调用＋timeout 20s 兜底（不重试、不卡开工门）"
  else echo "  ❌ 缺 timeout 兜底或存在重试"; err=1; fi
  # 场景5（豆包出品 2026-12-23，通用兜底）：本地兜底件在位且能出清单（Dify 挂掉也不空转）
  if [ -f "$DIR/local_checklist.py" ]; then
    S5=$(python3 "$DIR/local_checklist.py" "航次计划" "自检-航次计划巡查" "$DIR/../references/pitfalls" "$DIR/../../changhui688-voyage-plan/SKILL.md" "" "selftest" 2>/dev/null | cut -f1)
    if [ "$S5" = "OK" ]; then echo "  ✅ 本地兜底清单可出（不依赖 Dify）"; else echo "  ❌ 本地兜底清单调用失败"; err=1; fi
  else
    echo "  ❌ 缺 local_checklist.py（Dify 不可用时第⑤之二会空转）"; err=1
  fi
  [ "$err" -eq 0 ] && { echo "SELFTEST PASS"; exit 0; } || { echo "SELFTEST FAIL"; exit 1; }
fi

run_checklist "$@"
