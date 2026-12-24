#!/usr/bin/env bash
# 复盘必做闸门（wrapup_required_gate）—— 2026-12-23 229B 返程航次计划当轮「只报状态、根本没写复盘」被船长当场追出后新挂
# 规则依据：复盘行动规范 §一「复盘＝报办单结论的同条原子动作，禁只报状态就停手」；总纲 §7.5 第24条第③项
# 目的：现有 review_wrapup_gate.sh 只在「已经写了复盘」之后才生效，管不住「压根没写」——本闸补这一环。
# 判据（两层，2026-12-24 豆包230评估 P0-② 升级）：
#   ① 基础：当日台账有记录 → 必须有同日期复盘草稿；两侧数量不一致即红灯。
#   ② 逐单成对（治「漏记整张单/漏写整份草稿」）：按「航次号·单据名」提取台账办单行
#      与复盘草稿的键，逐单比对——台账有办单行却无对应草稿、或有办单草稿却台账漏记，均红灯。
#      背景：豆包230 有复盘草稿却台账无230行，旧判据只比「当日数量均>0」照样绿灯。
# 用法：bash wrapup_required_gate.sh [--date YYYY-MM-DD] [--ledger <台账>] [--draft-dir <草稿目录>] [--selftest]
set -u
source "$(dirname "${BASH_SOURCE[0]}")/lib_path.sh"
PKG="$(resolve_pkg_root)"

DATE="$(date +%Y-%m-%d)"
LEDGER="$PKG/skills/ship-platform-guide/references/daily-time-ledger.md"
DRAFT_DIR=""
SELFTEST=0
while [ $# -gt 0 ]; do
  case "$1" in
    --date) DATE="$2"; shift 2 ;;
    --ledger) LEDGER="$2"; shift 2 ;;
    --draft-dir) DRAFT_DIR="$2"; shift 2 ;;
    --selftest) SELFTEST=1; shift ;;
    *) shift ;;
  esac
done

if [ -z "$DRAFT_DIR" ]; then
  # P2-⑦ 统一复盘草稿目录：唯一权威落点＝仓根 docs/复盘/（不再扫船名子目录）
  for c in "$PKG/../docs/复盘" "$PKG/../复盘"; do
    [ -d "$c" ] && { DRAFT_DIR="$c"; break; }
  done
fi

check() {  # $1=date $2=ledger $3=draftdir → 打印结论并返回 0 绿 / 1 红
  local d="$1" lg="$2" dd="$3"
  local ymd="${d//-/}"
  local n_led=0 n_draft=0
  [ -f "$lg" ] && n_led=$(grep -c "^| *$d *|" "$lg" 2>/dev/null || true)
  if [ -n "$dd" ] && [ -d "$dd" ]; then
    n_draft=$(ls "$dd" 2>/dev/null | grep -c "$ymd" || true)
  fi
  echo "  台账 $d 记录数：$n_led；复盘草稿（含 $ymd）：$n_draft"
  if [ "$n_led" -gt 0 ] && [ "$n_draft" -eq 0 ]; then
    echo "  ❌ 当日有台账记录却没有复盘草稿——复核规范§一：只报状态就停手＝漏复盘"
    return 1
  fi
  if [ "$n_draft" -gt 0 ] && [ "$n_led" -eq 0 ]; then
    echo "  ❌ 有复盘草稿却当日无台账记录——台账漏记"
    return 1
  fi
  # ② 逐单成对（按航次号·单据名）
  python3 - "$d" "$lg" "$dd" <<'PYEOF'
import os, re, sys
d, lg, dd = sys.argv[1], sys.argv[2], sys.argv[3]
ymd = d.replace('-', '')
VOY = re.compile(r'(?<![0-9A-Z])(\d{3}[A-Z]?(?:西口|东口)?)(?![0-9])')
DOCS = ('航次计划', '开航前自查', '航次会议')
NON_ORDER = ('评估', '改规则', '规则维护', '整改', '登录读码', '第56条')

def keys(s):
    s = re.sub(r'\d{8}|\d{4}-\d{2}-\d{2}', '', s)  # 去日期，防 20261224 误当航次号
    v = VOY.search(s)
    doc = next((x for x in DOCS if x in s), None)
    return (v.group(1), doc) if (v and doc) else None

led = set()
if os.path.isfile(lg):
    for ln in open(lg, encoding='utf-8', errors='replace'):
        if not ln.startswith('| ' + d + ' ') or '办单·' not in ln:
            continue
        if '巡查' in ln or '巡检' in ln:
            continue
        k = keys(ln)
        if k:
            led.add(k)
drafts = set()
if os.path.isdir(dd):
    for fn in os.listdir(dd):
        if ymd not in fn or not fn.startswith('复盘草稿-'):
            continue
        if any(w in fn for w in NON_ORDER):
            continue
        k = keys(fn)
        if k:
            drafts.add(k)
miss_draft = sorted(led - drafts)
miss_ledger = sorted(drafts - led)
rc = 0
for v, doc in miss_draft:
    print('  ❌ 逐单成对：航次%s %s 台账有办单行、缺对应复盘草稿（只报状态就停手＝漏复盘）' % (v, doc))
    rc = 1
for v, doc in miss_ledger:
    print('  ❌ 逐单成对：航次%s %s 有复盘草稿、台账漏记整单（成对校验按航次/单据名，数量>0不再放过）' % (v, doc))
    rc = 1
if rc == 0:
    print('  ✅ 逐单成对：台账办单行与复盘草稿按航次·单据名一一对应（台账 %d 单 / 草稿 %d 单）' % (len(led), len(drafts)))
sys.exit(rc)
PYEOF
  local rc2=$?
  [ "$rc2" -eq 0 ] || return 1
  echo "  ✅ 台账与复盘草稿成对（或当日无办单记录）"
  return 0
}

