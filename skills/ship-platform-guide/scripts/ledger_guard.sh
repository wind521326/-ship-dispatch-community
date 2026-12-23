#!/usr/bin/env bash
# 台账结构闸门：防止两端追加台账时黏行、放错位置、字段残缺
# 规则依据：台账惯例"最新在最上"，每条记录必须独占一行、字段以 | 分隔
set -u
source "$(dirname "${BASH_SOURCE[0]}")/lib_path.sh"
PKG="$(resolve_pkg_root)"
LEDGER="${1:-$PKG/skills/ship-platform-guide/references/daily-time-ledger.md}"
fail=0
echo "== 台账结构闸门 =="

if [ ! -f "$LEDGER" ]; then
  echo "  ERR 台账文件不存在: $LEDGER"
  exit 1
fi

python3 - "$LEDGER" <<'PY'
import sys, re
p = sys.argv[1]
raw = open(p, 'rb').read()
txt = raw.decode('utf-8')
lines = txt.split('\n')
fail = 0

# 1. 黏行检测：行首是记录头，且行内出现" || 20xx-xx-xx |"（拼接符后紧跟记录头）→ 两段被挤成一行
bad = []
for i, l in enumerate(lines, 1):
    if not re.match(r'^\|\s*20\d\d-\d\d-\d\d\s*\|', l.strip()):
        continue
    # 拼接符 " || " 后紧跟日期记录头 = 黏行；历史记录正文里引用表格片段不算
    if re.search(r'\|\|\s*20\d\d-\d\d-\d\d\s*\|', l):
        bad.append((i, l[:70]))
if bad:
    for i, snip in bad:
        print(f"  ERR 第{i}行 黏连两段记录（' || ' 拼接所致）: {snip}...")
    fail = 1
else:
    print("  OK 无黏行（每条记录独占一行）")

# 2. 排序检测：首行记录时间必须不早于末行（最新在最上）
# 2026-12-17 补时刻比较：原版只比日期，同一天的多条记录（如第二账号把 21:45 的新记录
# 加到表尾，而首行是同一天的更早记录）会被误判为"排序符合"而放行 —— 实测漏过一次。
# 现按「日期+时刻」合成可比较键；时刻缺失时退化为仅比日期。
tab = [l for l in lines if l.strip().startswith('|')]
def ts(l):
    m = re.search(r'\|\s*(\d{4}-\d{2}-\d{2})\s*\|\s*([^|]*?)\s*\|', l)
    return m.group(1) if m else None
def hhmm(l):
    m = re.search(r'\|\s*(\d{2}:\d{2}(?::\d{2})?)\s*\|', l)
    return m.group(1) if m else ''
def sortkey(l):
    """排序键：日期 + 该行中出现的时刻（取第一个形如 HH:MM(:SS) 的时间戳字段）。
    记录格式为 | 日期 | 标题 | 起 | 止 | 时长 | 正文 |，故取第 3 个竖线后的时刻。"""
    d = ts(l)
    if not d:
        return None
    # 取该行所有 HH:MM(:SS)，取最靠前的一个作为该记录的"起"
    times = re.findall(r'\b(\d{2}:\d{2}(?::\d{2})?)\b', l)
    t = times[0] if times else ''
    if len(t) == 5:
        t = t + ':00'
    return (d, t) if t else (d, '')
if len(tab) >= 2:
    t_first, t_last = ts(tab[0]), ts(tab[-1])
    if t_first and t_last and t_first < t_last:
        print(f"  ERR 首行日期 {t_first} 早于末行 {t_last}，违反「最新在最上」惯例")
        fail = 1
    else:
        k_first, k_last = sortkey(tab[0]), sortkey(tab[-1])
        if k_first and k_last and k_first < k_last:
            print(f"  ERR 首行时刻 {k_first[1] or '(无)'} 早于末行 {k_last[1] or '(无)'}"
                  f"（同为 {t_first}），违反「最新在最上」惯例：新记录应插到表首")
            fail = 1
        else:
            print("  OK 排序符合「最新在最上」")

# 3. 末行换行符（追加黏行的根因）
if not raw.endswith(b'\n'):
    print("  ERR 文件末尾缺换行符（下次追加会与末行黏连）")
    fail = 1
else:
    print("  OK 末尾换行符存在")

# 4. 表格行数与「| 2026-」记录数一致（无被挤成非表格行的残片）
n_tab = len(tab)
n_rec = sum(1 for l in lines if re.match(r'^\|\s*20\d\d-\d\d-\d\d\s*\|', l))
if n_tab != n_rec:
    print(f"  WARN 表格行 {n_tab} 与记录行 {n_rec} 不一致，检查是否有记录被拆坏")
else:
    print("  OK 记录行数与表格行数一致")

# 5. 字段齐全校验（2026-12-22 豆包台账瘦身整改）：每条记录至少 6 个字段
#    | 日期 | 类型·标题 | 起 | 止 | 实算耗时 | 一句话结论 |
#    只校验结构字段齐全，**不约束正文长度、不追溯历史行**（历史取证链不毁）。
bad_fields = []
for i, l in enumerate(lines, 1):
    if not re.match(r'^\|\s*20\d\d-\d\d-\d\d\s*\|', l.strip()):
        continue
    cols = [c.strip() for c in l.strip().strip('|').split('|')]
    # 正文内可能含 '|'，故只要求前 5 列非空且总列数 >= 6
    if len(cols) < 6 or any(not cols[j] for j in range(5)):
        bad_fields.append((i, len(cols), l[:70]))
if bad_fields:
    for i, n, snip in bad_fields:
        print(f"  ERR 第{i}行 结构字段残缺（列数 {n} < 6 或前5列有空）: {snip}...")
    fail = 1
else:
    print("  OK 字段齐全（每条记录 >=6 列、前5列非空，不约束正文长度）")

sys.exit(fail)
PY
rc=$?
[ $rc -ne 0 ] && fail=1
# 4. 复盘必做联动（2026-12-23 立）：当日台账有记录 → 必须有同日期复盘草稿，否则"只报状态不写复盘"仍能过闸
case "$LEDGER" in
  *daily-time-ledger.md)
    if [ -f "$(dirname "${BASH_SOURCE[0]}")/wrapup_required_gate.sh" ]; then
      echo "== 复盘必做联动 =="
      bash "$(dirname "${BASH_SOURCE[0]}")/wrapup_required_gate.sh" --ledger "$LEDGER" || fail=1
    fi ;;
esac
if [ $fail -eq 0 ]; then echo "  ✅ 台账结构闸门通过"; else echo "  ❌ 台账结构闸门未过"; fi
exit $fail
