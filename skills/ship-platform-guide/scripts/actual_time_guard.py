#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""实算耗时触发闸（豆包230评估 P0-① 整改，2026-12-24）

病根（取证，非印象）：
  230 去程航次计划实耗 00:09:46（586 秒），航次计划红线 8'00"，超 1'46"
  （time_budget_guard check 航次计划 586 → exit 2）；但复盘草稿第1段只写环节
  流水、回避「超时/超线」字样，review_wrapup_gate.sh 第④段原只在草稿出现
  「超时/超线」时才触发三件套 ⇒ 三件套一件没做照样绿灯放行。
  根因＝超线判定挂在「草稿自认」这个可绕过的输入上，而不是「台账实算」。

正解（本脚本即强制执行点）：
  ① 从 daily-time-ledger.md 的「起｜止」两列实算秒数（不信「实算耗时」文本，防编造）；
  ② 只认「办单·」行且排除巡查/巡检，单据名按 time_budgets.json 红线表匹配；
  ③ 限定本轮窗口（默认 12 小时，与开工门留痕窗口一致），超红线即输出
     '<单据>:<实耗秒>' pairs 供 overtime_guard.py 强制三件套；
  ④ 无论草稿写不写「超时/超线」，只要台账实算超线就触发——治「回避字样绕过」。

用法：
  python3 actual_time_guard.py --pairs-only [--ledger <台账>] [--window-sec 43200] [--now-sec <epoch>]
  python3 actual_time_guard.py --selftest
"""
import argparse
import datetime
import json
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LEDGER = os.path.abspath(os.path.join(HERE, "../references/daily-time-ledger.md"))
BUDGETS = os.path.join(HERE, "time_budgets.json")
TZ = datetime.timezone(datetime.timedelta(hours=8))

ROW = re.compile(
    r"^\|\s*(\d{4}-\d{2}-\d{2})\s*\|\s*([^|]+)\|\s*(\d{2}:\d{2}:\d{2})\s*\|\s*"
    r"(\d{2}:\d{2}:\d{2})\s*\|\s*(\d{2}:\d{2}:\d{2})\s*\|"
)


def load_budgets():
    with open(BUDGETS, encoding="utf-8") as f:
        return json.load(f)


def parse_hms(t):
    h, m, s = map(int, t.split(":"))
    return h * 3600 + m * 60 + s


def epoch(day, hms):
    return int(datetime.datetime.strptime(day + " " + hms, "%Y-%m-%d %H:%M:%S")
               .replace(tzinfo=TZ).timestamp())


def doc_of(title):
    """从台账标题取红线单据名；巡查/非办单行返回 None。"""
    if "巡查" in title or "巡检" in title or "办单·" not in title:
        return None
    for doc in ("开航前自查", "航次会议", "航次计划"):
        if doc in title or (doc == "开航前自查" and "开航前自查" in title):
            return doc
    return None


def pairs(ledger_path, window_sec=43200, now_sec=None):
    """返回 [(单据, 实耗秒, 红线秒, 标题)]，仅本轮窗口内超线的办单行。"""
    now = now_sec if now_sec is not None else int(datetime.datetime.now(TZ).timestamp())
    budgets = load_budgets()["红线"]
    if not os.path.exists(ledger_path):
        return []
    out = []
    for ln in open(ledger_path, encoding="utf-8", errors="replace"):
        m = ROW.match(ln)
        if not m:
            continue
        day, title, start, stop, _claimed = m.groups()
        doc = doc_of(title)
        if not doc or doc not in budgets:
            continue
        t0, t1 = epoch(day, start), epoch(day, stop)
        if t0 > now + 60 or now - t0 > window_sec:
            continue  # 非本轮窗口（含未来时刻防编造）
        sec = t1 - t0
        if sec < 0:
            sec += 86400
        red = int(budgets[doc]["红线秒"])
        if sec > red:
            out.append((doc, sec, red, title.strip()[:60]))
    return out


def selftest():
    ok = True
    T = tempfile.mkdtemp()
    now = epoch("2026-12-24", "08:00:00")
    empty = os.path.join(T, "empty.md")
    open(empty, "w", encoding="utf-8").write("")
    # 反例1（正解验证）：台账实算超线、草稿不写「超时」→ 仍输出超线 pairs（治绕过）
    over = os.path.join(T, "over.md")
    open(over, "w", encoding="utf-8").write(
        "| 2026-12-24 | 办单·230去程航次计划 | 07:49:00 | 07:58:46 | 00:09:46 | 未提超时二字 |\n"
        "| 2026-12-24 | 规则维护·无关行 | 07:50:00 | 07:55:00 | 00:05:00 | 不计 |\n"
    )
    got = pairs(over, 43200, now)
    if len(got) == 1 and got[0][0] == "航次计划" and got[0][1] == 586:
        print("✅ 反例1（台账实算 586s 超线、草稿回避字样）→ 抓到 航次计划:586")
    else:
        print("❌ selftest 失败：实算超线未被抓到", got)
        ok = False
    # 正例1：未超线 → 无 pairs
    under = os.path.join(T, "under.md")
    open(under, "w", encoding="utf-8").write(
        "| 2026-12-24 | 办单·231航次计划 | 07:50:00 | 07:55:00 | 00:05:00 | 未超线 |\n"
    )
    if not pairs(under, 43200, now):
        print("✅ 正例1（未超线）→ 不触发")
    else:
        print("❌ selftest 失败：未超线被误判")
        ok = False
    # 正例2：巡查行/非办单行/窗口外行不误纳
    mixed = os.path.join(T, "mixed.md")
    open(mixed, "w", encoding="utf-8").write(
        "| 2026-12-24 | 办单·航次计划首页巡查代点 | 07:40:00 | 07:58:00 | 00:18:00 | 巡查非新办 |\n"
        "| 2026-12-20 | 办单·230航次计划 | 07:40:00 | 07:58:00 | 00:18:00 | 窗口外 |\n"
    )
    if not pairs(mixed, 43200, now):
        print("✅ 正例2（巡查/窗口外不误纳）→ 不触发")
    else:
        print("❌ selftest 失败：巡查或窗口外行被误纳")
        ok = False
    # 正例3：空台账
    if not pairs(empty, 43200, now):
        print("✅ 正例3（空台账）→ 不触发")
    else:
        print("❌ selftest 失败：空台账被误判")
        ok = False
    shutil.rmtree(T)
    print("selftest %s" % ("全部通过" if ok else "有失败"))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs-only", action="store_true")
    ap.add_argument("--ledger", default=LEDGER)
    ap.add_argument("--window-sec", type=int, default=43200)
    ap.add_argument("--now-sec", type=int, default=None)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    got = pairs(a.ledger, a.window_sec, a.now_sec)
    if a.pairs_only:
        seen, out = set(), []
        for doc, sec, red, title in got:
            if doc not in seen:
                seen.add(doc)
                out.append("%s:%d" % (doc, sec))
        print(" ".join(out))
        return 2 if got else 0
    for doc, sec, red, title in got:
        print("%s %d'%02d\" > 红线 %d'%02d\"  [%s]" %
              (doc, sec // 60, sec % 60, red // 60, red % 60, title))
    return 2 if got else 0


if __name__ == "__main__":
    sys.exit(main())
