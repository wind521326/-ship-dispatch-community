#!/bin/bash
# 开工补推脚本（2026-12-17 用户定：改规则当场推 + 开工补推，两层零额外积分；
# 2026-12-24 口径更新：船长单独给本助手建的码云巡检定时任务只对本助手有效，不改全体伙伴两层机制）
# 职责：检测两仓是否有"本地已改动但未推"的内容；有则先过自检闸门、全绿才补推，红则停下报警不推（防半成品）。
# 无改动秒退（省时省积分）。以普通操作人员视角：只做先拉后推，绝不 --force。
# 由 update.sh pull 在开工同步末尾调用；也可单独 bash auto_push.sh 手动触发。
set -u
source "$(dirname "${BASH_SOURCE[0]}")/lib_path.sh"
ROOT="$(resolve_pkg_root)"
# resolve_pkg_root 在双仓布局下返回船名子目录（真相源），不是 git 仓根；
# 补推检测必须锚到真实 git 仓根，否则 git status 恒报 NOREPO、开工补推形同虚设。
GITROOT="$(git -C "$ROOT" rev-parse --show-toplevel 2>/dev/null || echo "$ROOT")"
# 共有仓动态探测（★2026-12-21 修：原写死 /workspace/ship-dispatch-shared，
# 实测该远端 404、现行权威名是 ship-dispatch-community → 推仓时找不到共有仓）
SHARED=""
# 按 remote 指向真正的共享仓优先（防生成的干净仓/旧副本抢占候选名导致推错仓）
for CAND in /workspace/ship-dispatch-community /workspace/ship-dispatch-public /workspace/ship-dispatch-shared; do
  [ -d "$CAND/.git" ] || continue
  R=$(git -C "$CAND" remote get-url origin 2>/dev/null || true)
  case "$R" in *ship-dispatch-community*) SHARED="$CAND"; break;; esac
done
# 兜底：无 remote 命中时取有 remote 的那个干净仓
if [ -z "$SHARED" ]; then
  for CAND in /workspace/ship-dispatch-community /workspace/ship-dispatch-public /workspace/ship-dispatch-shared; do
    [ -d "$CAND/.git" ] && git -C "$CAND" remote get-url origin >/dev/null 2>&1 && { SHARED="$CAND"; break; }
  done
fi
[ -n "$SHARED" ] || SHARED="/workspace/ship-dispatch-community"
SCRIPTS="$ROOT/skills/ship-platform-guide/scripts"
ok(){ echo "  ✅ $1"; }
ng(){ echo "  ❌ $1"; }

echo "=== 开工补推检测（本地已改动未推内容 → 自检 → 补推）==="

# 检测单仓是否有待推内容：未提交改动(dirty) 或 本地领先远端(ahead)
# 返回 0=有待推 1=干净；结果存入全局 V_DIRTY V_AHEAD
need_push(){
  local D="$1"
  V_DIRTY=0; V_AHEAD=0   # 先初始化：NOREPO 早退时调用方读 $V_DIRTY 不触发 set -u unbound variable
  [ -d "$D/.git" ] || { echo "NOREPO"; return 1; }
  V_DIRTY=$(git -C "$D" status --porcelain 2>/dev/null | wc -l)
  V_AHEAD=$(git -C "$D" rev-list --count origin/master..HEAD 2>/dev/null || echo 0)
  if [ "$V_DIRTY" -gt 0 ] || [ "$V_AHEAD" -gt 0 ]; then return 0; else return 1; fi
}