if [ "$SELFTEST" -eq 1 ]; then
  echo "== 复盘必做闸门 selftest =="
  T=$(mktemp -d)
  mkdir -p "$T/draft"
  printf '| 2026-12-23 | 测试单 | 10:00:00–10:05:00 | 00:05:00 | x |\n' > "$T/ledger.md"
  rc=0
  echo "情形1 有台账无草稿（应红）："; if check 2026-12-23 "$T/ledger.md" "$T/draft"; then rc=1; fi
  : > "$T/draft/复盘草稿-测试-20261223.md"
  echo "情形2 台账草稿成对（应绿）："; check 2026-12-23 "$T/ledger.md" "$T/draft" || rc=1
  : > "$T/draft/复盘草稿-测试B-20261222.md"
  echo "情形3 有草稿无台账（应红）："; if check 2026-12-22 "$T/ledger.md" "$T/draft"; then rc=1; fi
  echo "情形4 两侧都空（应绿）："; check 2026-12-21 "$T/ledger.md" "$T/draft" || rc=1
  # 情形5：当日两条办单行、只有一份草稿 → 漏一整单须红（P0-②）
  cat > "$T/ledger2.md" <<'EOF'
| 2026-12-24 | 办单·230去程航次计划 | 06:44:00 | 06:53:46 | 00:09:46 | 停在审批 |
| 2026-12-24 | 办单·230B开航前自查 | 07:00:00 | 07:04:00 | 00:04:00 | 停在确认前 |
EOF
  mkdir -p "$T/draft2"
  : > "$T/draft2/复盘草稿-230去程航次计划-20261224.md"
  echo "情形5 漏一整张单（应红）："; if check 2026-12-24 "$T/ledger2.md" "$T/draft2"; then rc=1; fi
  # 情形6：有230办单草稿但台账无230行 → 台账漏记整单须红（豆包230现场）
  printf '| 2026-12-24 | 规则维护·7项整改 | 07:32:52 | 07:49:44 | 00:16:52 | 非办单 |\n' > "$T/ledger3.md"
  echo "情形6 台账漏记整单（应红）："; if check 2026-12-24 "$T/ledger3.md" "$T/draft2"; then rc=1; fi
  # 情形7：两条办单行＋两份对应草稿 → 绿
  : > "$T/draft2/复盘草稿-230B开航前自查-20261224.md"
  echo "情形7 逐单成对齐（应绿）："; check 2026-12-24 "$T/ledger2.md" "$T/draft2" || rc=1
  rm -rf "$T"
  [ $rc -eq 0 ] && echo "🟢 selftest 通过" || echo "🔴 selftest 未通过"
  exit $rc
fi

echo "== 复盘必做闸门（$DATE）=="
echo "  台账：$LEDGER"
echo "  草稿目录：${DRAFT_DIR:-<未找到>}"
check "$DATE" "$LEDGER" "$DRAFT_DIR"
rc=$?
[ $rc -eq 0 ] && echo "🟢 复盘必做闸门通过" || echo "🔴 复盘必做闸门未过：先把当日复盘草稿落到草稿目录再过 review_wrapup_gate.sh"
exit $rc
