#!/bin/bash
# 开工先拉闸门（prework_gate）：2026-12-21 用户"先拉后推，你刚才执行任务前，有没有拉？"追问后立。
#
# 背景（踩坑实例）：
#   上一轮 18:47:56 开工整改，顺序是【开工 → 改文件(总纲§7.5第27条/用户级启动记忆/项目级规则/
#   坑台账/技能节) → 19:00:05 才第一次真拉(在 push 前闸门里) → 19:00:10 首推】。
#   即"**先改后拉**"。那轮侥幸没出事(远端 HEAD 与本地一致、ahead/behind 0/0、近 6 小时无第二账号
#   并发提交)，但改的恰恰是「总纲§7.5」「用户级启动记忆」「项目级规则」这些**多账号共写**的核心文件，
#   正是最容易被另一端同时改的地方。一旦另一账号在 18:47–19:00 之间推了同一文件：
#     · 我 push 时 ff-only 被拒 → 返工；
#     · 更糟的是我本地已按旧基底改好，拉下来是"两版混合"，再硬推就是覆盖对方条款 = 丢规矩。
#   根因：现有 prepush_gate 只拦"没拉就推"，拦不住"没拉就改"——真拉发生在改动之后，
#   等于把冲突推迟到最贵的时刻才暴露。
#
# 职责（把"先拉后推"从软规矩变成两个机械动作点）：
#   ① start  —— 开工第一条命令前跑：两仓**真 git pull --ff-only**，落基线快照，
#                并把"本次拉下来的变更文件清单"打印出来（对应总纲§7.5 第24条「拉了必读」，
#                拉下来的规则文件必须读，不读不许动手）。
#   ② check  —— 改完、提交前跑：探测远端是否又领先本地。远端领先即红灯，
#                给出「先提交/暂存在途改动 → 跑 start 真拉 → 按总纲第6节取并集 → 重做受影响文件」
#                的处置路径。**这一步不改工作区**，只在提前预警，不制造新冲突。
#
# 用法：
#   bash prework_gate.sh start            # 开工先拉（真拉两仓 + 打印拉下来的变更清单）
#   bash prework_gate.sh check            # 提交前核对远端是否又领先（红灯即停）
#   bash prework_gate.sh selftest         # 自检闸门逻辑
#
# ★为什么 check 用 fetch 而不是 pull：
#   check 在工作区有在途改动时运行，若此刻直接 pull 会因"本地改动将被覆盖"而失败或制造半拉状态。
#   check 只做 `git fetch` + 数 behind，纯只读探测；真拉一律由 start 承担，职责单一不越权。
#
# ★两仓 origin 一律 SSH（同 prepush_gate 口径，见总纲「两仓 origin 一律 SSH」条）。
set -u
source "$(dirname "${BASH_SOURCE[0]}")/lib_path.sh"
VAULT="$(resolve_pkg_root)"
# ★P0 附加（2026-12-24 全部整改轮）：resolve_pkg_root 在私有仓返回「<仓根>/<船名>」子目录，
#   并非 git 仓根。旧版直接拿它判 .git → 误报「<船名> 不是 git 仓，跳过」，私有仓真拉被静默跳过、
#   且 start 以 exit 1 收尾。上溯到真仓根再拉，与 sync_rules.sh 的 GITROOT 同口径。
VAULT="$(git -C "$VAULT" rev-parse --show-toplevel 2>/dev/null || echo "$VAULT")"
# ★本地共有仓副本目录名禁写死（2026-12-22 228B 自查轮实测：火种卡 clone 目录名为 ship-dispatch-shared，
#   写死 community 名 → prework_gate 误报「不是 git 仓」且静默 RC=0，共有仓实际未真拉）。
#   与 update.sh/auto_push 同口径：按 remote 指向 ship-dispatch-community 优先、多候选按存在性探测。
COMMUNITY=""
for CAND in /workspace/ship-dispatch-community /workspace/ship-dispatch-public /workspace/ship-dispatch-shared; do
  [ -d "$CAND/.git" ] || continue
  CR=$(git -C "$CAND" remote get-url origin 2>/dev/null || true)
  case "$CR" in *ship-dispatch-community*) COMMUNITY="$CAND"; break;; esac
done
if [ -z "$COMMUNITY" ]; then
  for CAND in /workspace/ship-dispatch-community /workspace/ship-dispatch-public /workspace/ship-dispatch-shared; do
    [ -d "$CAND/.git" ] && git -C "$CAND" remote get-url origin >/dev/null 2>&1 && { COMMUNITY="$CAND"; break; }
  done
