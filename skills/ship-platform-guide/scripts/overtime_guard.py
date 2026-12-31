#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""超时强制三件套收尾闸门（2026-12-22 用户「这个时间超时了，规则是怎么规定的」追问后立）

背景与根因（取证，非印象）：
  * 规则早已就位——总纲 §7.5 第 4b 条写死三档红线（航次计划8′／自查5′／会议3′），
    命中即"强制三件套"：①深挖根因＋耗时去向表 ②整改落地机器台账(fixes.json+fix_guard verify)
    ③脚本出表(fix_guard report)，并在复盘呈现。
  * 机制也已就位——time_budget_guard.py 按会话原始 timestamp 算端到端墙钟、超线 exit 2。
  * 但**没有强制执行点**：台账行不校验是否超线、复盘段不校验三件套是否落地。
    结果 227B 两单实测 11'50"（超 3'50"）与 7'27"（超 2'27"）双双超线，
    三件套一条没做、台账没记超时、复盘第1段还写"登录 0 次"（实测 4 次账号登录），
    照样绿灯放行——与"动单前没拉两仓""复盘发前没过闸"同一个病：规则有、闸门有、没有强制执行点。

本闸门就是那个强制执行点：
  ① 读 time_budget_guard.py 的判定（本闸门不自算耗时，禁第二套口径）；
  ② 逐单校验三件套是否落地：
     - 耗时去向表：复盘/台账里出现该单"耗时去向表"或环节分解（按墙钟秒拆到环节）；
     - 机器台账：台账行含该单的超时标注（"超时"字样＋超线秒数）；
     - 脚本出表：fixes.json 对应日期组有该单的超时条目（id/fix 含"超时"与单据名）。
  ③ 任一单超线而三件套缺项 → 红灯 + exit 2，拦住收尾。

用法：
  python3 overtime_guard.py --review <复盘草稿.md> --pairs "航次计划:710" "开航前自查:447"
  # --pairs 每项为 "<单据名>:<实耗秒>"，多单用空格分隔；秒数应来自 time_budget_guard.py check 的实算
  python3 overtime_guard.py --selftest
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FIXES = os.path.join(HERE, "fixes.json")
LEDGER = os.path.abspath(os.path.join(HERE, "../references/daily-time-ledger.md"))
BUDGETS = os.path.join(HERE, "time_budgets.json")

# 单据名 → 台账/坑台账里的匹配别名（同一单据在不同文件里的叫法）
# 注意：别名必须是**足够精确**的单据名——"计划""自查"这类泛词会误命中
# （如"超线即强制三件套"里的"计划"、"综合自查"里的"自查"），导致缺项被判成已齐。
ALIAS = {
    "航次计划": ["航次计划"],
    "开航前自查": ["开航前自查"],
    "航次会议": ["航次会议", "航前会议"],
}

# 耗时去向表的标志：要么明写"耗时去向表"，要么出现按墙钟分段的耗时分解
TABLE_MARKERS = ["耗时去向表", "墙钟", "最大类"]


def load_budgets():
    with open(BUDGETS, encoding="utf-8") as f:
        return json.load(f)


def norm_doc(name):
    for k, v in ALIAS.items():
        if name in v:
            return k
    return name


def read_ledger():
    if not os.path.exists(LEDGER):
        return ""
    with open(LEDGER, encoding="utf-8") as f:
        return f.read()


def load_fixes():
    if not os.path.exists(FIXES):
        return {}
    with open(FIXES, encoding="utf-8") as f:
        return json.load(f)


