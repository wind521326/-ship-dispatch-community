#!/usr/bin/env bash
# Loomy 额度兜底切换闸门（2026-12-25 {{船长}}定，硬规矩）
# 触发：WorkBuddy 每日免费额度用尽 / 额度不足提示 / 船长指定「用 Loomy 跑 XX」
# 用法：loomy_failover.sh check | up | run "<任务文本>" | quota
# 积分使用顺序总则：先到期的积分先用；同一天到期的积分和额度，先 Loomy 后 WorkBuddy（RG-SAMEDAY-LOOMY-FIRST，2026-12-25 {{船长}}定）
# 完整顺位：①当日到期（先 Loomy 每日赠送剩余 → 3YZ 今日额度 → 后 WorkBuddy 每日免费额度）；②每月到期：WorkBuddy每月到期积分；③不过期：3YZ长期额度／Loomy永久积分；不设禁用某某积分的固定禁令。
# 边界：只在本沙箱助手侧切换，不改网页版模型选择器；凭证不入仓、不打印 session。
set -u
GATE="${LOOMY_PROXY_URL:-http://127.0.0.1:7705}"
SKILL_SCRIPTS="${LOOMY_SKILL_SCRIPTS:-/root/.codebuddy/skills/skill_2128768175420977152/scripts}"
AUTH="${LOOMY_AUTH_FILE:-/root/.workbuddy/loomy/auth.json}"
MODEL="${LOOMY_MODEL:-auto}"

alive() { curl -s -m 5 -o /dev/null -w '%{http_code}' "$GATE/v1/models" 2>/dev/null | grep -q '^200$'; }
auth_ok() {
  [ -f "$AUTH" ] || return 1
  python3 - "$AUTH" <<'PY' 2>/dev/null
import json,sys,time
d=json.load(open(sys.argv[1]))
exp=d.get('expire_at')
sys.exit(0 if (exp and float(exp)>time.time()) else 1)
PY
}

case "${1:-check}" in
  check)
    if ! auth_ok; then echo "NEED_LOGIN"; exit 2; fi
    if ! alive; then echo "NO_GATEWAY"; exit 3; fi
    echo "READY"; exit 0 ;;
  up)
    if alive; then echo "READY"; exit 0; fi
    if ! auth_ok; then echo "NEED_LOGIN"; exit 2; fi
    [ -f "$SKILL_SCRIPTS/loomy_proxy.py" ] || { echo "NO_GATEWAY"; exit 3; }
    # 后台异步＋幂等锁，不阻塞调用方；日志落本机不进仓
    python3 - "$SKILL_SCRIPTS" <<'PY'
import os,subprocess,sys,time
d=sys.argv[1]
p=subprocess.Popen([sys.executable, os.path.join(d,"loomy_proxy.py"),"--host","127.0.0.1","--port","7705"],
                   cwd=d, stdin=subprocess.DEVNULL, stdout=open("/tmp/loomy_proxy.log","ab"),
                   stderr=subprocess.STDOUT, start_new_session=True)
open("/tmp/loomy_proxy.pid","w").write(str(p.pid))
PY
    for _ in 1 2 3 4 5; do sleep 0.4; alive && { echo "READY"; exit 0; }; done
    echo "NO_GATEWAY"; exit 3 ;;
  run)
    TEXT="${2:-}"
    [ -n "$TEXT" ] || { echo "ERR: 缺少任务文本" >&2; exit 2; }
    if ! alive; then "$0" up >/dev/null || { echo "NO_GATEWAY"; exit 3; }; fi
    PAYLOAD=$(python3 -c 'import json,sys;print(json.dumps({"model":sys.argv[1],"messages":[{"role":"user","content":sys.argv[2]}],"stream":False},ensure_ascii=False))' "$MODEL" "$TEXT")
    curl -s -m 180 -X POST "$GATE/v1/chat/completions" -H "Content-Type: application/json" -d "$PAYLOAD" \
      | python3 -c '
import sys,json
try:
    d=json.load(sys.stdin)
except Exception:
    print("ERR: 网关无有效响应"); sys.exit(1)
if "error" in d:
    print("ERR:",d["error"].get("message"),"| code=",d["error"].get("code")); sys.exit(1)
try:
    print(d["choices"][0]["message"]["content"])
except Exception:
    print("ERR: 响应结构异常"); sys.exit(1)
'
    exit $? ;;
  quota)
    if [ -f "$SKILL_SCRIPTS/loomy.py" ]; then python3 "$SKILL_SCRIPTS/loomy.py" quota; else echo "NO_GATEWAY"; exit 3; fi ;;
  *) echo "用法: $0 check | up | run \"<任务文本>\" | quota" >&2; exit 2 ;;
esac