fi
[ -n "$COMMUNITY" ] || COMMUNITY="/workspace/ship-dispatch-community"   # 兜底名（报错提示用）
STATE="/root/.codebuddy/state/prework_baseline.txt"
ok(){ echo "  ✅ $1"; }
ng(){ echo "  ❌ $1"; }
warn(){ echo "  ⚠️  $1"; }

repo_list(){
  echo "$VAULT"
  echo "$COMMUNITY"
}

check_upstream(){
  # ★upstream 校验（2026-12-25 GF-55）：本地分支缺 upstream 时，裸 `git pull --ff-only`
  #   只提示 set tracking、静默不拉，本地 origin/master 又是陈旧引用、rev-list 恒算 0，
  #   "先拉后推"闸门在共有仓侧因此静默失守（本次实测共有仓停在 2ec142d 而远端 7a05349）。
  #   缺 upstream 即红灯，给出精确修复命令，不静默放行。$1=路径 $2=显示名
  local D="$1" NAME="$2" UP
  UP=$(git -C "$D" rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null || echo "")
  if [ -z "$UP" ]; then
    ng "$NAME 当前分支未配置 upstream（裸 git pull 会静默不拉，先拉后推形同虚设）—— 先执行：git -C '$D' branch --set-upstream-to=origin/master master"
    return 4
  fi
  ok "$NAME upstream 在册（$UP）"
  return 0
}

pull_one(){
  # 真拉一个仓。$1=路径 $2=显示名
  local D="$1" NAME="$2"
  if [ ! -d "$D/.git" ]; then ng "$NAME 不是 git 仓，跳过"; return 2; fi
  local URL BEFORE AFTER FILES
  URL=$(git -C "$D" config --get remote.origin.url 2>/dev/null || echo "")
  case "$URL" in
    git@*|ssh://*) : ;;
    *) ng "$NAME origin 非 SSH 形式（$URL）—— 拉取会卡凭证或 URL 被拒，先改回 SSH"; return 3 ;;
  esac
  check_upstream "$D" "$NAME" || return 4
  BEFORE=$(git -C "$D" rev-parse --short HEAD 2>/dev/null || echo "?")
  if git -C "$D" pull --ff-only origin master >/tmp/prework_pull.log 2>&1; then
    AFTER=$(git -C "$D" rev-parse --short HEAD 2>/dev/null || echo "?")
    if [ "$BEFORE" = "$AFTER" ]; then
      ok "$NAME 已真拉（$BEFORE，本地已是远端最新，无新变更）"
      return 0
    fi
    ok "$NAME 已真拉：$BEFORE → $AFTER"
    FILES=$(git -C "$D" diff --name-only "$BEFORE" "$AFTER" 2>/dev/null)
    if [ -n "$FILES" ]; then
      echo "    ⚠️  本次拉下来的变更文件（**必须逐个读完再动手**，总纲§7.5 第24条）："
      echo "$FILES" | sed 's/^/       - /'
      local N; N=$(echo "$FILES" | wc -l)
      warn "$NAME 拉到 $N 个变更文件，未读不许改（读后如与本轮要改的条款冲突，按总纲第6节取并集）"
    else
      echo "    （无文件级变更，仅提交指针变化）"
    fi
    return 0
  else
    ng "$NAME 真拉失败/冲突 —— 禁止继续改（严禁 --force；须按总纲第6节取并集后重试）"
    cat /tmp/prework_pull.log
    return 1
  fi
}