def fixes_has_overtime(fixes, doc, recent_days=3):
    """坑台账里是否有该单的**本轮**超时条目（id 或 fix 含 '超时' 且含单据别名）。

    2026-12-27 231 会议查处：旧版只扫全部日期，任何一天的旧条目（如 228 会议超线）
    都会给新一笔超时顶包 → 231 会议一笔超时条目都没登，闸门照样判「三件套齐备」＝假绿。
    收紧为只认「最近 recent_days 天」的条目；更早的旧条目只能作历史证据，不能顶本轮。
    """
    import datetime
    try:
        cutoff = (datetime.date.today() - datetime.timedelta(days=recent_days)).isoformat()
    except Exception:
        cutoff = ""
    hits = []
    for day, items in fixes.items():
        if day.startswith("_"):
            continue
        if cutoff and day[:10] < cutoff:
            continue
        if not isinstance(items, list):
            continue
        for it in items:
            blob = str(it.get("id", "")) + str(it.get("fix", ""))
            if "超时" not in blob and "超线" not in blob:
                continue
            if any(a in blob for a in ALIAS.get(doc, [doc])):
                hits.append(day)
    return hits


def check_pair(doc, sec, review_text, ledger_text, fixes):
    """返回该单的错误列表；空列表=三件套齐。"""
    errs = []
    budgets = load_budgets()
    table = budgets.get("红线", budgets)
    b = table.get(doc) or table.get(norm_doc(doc))
    if b is None:
        return ["[超时闸门] 未知单据「%s」，time_budgets.json 无对应红线" % doc]
    limit = b.get("红线秒", b.get("seconds")) if isinstance(b, dict) else b
    limit = int(limit)
    if sec <= limit:
        return []  # 未超线，不触发三件套

    over = sec - limit
    blob = (review_text or "") + "\n" + (ledger_text or "")
    doc_alias = ALIAS.get(doc, [doc])

    # ① 耗时去向表
    if not any(m in blob for m in TABLE_MARKERS):
        errs.append(
            "[超时闸门] 『%s』实耗 %s 超红线 %s（超 %s）→ 强制三件套缺①：耗时去向表未落地。"
            "复盘第2段或台账行须按墙钟把耗时拆到环节并点名最大类"
            "（依据：总纲 §7.5 第4b条）" % (doc, fmt(sec), fmt(limit), fmt(over))
        )

    # ② 机器台账
    ledger_line_ok = False
    for ln in (ledger_text or "").split("\n"):
        if "超时" not in ln:
            continue
        if not any(a in ln for a in doc_alias):
            continue
        # 须带超线秒数/时长信息，避免"超时"二字一笔带过
        if re.search(r"超\s*红线|超线", ln) and re.search(r"\d+['′]?\d*[\"″']|exit 2", ln):
            ledger_line_ok = True
            break
    if not ledger_line_ok:
        errs.append(
            "[超时闸门] 『%s』实耗 %s 超红线 %s（超 %s）→ 强制三件套缺②：机器台账未记超时。"
            "daily-time-ledger.md 该单所在行须含『超时』＋『超红线/超线』＋实耗或超线时长"
            "（依据：总纲 §7.5 第4b条）" % (doc, fmt(sec), fmt(limit), fmt(over))
        )

    # ③ 脚本出表（坑台账条目）
    days = fixes_has_overtime(fixes, doc)
    if not days:
        errs.append(
            "[超时闸门] 『%s』实耗 %s 超红线 %s（超 %s）→ 强制三件套缺③：脚本出表未落地。"
            "fixes.json 须有该单的『超时/超线』条目（含单据名），并经 fix_guard.py verify 命中"
            "（依据：总纲 §7.5 第4b条）" % (doc, fmt(sec), fmt(limit), fmt(over))
        )

    return errs


