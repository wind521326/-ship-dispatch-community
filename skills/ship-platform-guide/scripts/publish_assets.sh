#!/bin/bash
# 纯双仓发布脚本（2026-12-17 用户"停资料库 zip、改纯双仓"定，取代原打 zip 上传资料库版）
# 真相源 /workspace/{{船名}}规则包（vault 私有仓）→ 联动自检 → gen_desens 直接重生成到 shared 仓（保留 .git）
# → 先拉后推 shared。脱敏包与跨平台包两包"合体"在 shared 仓：根=脱敏通用包、assets/install-pack+platform-migration=跨平台层。
# 实名包/接手包不再产出、不再上传资料库；新伙伴 git clone 两仓接手。
# 触发：改完真相源后同任务内自动跑（长期授权免征询），不需用户再说"跑"。
set -e
source "$(dirname "${BASH_SOURCE[0]}")/lib_path.sh"
ROOT="$(resolve_pkg_root)"
SCRIPTS="$ROOT/skills/ship-platform-guide/scripts"
# 共有仓动态探测（★2026-12-21 修：原写死 /workspace/ship-dispatch-shared，
# 实测该远端 404、现行权威名是 ship-dispatch-community → 发布推不到真仓）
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
GEN="$SCRIPTS/gen_desens.py"
pass=0; fail=0
ok(){ echo "  ✅ $1"; pass=$((pass+1)); }
ng(){ echo "  ❌ $1"; fail=$((fail+1)); }
warn(){ echo "  ⚠️  $1"; }

echo "=== 纯双仓发布（真相源=$ROOT → shared=$SHARED）==="

echo "[1/5] 联动自检（sync_rules.sh：启动记忆联动+脱敏/跨平台包重生成+全套闸门）"
if bash "$SCRIPTS/sync_rules.sh" >/tmp/_pub_sync.out 2>&1; then
  ok "联动自检通过：$(tail -1 /tmp/_pub_sync.out)"
else
  ng "联动自检失败，终止发布"; tail -30 /tmp/_pub_sync.out; exit 1
fi

echo "[2/5] 检查 shared 仓就位"
[ -d "$SHARED/.git" ] || { ng "shared 仓未 clone：$SHARED"; exit 1; }
ok "shared 仓就位（$(git -C "$SHARED" rev-parse --short HEAD)）"

echo "[3/5] 先拉 shared（多账号共写防覆盖；冲突取并集、严禁 --force）"
sdirty=$(git -C "$SHARED" status --porcelain 2>/dev/null | wc -l)
if [ "$sdirty" -gt 0 ]; then
  ng "shared 工作区有 $sdirty 项未提交改动，先不拉（避免混合两版）；请先提交或清理"; exit 1
fi
if git -C "$SHARED" pull --ff-only origin master >/tmp/_pub_shared_pull.log 2>&1; then
  ok "shared 已拉远端最新（$(git -C "$SHARED" rev-parse --short HEAD)）"
else
  if grep -qiE 'conflict|diverging|non-fast-forward' /tmp/_pub_shared_pull.log 2>/dev/null; then
    ng "shared 拉取遇冲突/分叉：必须人工取并集（严禁 --force）；详见 /tmp/_pub_shared_pull.log"; exit 1
  else
    ok "shared 拉取无更新或远端暂不可达，继续本地生成（详见 /tmp/_pub_shared_pull.log）"
  fi
fi

echo "[4/5] gen_desens 重生成到 shared 仓（A路线公共共写保护：pre 备份 → 重建 → post 恢复）"
# A路线（2026-12-18 shared 升公共真相源）：整包重建会冲掉各公司写在 shared 的公共规则。
# pre 先备份公共改动、判定哪些文件被外部改过；重建后 post 把这些文件恢复回去，绝不覆盖公共贡献。
# 边界：publish 是本船维护者专用（重建脱敏包），各公司只在 community/ 写规则后普通 git push，不跑本脚本。
# 各公司脱敏包内不含 shared_guard.py（含实名清单，不外发）；若误跑本脚本则优雅停，不硬报错。
if [ -f "$SCRIPTS/shared_guard.py" ]; then
  python3 "$SCRIPTS/shared_guard.py" pre 2>&1 | sed 's/^/     /'
  [ "${PIPESTATUS[0]}" -eq 0 ] && ok "公共共写保护 pre 已备份" || { ng "公共共写保护 pre 失败，终止发布"; exit 1; }
  GUARD_ON=1
else
  warn "公共共写保护脚本不在本包（各公司脱敏包正常现象）；publish 仅本船维护者用，各公司请只在 community/ 写规则后 git push"
  GUARD_ON=0
