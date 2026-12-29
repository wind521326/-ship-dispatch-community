#!/usr/bin/env bash
# ★2026-12-29 三单全景探针：一条命令实读 计划/自查/会议 三列表，禁凭台账或记忆。
# 用法：probe_three.sh <航次号>   例：probe_three.sh 232
set -u
HB="${1:?用法: probe_three.sh <航次号>}"
cd "$(dirname "$0")" || exit 2
agent-browser eval "window.__HB='$HB';'ok'" >/dev/null 2>&1 || { echo "🔴 浏览器不可用（CDP 未连）"; exit 2; }
for pair in "航次计划:CBHCJHList" "开航前自查:CBZCJCList" "航次会议:CBHYJLList"; do
  name="${pair%%:*}"; page="${pair##*:}"
  agent-browser eval "(()=>{const mf=window.top.document.querySelector('iframe[name=MainFrame]').contentWindow;mf.changeMainFrameUrl('./GJXCZ/$page.html?r='+Date.now(),'x');return 'nav'})()" >/dev/null 2>&1
  sleep 3
  line=$(agent-browser eval "$(cat probe_rows.js)" 2>/dev/null | tail -1)
  echo "[$name] $(printf '%s' "$line" | python3 -c 'import sys,json
raw=sys.stdin.read().strip()
try: d=json.loads(json.loads(raw))
except Exception: print("探针解析失败:",raw[:120]); raise SystemExit
print("命中 %d 条"%d["n"])
for r in d["rows"]: print("   -",r["t"],"｜状态:",r["st"] or "未读")
')"
done
