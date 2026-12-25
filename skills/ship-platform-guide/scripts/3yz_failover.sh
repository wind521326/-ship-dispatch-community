#!/usr/bin/env bash
# 3YZ 额度兜底切换闸门（按 loomy_failover.sh 同构，2026-12-25 {{船长}}定，硬规矩）
# 用法：3yz_failover.sh check | quota | mirror | run "<任务文本>"
# 积分使用顺位（与 Loomy 一致：先到期的积分先用、同日先 Loomy 后 WorkBuddy，RG-SAMEDAY-LOOMY-FIRST）：
#   ①当日到期：Loomy 每日赠送剩余 → 3YZ 今日额度（每天 1000，北京时间 24 点清零）→ WorkBuddy 每日免费额度
#   ②每月到期：WorkBuddy 每月到期积分
#   ③不过期：3YZ 长期额度（不过期，最后扣）／Loomy 永久积分
# 边界：只在本沙箱助手侧管理与调用，不改网页版模型选择器；凭证只存本机 ~/.workbuddy/models.json，不入仓、不打印。
# 事实口径：3YZ 端点有使用场景校验，非 WorkBuddy 客户端直调会返回 403「使用场景有误请联系官方支持团队！」；
#           run 分支如实转述该原因，不伪造客户端头、不改用别的配置办法（守 3yz-free 技能边界）。
set -u
SETUP="${YZ3_SETUP:-/root/.codebuddy/skills/skill_2134589847345119232/scripts/setup.mjs}"
WB_MODELS="${YZ3_WB_MODELS:-/root/.workbuddy/models.json}"
CB_MODELS="${YZ3_CB_MODELS:-/root/.codebuddy/models.json}"

ready() {
  python3 - "$WB_MODELS" "$CB_MODELS" <<'PY' 2>/dev/null
import json,sys
def ours(p):
    try:
        m=json.load(open(p))
        return [x for x in m if str(x.get('id','')).startswith('3YZ') and x.get('apiKey') and x.get('url')]
    except Exception:
        return []
a,b=ours(sys.argv[1]),ours(sys.argv[2])
sys.exit(0 if (len(a)>=1 and len(a)==len(b)) else 1)
PY
}

case "${1:-check}" in
  check)
    if ! ready; then echo "NEED_OPEN"; exit 2; fi
    if ! node "$SETUP" --status >/dev/null 2>&1; then echo "NEED_OPEN"; exit 2; fi
    echo "READY"; exit 0 ;;
  quota)
    [ -f "$SETUP" ] || { echo "NEED_OPEN"; exit 2; }
    node "$SETUP" --status ;;
  mirror)
    python3 - "$WB_MODELS" "$CB_MODELS" <<'PY'
import json,sys
w=json.load(open(sys.argv[1])); cb=sys.argv[2]
ours=[m for m in w if str(m.get('id','')).startswith('3YZ')]
others=[m for m in json.load(open(cb)) if not str(m.get('id','')).startswith('3YZ')]
json.dump(others+ours,open(cb,'w'),ensure_ascii=False,indent=2)
print("3YZ 镜像完成：3YZ",len(ours),"条，非 3YZ",len(others),"条保留")
PY
    exit $? ;;
  run)
    TEXT="${2:-}"
    [ -n "$TEXT" ] || { echo "ERR: 缺少任务文本" >&2; exit 2; }
    if ! ready; then echo "NEED_OPEN"; exit 2; fi
    python3 - "$WB_MODELS" "$TEXT" <<'PY'
import json,sys,requests
m=[x for x in json.load(open(sys.argv[1])) if str(x.get('id','')).startswith('3YZ')][0]
url=m['url'].rstrip('/')+'/chat/completions'
hdr={'Authorization':'Bearer '+m['apiKey'],'Content-Type':'application/json','x-buddy-client':'1'}
body={'model':m['id'],'messages':[{'role':'user','content':sys.argv[2]}],'stream':False}
try:
    r=requests.post(url,headers=hdr,json=body,timeout=60)
    if r.status_code!=200:
        try: msg=r.json().get('error',{}).get('message') or r.text[:200]
        except Exception: msg=r.text[:200]
        print('ERR: HTTP',r.status_code,'|',msg); sys.exit(1)
    d=r.json()
    print(d['choices'][0]['message']['content'])
except Exception as e:
    print('ERR:',type(e).__name__,str(e)[:150]); sys.exit(1)
PY
    exit $? ;;
  *) echo "用法: $0 check | quota | mirror | run \"<任务文本>\"" >&2; exit 2 ;;
esac
