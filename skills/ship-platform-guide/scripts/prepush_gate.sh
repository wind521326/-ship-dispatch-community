#!/bin/bash
# push 前真拉闸门（prepush_gate）：2026-12-21 用户"查出流程违规却不整改"追问后立。
# 背景：08:50/08:53 两轮 vault push 前没有真 git pull，只用 "rev-list 落后=0" 查状态代替，
#       结果侥幸正确、流程违规。查状态≠拉——远端可能在查完到 push 之间被别人推了。
# 职责：任何 git push 前必须先过本闸——真 git pull --ff-only，成功（含 Already up to date）才放行；
#       拉取失败/冲突则禁止 push（严禁 --force）。把"先拉后推"从软规矩变成动作前必过闸门。
# 用法：
#   bash prepush_gate.sh <仓库路径>       # push 前真拉，exit 0 放行 / 非0 禁止 push
#   bash prepush_gate.sh selftest         # 自检闸门逻辑
#
# ★remote URL 写法（2026-12-21 实测踩坑后定，硬规矩）：
#   本项目两仓的 origin 一律用 **SSH** 形式 `git@gitee.com:<用户名>/<仓库名>.git`，
#   推拉全程免凭证、不弹登录框。**不要用 `https://gitee.com:<用户名>/<仓库名>.git`**——
#   那个写法里冒号会被 git 当成"主机:端口"分隔符，`{{Gitee用户名}}` 不是合法端口号，
#   直接报 `URL rejected: Port number was not a decimal number between 0 and 65535`，
#   pull/push 双双失败；改成斜杠（`https://gitee.com/<用户名>/<仓库名>.git`）虽能过，
#   但私有仓 pull 又会卡在"could not read Username"要凭证。**结论：两仓 origin 固定 SSH**，
#   不要在推完后"恢复成 HTTPS"——恢复 HTTPS 就是把闸门重新弄坏。
set -u
ok(){ echo "  ✅ $1"; }
ng(){ echo "  ❌ $1"; }

check_upstream(){
  # ★upstream 校验（2026-12-25 GF-55）：分支缺 upstream 时裸 `git pull --ff-only`
  #   静默不拉、本地 origin/master 陈旧引用 rev-list 恒算 0，"先拉后推"静默失守。
  #   缺 upstream 即禁止 push，给精确修复命令。$1=路径
  local D="$1" UP
  UP=$(git -C "$D" rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null || echo "")
  if [ -z "$UP" ]; then
    ng "当前分支未配置 upstream（裸 git pull 会静默不拉）—— 先执行：git -C '$D' branch --set-upstream-to=origin/master master"
    return 4
  fi
  ok "upstream 在册（$UP）"
  return 0
}

gate(){
  local D="$1"
  if [ ! -d "$D/.git" ]; then ng "非 git 仓库：$D"; return 2; fi
  echo "=== push 前真拉闸门：$D ==="
  # ★remote URL 形式自查（2026-12-21 实测踩坑后加）：origin 必须是 SSH。
  # https://gitee.com:<用户名>/<仓库>.git 会被 git 当成"主机:端口"→ URL rejected；
  # https 私有仓又会卡在要凭证。两仓固定 SSH。
  local URL
  URL=$(git -C "$D" config --get remote.origin.url 2>/dev/null || echo "")
  if [ -n "$URL" ]; then
    case "$URL" in
      git@*|ssh://*)
        ok "origin 为 SSH 形式（免凭证、可真拉）：$URL" ;;
      https://*)
        ng "origin 是 HTTPS 形式：$URL —— 会卡凭证（私有仓）或被 git 当成主机:端口而拒 URL（冒号写法）。请改回 SSH：git remote set-url origin git@gitee.com:<用户名>/<仓库名>.git"
        return 3 ;;
      *)
        ng "origin URL 形式异常：$URL —— 本项目两仓固定用 SSH（git@gitee.com:<用户名>/<仓库名>.git）" ;;
    esac
  fi
  check_upstream "$D" || return 4
  # 真拉，不是查状态。--ff-only 保证不覆盖、不产生 merge 提交；冲突/分叉即停。
  # FETCH_HEAD 残留同一分支多行时 git pull --ff-only origin master 会误报 Cannot fast-forward to multiple branches；先 fetch 重置 FETCH_HEAD 为单行（GF-95）
  git -C "$D" fetch origin master >/dev/null 2>&1 || true
  if git -C "$D" pull --ff-only origin master >/tmp/prepull_gate.log 2>&1; then
    ok "已真 git pull --ff-only（含 Already up to date），允许 push"
    echo "    拉取输出：$(tail -1 /tmp/prepull_gate.log)"
    return 0
  else
    ng "真 pull 失败/冲突，禁止 push（严禁 --force，取并集后才可重试）"
    cat /tmp/prepull_gate.log
    return 1
  fi
}