def fmt(sec):
    return "%d'%02d\"" % (sec // 60, sec % 60)


def parse_pairs(pairs):
    out = []
    for p in pairs:
        if ":" not in p:
            continue
        name, sec = p.rsplit(":", 1)
        try:
            out.append((name.strip(), int(sec)))
        except ValueError:
            continue
    return out


def selftest():
    ok = True
    fixes = load_fixes()
    ledger = read_ledger()

    # 反例场景必须与真台账/真坑台账隔离，否则本轮刚补的条目会把反例判成"已齐"——
    # 故反例一律用**空**的 ledger/fixes，只有正例用真数据。
    empty_ledger = ""
    empty_fixes = {}

    # 反例1：超线且三件套全无 → 必须红
    e = check_pair("航次计划", 710, "复盘草稿没有任何去向表", empty_ledger, empty_fixes)
    if len(e) < 3:
        print("❌ selftest 失败：超线且三件套缺失时未报满 3 条")
        for x in e:
            print("   ", x)
        ok = False
    else:
        print("✅ 反例1（超线三件套全缺）→ 报 %d 条，拦下" % len(e))

    # 反例2：超线、只有去向表 → 仍须报缺②缺③
    e = check_pair("航次计划", 710, "耗时去向表：墙钟 00:03:48，最大类＝填表", empty_ledger, empty_fixes)
    if len(e) < 2:
        print("❌ selftest 失败：只有去向表时未报出台账/出表缺失")
        for x in e:
            print("   ", x)
        ok = False
    else:
        print("✅ 反例2（只有去向表）→ 仍报 %d 条，拦下" % len(e))

    # 反例3：超线、去向表与台账齐但坑台账无条目 → 仍须报缺③
    fake_ledger = '| 2026-12-22 | 办单·航次计划 | 【超时·超红线3\'50"】 exit 2 |'
    e = check_pair("航次计划", 710, "耗时去向表：墙钟 00:03:48，最大类＝填表",
                    fake_ledger, empty_fixes)
    if len(e) < 1 or "缺③" not in e[0]:
        print("❌ selftest 失败：坑台账缺条目时未报出缺③")
        for x in e:
            print("   ", x)
        ok = False
    else:
        print("✅ 反例3（缺脚本出表）→ 仍报 %d 条，拦下" % len(e))

    # 正例：未超线 → 不触发
    e = check_pair("航次计划", 400, "", "", empty_fixes)
    if e:
        print("❌ selftest 失败：未超线被误判")
        for x in e:
            print("   ", x)
        ok = False
    else:
        print("✅ 正例（未超线）→ 绿灯，不触发三件套")

    # 正例：三件套齐（自造当轮台账＋坑台账——# 不用真数据：真条目超 recent_days 后被过滤，
    # 自检会随时间自然变红；2026-12-31 实测 12-27 条目过期致本场景恒败）
    from datetime import date
    today = date.today().isoformat()
    good_ledger = '| %s | 办单·航次计划（自检样例） | 02:00:00 | 02:11:50 | 00:11:50 | 【超时·超红线3\'50"】 |' % today
    good_fixes = {today: [{"id": "超时·航次计划 自检样例", "fix": "超时三件套正例", "file": "overtime_guard.py", "key": "selftest"}]}
    e = check_pair("航次计划", 710, "耗时去向表：墙钟 00:03:48，最大类＝填表", good_ledger, good_fixes)
    if e:
        print("❌ selftest 失败：三件套齐备时被误判")
        for x in e:
            print("   ", x)
        ok = False
    else:
        print("✅ 正例（超线但三件套齐备）→ 绿灯放行")

    print("selftest %s" % ("全部通过" if ok else "有失败"))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--review", help="复盘草稿路径（可选，用于查耗时去向表）")
    ap.add_argument("--pairs", nargs="*", default=[], help="'<单据名>:<实耗秒>' 多项")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        return selftest()

    if not args.pairs:
        print("用法：--pairs \"航次计划:710\" \"开航前自查:447\"（秒数取自 time_budget_guard.py check 实算）")
        return 2

    review_text = ""
    if args.review and os.path.exists(args.review):
        with open(args.review, encoding="utf-8") as f:
            review_text = f.read()
    ledger = read_ledger()
    fixes = load_fixes()

    all_errs = []
    for doc, sec in parse_pairs(args.pairs):
        all_errs += check_pair(doc, sec, review_text, ledger, fixes)

    if all_errs:
        print("❌ 超时强制三件套闸门：%d 项不通过" % len(all_errs))
        for e in all_errs:
            print("  -", e)
        print("\n依据：总纲 §7.5 第4b条（超时即强制三件套并当轮复盘呈现）")
        return 2

    print("✅ 超时强制三件套闸门：全部单据齐备（%s）"
          % "、".join("%s %s" % (d, fmt(s)) for d, s in parse_pairs(args.pairs)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