# 自检闸门：crosscheck 口径一致 + fix_guard 整改落地 + shared 实名残留。全绿返回0
gate_check(){
  local rc=0
  if python3 "$SCRIPTS/crosscheck.py" >/tmp/ap_cc.out 2>&1; then
    ok "crosscheck 口径一致"
  else
    ng "crosscheck 口径冲突（疑似半成品），停止补推"; cat /tmp/ap_cc.out; rc=1
  fi
  if python3 "$SCRIPTS/fix_guard.py" verify >/tmp/ap_fg.out 2>&1; then
    ok "fix_guard 整改落地核验通过"
  else
    ng "fix_guard 整改漏项，停止补推"; cat /tmp/ap_fg.out; rc=1
  fi
  # 双写一致性（剥船名前缀＋按基名集合比对，脚本在公开仓 tools/、零实名）
  if [ -f "$SHARED/community/tools/dual_write_parity.py" ]; then
    if python3 "$SHARED/community/tools/dual_write_parity.py" --check-core >/tmp/ap_dw.out 2>&1; then
      ok "双写一致性核心基名齐全"
    else
      ng "双写一致性核心基名缺失，停止补推"; cat /tmp/ap_dw.out; rc=1
    fi
  fi
  leak=$(grep -rEo '{{船长}}|{{大副}}|{{轮机长}}|{{大管轮}}|{{船名}}|{{身份证号}}' "$SHARED" --exclude-dir=.git 2>/dev/null | wc -l)
  if [ "$leak" -eq 0 ]; then ok "shared 无实名残留"
  else ng "shared 实名残留 $leak 处，停止补推"; rc=1; fi
  # A路线公共共写闸门：实名/密码残留全清单扫描（含明文密码，比上面 grep 更严）
  if python3 "$SCRIPTS/shared_guard.py" check >/tmp/ap_sg.out 2>&1; then
    ok "公共仓共写闸门通过"
  else
    ng "公共仓共写闸门红（实名/密码残留），停止补推"; cat /tmp/ap_sg.out; rc=1
  fi
  return $rc
}

# 先检测两仓，都干净就秒退（各自结果立即存独立变量，避免被第二次检测覆盖）
need_push "$GITROOT"; vp=$?; VD=$V_DIRTY; VA=$V_AHEAD
need_push "$SHARED";  sp=$?; SD=$V_DIRTY; SA=$V_AHEAD
if [ "$vp" -eq 1 ] && [ "$sp" -eq 1 ]; then
  echo "  ✅ 两仓均无本地未推改动，跳过补推（零耗时零积分）"
  exit 0
fi

echo "  检测到待推：vault=$( [ "$vp" -eq 0 ] && echo "dirty=$VD ahead=$VA" || echo 无 )；shared=$( [ "$sp" -eq 0 ] && echo "dirty=$SD ahead=$SA" || echo 无 )"
echo "[闸门] 推送前自检（红则停、不推半成品）"
if ! gate_check; then
  echo "  ⚠️ 自检未全绿：暂停补推，改动留在本地，请{{船长}}船长定夺（绝不推半成品）。"
  exit 2
fi
ok "自检全绿，允许补推"

# 推 vault：先拉（冲突取并集、禁force）→ commit → push
if [ "$vp" -eq 0 ]; then
  echo "[vault] 先拉后推"
  git -C "$ROOT" config user.name "{{船长}}" 2>/dev/null || true
  git -C "$ROOT" config user.email "{{Gitee用户名}}@users.noreply.gitee.com" 2>/dev/null || true
  if ! git -C "$ROOT" pull --ff-only origin master >/tmp/ap_vpull.log 2>&1; then
    ng "vault 拉取冲突/失败，停止（严禁 --force）"; cat /tmp/ap_vpull.log; exit 3
  fi
  if [ "$VD" -gt 0 ]; then
    git -C "$ROOT" add -A && git -C "$ROOT" commit -q -m "开工补推：本地改动自检全绿（$(date +%Y%m%d-%H%M)）" >/dev/null 2>&1 || { ng "vault 提交失败"; exit 3; }
  fi
  if git -C "$ROOT" push origin master >/tmp/ap_vpush.log 2>&1; then
    ok "vault 已补推（HEAD=$(git -C "$ROOT" rev-parse --short HEAD)）"
  else
    ng "vault 推送失败"; cat /tmp/ap_vpush.log; exit 3
  fi
fi

# 推 shared：复用 publish_assets.sh（含 gen_desens 重生成 + 泄露扫描 + 先拉后推 + 实名核）
if [ "$sp" -eq 0 ]; then
  echo "[shared] 复用 publish_assets.sh 补推"
  if bash "$SCRIPTS/publish_assets.sh" >/tmp/ap_spub.out 2>&1; then
    ok "shared 已补推（$(tail -2 /tmp/ap_spub.out | head -1)）"
  else
    ng "shared 补推失败"; tail -20 /tmp/ap_spub.out; exit 3
  fi
fi

echo "=== 补推完成，两仓已对齐远端 ==="
exit 0