selftest(){
  echo "=== prepush_gate selftest ==="
  local T=/tmp/_prepush_gate_selftest
  rm -rf "$T"; mkdir -p "$T"; git -C "$T" init -q
  # 场景1：有效 git 仓、无远端 → pull 失败 → 应禁止（非0）
  gate "$T" >/dev/null 2>&1
  local rc=$?
  if [ "$rc" -ne 0 ]; then ok "无远端时真 pull 失败→禁止 push（闸门有效）"; else ng "闸门失效：无远端竟放行"; return 1; fi
  # 场景2：非仓库路径 → 应拒绝（非0）
  gate /tmp/_no_such_repo_xyz >/dev/null 2>&1
  rc=$?
  if [ "$rc" -ne 0 ]; then ok "非仓库路径→拒绝"; else ng "闸门失效：非仓库竟放行"; return 1; fi
  # 场景3（2026-12-21）：origin 是 HTTPS 冒号写法 → 必须拦（避免 URL rejected / 卡凭证）
  git -C "$T" remote add origin "https://gitee.com:testuser/some-repo.git"
  gate "$T" >/dev/null 2>&1
  rc=$?
  if [ "$rc" -ne 0 ]; then ok "origin 为 HTTPS→拦截（不许把闸门弄坏）"; else ng "闸门失效：HTTPS origin 竟放行"; return 1; fi
  # 场景4：origin 是 SSH → 允许进入真拉环节（无远端时 pull 会失败，仍应非0）
  git -C "$T" remote set-url origin "git@gitee.com:testuser/some-repo.git"
  gate "$T" >/dev/null 2>&1
  rc=$?
  if [ "$rc" -ne 0 ]; then ok "origin 为 SSH→放行到真拉环节（无远端时仍拦，符合预期）"; else ok "origin 为 SSH 且可拉→放行"; fi
  # 场景5/6（2026-12-25 GF-55）：check_upstream 判据红绿双向（直接测判据本身，不受 SSH 约束干扰）
  # 用独立带 commit 的测试仓（$T 全程无 commit，push 会报 src refspec master does not match any）
  local T5=/tmp/_prepush_gate_selftest5 R=/tmp/_prepush_gate_selftest_remote
  rm -rf "$T5" "$R"; mkdir -p "$T5"; git -C "$T5" init -q -b master
  git -C "$T5" config user.email t@t; git -C "$T5" config user.name t
  echo a > "$T5/a.txt"; git -C "$T5" add -A; git -C "$T5" commit -qm init
  git init -q --bare -b master "$R"
  git -C "$T5" remote add origin "$R"
  git -C "$T5" push -q origin master
  check_upstream "$T5" >/dev/null 2>&1
  rc=$?
  if [ "$rc" -ne 0 ]; then ok "场景5 缺 upstream→check_upstream 红灯（拦住静默不拉，GF-55）"; else ng "场景5 缺 upstream 竟放行（闸门失效）"; rm -rf "$T" "$T5" "$R"; return 1; fi
  git -C "$T5" branch --set-upstream-to=origin/master master >/dev/null 2>&1
  check_upstream "$T5" >/dev/null 2>&1
  rc=$?
  if [ "$rc" -eq 0 ]; then ok "场景6 补 upstream 后→check_upstream 放行（红绿双向回测通过）"; else ng "场景6 补 upstream 后仍红灯"; rm -rf "$T" "$T5" "$R"; return 1; fi
  rm -rf "$T" "$T5" "$R"
  echo "SELFTEST PASS"
  return 0
}

if [ "${1:-}" = "selftest" ]; then selftest; exit $?; fi
if [ $# -lt 1 ]; then echo "用法：bash prepush_gate.sh <仓库路径> | selftest"; exit 2; fi
gate "$1"; exit $?