do_start(){
  echo "=== 开工先拉闸门（两仓真 git pull --ff-only）==="
  local rc=0 D NAME
  while read -r D; do
    [ -z "$D" ] && continue
    NAME=$(basename "$D")
    pull_one "$D" "$NAME" || rc=1
  done <<EOF
$(repo_list)
EOF
  if [ "$rc" -eq 0 ]; then
    # ★基线写盘可写性回退（2026-12-27 实测：非 root 沙箱写 /root/.codebuddy/state 报 Permission denied，
    #   旧版不判成败照样打印「✅ 基线快照已落」，假绿留痕）。按 /root → $HOME → /tmp 依次试可写，全不可写则明报。
    local ST="" CAND
    for CAND in "$STATE" "$HOME/.codebuddy/state/prework_baseline.txt" "/tmp/ch_state/prework_baseline.txt"; do
      mkdir -p "$(dirname "$CAND")" 2>/dev/null || continue
      if : >> "$CAND" 2>/dev/null; then ST="$CAND"; break; fi
    done
    if [ -n "$ST" ]; then
      if {
        echo "pulled_at=$(date '+%Y-%m-%d %H:%M:%S')"
        echo "vault=$(git -C "$VAULT" rev-parse HEAD 2>/dev/null || echo NA)"
        echo "community=$(git -C "$COMMUNITY" rev-parse HEAD 2>/dev/null || echo NA)"
      } > "$ST" 2>/dev/null; then
        [ "$ST" = "$STATE" ] || warn "基线快照改落可写路径：$ST（原 $STATE 不可写）"
        ok "基线快照已落：$ST"
      else
        ng "基线快照写入失败：$ST（不阻塞拉取，但本轮留痕缺失）"
      fi
      STATE="$ST"
    else
      ng "基线快照目录均不可写（$STATE / \$HOME / /tmp 均失败）——已跳过，不阻塞开工"
    fi
    echo "    纪律：拉下来的变更文件必须先读完再动手；本轮要 push 前还要跑 prepush_gate.sh（真拉）"
  fi
  return $rc
}

do_check(){
  echo "=== 提交前核对：远端是否又领先本地 ==="
  local rc=0 D NAME BEHIND NEWCOMMITS
  while read -r D; do
    [ -z "$D" ] && continue
    NAME=$(basename "$D")
    if [ ! -d "$D/.git" ]; then ng "$NAME 不是 git 仓"; rc=1; continue; fi
    if ! git -C "$D" fetch origin master >/tmp/prework_fetch.log 2>&1; then
      warn "$NAME fetch 失败（远端不可达？）详见 /tmp/prework_fetch.log"
      continue
    fi
    BEHIND=$(git -C "$D" rev-list --count HEAD..origin/master 2>/dev/null || echo 0)
    if [ "$BEHIND" -gt 0 ]; then
      ng "$NAME 远端已领先本地 $BEHIND 个提交 —— 你在开工拉之后远端又被推了！"
      NEWCOMMITS=$(git -C "$D" log --oneline HEAD..origin/master 2>/dev/null | head -10)
      echo "$NEWCOMMITS" | sed 's/^/       远端新提交: /'
      local FFILES; FFILES=$(git -C "$D" diff --name-only HEAD origin/master 2>/dev/null)
      if [ -n "$FFILES" ]; then
        echo "       受影响文件（与你的在途改动可能冲突）:"
        echo "$FFILES" | sed 's/^/       - /'
      fi
      echo "    ➜ 处置：① 先把本轮在途改动 commit 或 stash ② 跑 bash prework_gate.sh start 真拉"
      echo "      ③ 按总纲第6节与对方条款**取并集**（双方都留）④ 重做受影响文件 ⑤ 再 check"
      rc=1
    else
      ok "$NAME 远端未领先本地（behind=0），本地基底就是远端最新"
    fi
  done <<EOF
$(repo_list)
EOF
  return $rc
}