fi
GEN_OUT=$(python3 "$GEN" --out "$SHARED" 2>&1); GEN_RC=$?
echo "$GEN_OUT" | sed 's/^/     /'
[ "$GEN_RC" -eq 0 ] && ok "脱敏包+跨平台层重生成到 shared、泄露扫描通过" || { ng "生成失败(rc=$GEN_RC)或有实名残留，禁止提交"; exit 1; }
if [ "$GUARD_ON" -eq 1 ]; then
  # post 恢复外部改过的公共文件 + 重写 manifest + 公共仓闸门扫描
  POST_OUT=$(python3 "$SCRIPTS/shared_guard.py" post 2>&1); POST_RC=$?
  echo "$POST_OUT" | sed 's/^/     /'
  [ "$POST_RC" -eq 0 ] && ok "公共共写保护 post 已恢复公共改动、闸门通过" || { ng "公共共写保护 post 失败/闸门红，禁止提交"; exit 1; }
fi
# 结构校验：assets 三层齐全 + 总纲含纯双仓口径 + shared 内无实名残留
for d in desens install-pack platform-migration; do
  [ -d "$SHARED/assets/$d" ] && ok "assets/$d 在位" || ng "assets/$d 缺失"
done
grep -q '纯双仓' "$SHARED/00-规则总纲.md" && ok "shared 总纲含纯双仓口径" || ng "shared 总纲未含纯双仓口径"
leak=$(grep -rEo '{{船长}}|{{大副}}|{{轮机长}}|{{大管轮}}|{{船名}}|{{身份证号}}' "$SHARED" --exclude-dir=.git 2>/dev/null | wc -l)
[ "$leak" -eq 0 ] && ok "shared 仓无实名/身份证残留（$leak）" || { ng "shared 仓实名残留 $leak 处"; exit 1; }
# 双写一致性（剥船名前缀＋按基名集合比对，脚本在公开仓 tools/、零实名）
if [ -f "$SHARED/community/tools/dual_write_parity.py" ]; then
  # ★2026-12-23 升级内容级（豆包出品，通用路线）：原只比文件基名集合＝"数箱子不验货"，
  #   实测公开仓两份坑库 31 条 vs 25 条照样报"齐全"。现以脱敏包为中间层比红线文件内容
  #   （总纲／坑库／技能说明／agents／脚本）＋公开仓内部两处同版；本船发布带 --strict 硬红。
  #   其它 AI 助手走 auto_push.sh 的非 strict 调用，只警告不拦，不给他们添拦路虎。
  python3 "$SHARED/community/tools/dual_write_parity.py" --check-core --strict 2>&1 | sed 's/^/     /'
  [ "${PIPESTATUS[0]}" -eq 0 ] && ok "双写一致性：脱敏后红线文件逐字一致（含公开仓内部同版）" || { ng "双写内容级漂移/公开仓内部不同版，禁止提交（先跑 gen_desens 覆盖两处镜像）"; exit 1; }
fi

echo "[5/5] shared 提交并推送（先拉后推已完成）"
cd "$SHARED"
# 新 clone 的 shared 仓可能缺 git 身份（commit 会 fatal），设本地身份（不 --global，不影响他仓）
git config user.name "{{船长}}" 2>/dev/null || true
git config user.email "{{Gitee用户名}}@users.noreply.gitee.com" 2>/dev/null || true
if [ -n "$(git status --porcelain 2>/dev/null)" ]; then
  git add -A && git commit -q -m "纯双仓发布：随真相源同步脱敏包+跨平台层（$(date +%Y%m%d-%H%M)）" >/dev/null 2>&1 \
    && ok "shared 已提交" || { ng "shared 提交失败"; exit 1; }
  # push 前再拉一次（防这段时间另一端又推），--force 严禁
  git pull --ff-only origin master >/tmp/_pub_shared_pushpull.log 2>&1 || { ng "push 前再拉失败/冲突，停止（严禁 --force）"; cat /tmp/_pub_shared_pushpull.log; exit 1; }
  if git push origin master >/tmp/_pub_shared_push.log 2>&1; then
    ok "shared 已推送（HEAD=$(git rev-parse --short HEAD)）"
  else
    ng "shared 推送失败"; cat /tmp/_pub_shared_push.log; exit 1
  fi
else
  ok "shared 无改动，无需提交推送"
fi

echo "========================================"
echo "发布完成：通过 $pass / 失败 $fail"
echo "  vault 实名仓：需同任务内另行 git add/commit/push（本脚本只管 shared）"
echo "  实名包/接手包不再产出、不再上传资料库；新伙伴 git clone 两仓 + install.sh 接手。"
[ "$fail" -ne 0 ] && { echo "❌ 有失败项"; exit 1; }
exit 0
