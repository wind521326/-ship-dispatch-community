#!/bin/bash
# 共享仓改公开·准备干净公开仓（方案A：新建干净仓，当前干净树作唯一初始提交）
# 背景：现有 shared 仓的 git 历史里带身份证号与同事实名（树干净、历史脏），
#       直接改公开＝把敏感信息发到公网。方案A＝用当前【已脱敏的干净树】建一个
#       只有一次提交的全新公开仓，历史里什么都没有。
# 旧 shared 仓转私有归档，继续作为各公司 pull 消费的同一个仓（地址不变）。
#
# 用法：bash prepare_public_repo.sh                          # 用默认源仓生成 /workspace/ship-dispatch-public
#       bash prepare_public_repo.sh <源仓路径> [目标路径]      # 显式指定源/目标（多端路径不同时用）
#       bash prepare_public_repo.sh <源仓路径> [目标路径] --push  # 生成后推送到已配好的 origin
# 说明：源仓路径各端可能不同（如 /workspace/船舶办单技能通用包 或 /workspace/ship-dispatch-shared），
#       故支持位置参数覆盖；不传则回退默认值。
set -u
SRC="${1:-/workspace/ship-dispatch-shared}"
# 第二个参数如果不是 --push 就当目标路径
if [ "${2:-}" != "--push" ] && [ -n "${2:-}" ]; then DST="$2"; else DST=/workspace/ship-dispatch-public; fi
source "$(dirname "${BASH_SOURCE[0]}")/lib_path.sh"
SCRIPTS="$(resolve_pkg_root)/skills/ship-platform-guide/scripts"
ok(){ echo "  ✅ $1"; }
ng(){ echo "  ❌ $1"; }

echo "=== 准备干净公开仓（方案A）==="

# 1. 前置：源仓当前树必须干净
if [ ! -d "$SRC/.git" ]; then ng "源仓不存在: $SRC"; exit 1; fi
if ! python3 "$SCRIPTS/shared_guard.py" check >/tmp/_pr_sg.out 2>&1; then
  ng "源仓当前树有实名/密码残留，停止生成"; cat /tmp/_pr_sg.out; exit 1
fi
ok "源仓当前树无实名/密码残留"

# 2. 生成目标仓：复制工作树（不含 .git），作为唯一初始提交
if [ -d "$DST" ]; then
  ng "目标目录已存在: $DST（如需重建请先自行改名/移走，本脚本不自动删除任何目录）"; exit 1
fi
mkdir -p "$DST"
# 只拷受版本控制的内容（tar 走 git ls-files，不带 .git、不带临时文件）
( cd "$SRC" && git ls-files -z | tar --null -T - -cf - ) | ( cd "$DST" && tar -xf - )
ok "已复制受管文件 $(cd "$SRC" && git ls-files | wc -l) 个到 $DST"

# 3. 初始化为独立新仓，单次提交
cd "$DST"
git init -q -b master
# 公开共建区用中性署名：不把维护者真名/Gitee 用户名写进公开仓历史（提交署名虽属"知会级"，
# 但公共共建区面向各公司，能免则免）。各端维护者如需署名可在本仓本地 git config 覆盖。
git config user.name "Ship Dispatch Community" 2>/dev/null || true
git config user.email "community@ship-dispatch.local" 2>/dev/null || true
git add -A
if git commit -q -m "船舶办单技能公共共建区 · 初始开源版本（脱敏通用规则＋各公司共写区）

许可协议：Apache License 2.0（多法人共写、闭源衍生商用、明确专利授权）
本仓为公共共建区：脱敏通用规则与办单避坑经验供各公司 pull 消费、push 贡献；
实名与每船独有资料不入本仓（各船自管），凭证不备份。"; then
  ok "已生成为单次提交的新仓（历史中无任何既往版本）"
else
  ng "初始提交失败"; exit 1
fi

# 4. 复检：新仓树 + 新仓历史都必须干净
if python3 "$SCRIPTS/history_leak_scan.py" --repo "$DST" >/tmp/_pr_leak.out 2>&1; then
  ok "新仓泄露扫描通过（树+历史均无硬伤）"
else
  ng "新仓仍有残留，停止"; cat /tmp/_pr_leak.out; exit 1
fi

echo
echo "  新仓路径：$DST"
echo "  历史提交数：$(git rev-list --count HEAD)（单一初始提交，无既往版本）"
echo
echo "  下一步（在 Gitee 上）："
echo "    1. 新建一个【公开】空仓（不要勾选 README/.gitignore/LICENSE 初始化文件），"
echo "       例如命名与旧仓同名或 ship-dispatch-shared-public；"
echo "    2. 把新仓 remote 指过去并推送："
echo "         cd $DST && git remote add origin git@gitee.com:<你的账号>/<新仓名>.git && git push -u origin master"
echo "    3. 在 Gitee 页面用【许可证向导】七步按 open-source-release-checklist.md 选，"
echo "       最后选 Apache-2.0 生成 LICENSE，再 pull 回本地 commit+push（许可文件要进版本控制）；"
echo "    4. 补一份 NOTICE（Apache-2.0 §4(d) 要求分发时转述其内容）；"
echo "    5. 从公网匿名访问仓库页，能打开才算真公开。"
echo
echo "  旧 shared 仓：保持私有归档不变（各公司 pull 消费的地址不变，历史脏但不对外）。"

if [ "${1:-}" = "--push" ]; then
  echo
  echo "=== --push 模式：推送到既有 remote ==="
  if git remote get-url origin >/dev/null 2>&1; then
    git push -u origin master && ok "已推送" || ng "推送失败"
  else
    ng "未设置 origin remote；请先在 Gitee 新建空仓并 git remote add origin <地址>"
  fi
fi