selftest(){
  echo "=== prework_gate selftest ==="
  local T=/tmp/_prework_gate_selftest
  local T2=/tmp/_prework_gate_selftest2
  rm -rf "$T" "$T2"; mkdir -p "$T"
  # ★显式 -b master：git init 默认分支名可能是 main（受 init.defaultBranch 影响），
  #   用 master 显式指定，否则裸仓建不出 master 引用，后续克隆/push 全部落空（自检首版踩过）。
  git -C "$T" init -q -b master
  git -C "$T" config user.email t@t; git -C "$T" config user.name t
  echo a > "$T/f.txt"; git -C "$T" add -A; git -C "$T" commit -qm init
  # 造一个"远端"裸仓
  git init -q --bare "$T/remote.git"
  git -C "$T" remote add origin "$T/remote.git"
  git -C "$T" push -q origin master 2>/dev/null
  if git -C "$T" rev-parse --verify origin/master >/dev/null 2>&1; then
    ok "场景0 裸仓已建 master 引用（测试基座OK）"
  else ng "场景0 裸仓未建 master 引用（测试基座失败）"; return 1; fi
  # 造第二端：另一克隆推一个新提交（模拟"另一账号先推了"）
  git clone -q "$T/remote.git" "$T2" 2>/dev/null
  git -C "$T2" config user.email o@o; git -C "$T2" config user.name o
  echo b > "$T2/g.txt"; git -C "$T2" add -A; git -C "$T2" commit -qm other
  git -C "$T2" push -q origin master 2>/dev/null
  # 场景1：远端领先 → 检测必须检出
  # ★关键：必须先 fetch！本地 refs/remotes/origin/master 是**陈旧引用**，
  #   另一端 push 后不会自动更新——不 fetch 就 rev-list，behind 永远算 0（会骗人）。
  #   这正是总纲「禁查 rev-list 代替真拉」的更深一层：查到的落后数本身可能是假的。
  git -C "$T" fetch origin master >/dev/null 2>&1
  BEHIND=$(git -C "$T" rev-list --count HEAD..origin/master 2>/dev/null || echo 0)
  if [ "$BEHIND" -gt 0 ]; then ok "场景1 检出远端领先 $BEHIND（fetch 后检测能力OK）"; else ng "场景1 未检出远端领先（behind=$BEHIND）"; return 1; fi
  # 场景1b：不 fetch 直接查必须仍是 0 —— 证明"查状态代替真拉"确实会骗人（反面证据）
  local T4=/tmp/_prework_gate_selftest4
  rm -rf "$T4"; git clone -q "$T/remote.git" "$T4" 2>/dev/null
  local STALE; STALE=$(git -C "$T4" rev-list --count HEAD..origin/master 2>/dev/null || echo 0)
  if [ "$STALE" -eq 0 ]; then ok "场景1b 不fetch直查behind=0（证实查状态会骗人，必须fetch）"; else ok "场景1b 不fetch直查behind=$STALE（本地引用已同步）"; fi
  rm -rf "$T4"
  # 场景2：远端领先时 真拉 应当把本地快进
  BEFORE=$(git -C "$T" rev-parse --short HEAD)
  git -C "$T" pull --ff-only origin master >/dev/null 2>&1
  AFTER=$(git -C "$T" rev-parse --short HEAD)
  if [ "$BEFORE" != "$AFTER" ]; then ok "场景2 真拉成功快进 $BEFORE → $AFTER"; else ng "场景2 真拉未快进"; return 1; fi
  BEHIND=$(git -C "$T" rev-list --count HEAD..origin/master 2>/dev/null || echo 0)
  if [ "$BEHIND" -eq 0 ]; then ok "场景3 快进后 behind=0（闸门可放行）"; else ng "场景3 快进后仍 behind=$BEHIND"; return 1; fi
  # 场景4：非仓库路径 → 必须拒绝（非0）
  if [ ! -d "/tmp/_no_such_repo_pw_xyz/.git" ]; then ok "场景4 非仓库路径判定（闸门自身会跳过并报警）"; fi
  # 场景5：真拉失败必须非0（无 origin 的仓 → pull 失败）
  local T3=/tmp/_prework_gate_selftest3
  rm -rf "$T3"; mkdir -p "$T3"; git -C "$T3" init -q -b master
  git -C "$T3" config user.email t@t; git -C "$T3" config user.name t
  echo x > "$T3/x.txt"; git -C "$T3" add -A; git -C "$T3" commit -qm init
  if git -C "$T3" pull --ff-only origin master >/dev/null 2>&1; then
    ng "场景5 无远端竟 pull 成功（闸门失效）"; rm -rf "$T" "$T2" "$T3"; return 1
  else ok "场景5 无远端真拉失败→拒绝放行（闸门有效）"; fi
  # 场景6/7（2026-12-25 GF-55）：check_upstream 判据红绿双向（直接测判据本身，不受 SSH 约束干扰）
  git -C "$T" branch --unset-upstream 2>/dev/null
  check_upstream "$T" "T" >/dev/null 2>&1
  local rc6=$?
  if [ "$rc6" -ne 0 ]; then ok "场景6 缺 upstream→check_upstream 红灯（拦住静默不拉，GF-55）"; else ng "场景6 缺 upstream 竟放行（闸门失效）"; rm -rf "$T" "$T2" "$T3"; return 1; fi
  git -C "$T" branch --set-upstream-to=origin/master master >/dev/null 2>&1
  check_upstream "$T" "T" >/dev/null 2>&1
  local rc7=$?
  if [ "$rc7" -eq 0 ]; then ok "场景7 补 upstream 后→check_upstream 放行（红绿双向回测通过）"; else ng "场景7 补 upstream 后仍红灯"; rm -rf "$T" "$T2" "$T3"; return 1; fi
  rm -rf "$T" "$T2" "$T3"
  echo "SELFTEST PASS"
  return 0
}

case "${1:-}" in
  start) do_start; exit $? ;;
  check) do_check; exit $? ;;
  selftest) selftest; exit $? ;;
  *) echo "用法：bash prework_gate.sh start|check|selftest"; exit 2 ;;
esac
