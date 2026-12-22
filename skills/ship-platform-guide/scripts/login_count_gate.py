#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""登录往返次数闸门（2026-12-21 立）

背景：227 去程实测同一标签连续登三账号互相顶掉，登录往返 9 次、失败重刷 1 次，
      远超"一轮任务内每人只登一次"的规矩，且复盘里只写了"{{船长}}重登一次"＝漏报。
      本闸门把"登录次数"变成机器判据，不再靠自觉。

用法：
  python3 login_count_gate.py --since "2026-12-21 17:35:54" [--max-round-trips 6]
  python3 login_count_gate.py --selftest

判据：
  * 登录往返次数（每读一次验证码算一次往返）> --max-round-trips → 不合规
  * 同一账号成功登录次数 > 2 → 不合规（应为 1 次，重登只允许因 token 失效补登 1 次）
  * 出现登录失败 → 不合规（须如实写进复盘并说明原因）
退出码：0 合规 / 1 不合规 / 2 参数或数据错误
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from session_timing import DEFAULT_JOURNAL, analyze, load_records, parse_when  # noqa: E402

import datetime  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="登录往返次数闸门")
    parser.add_argument("--since", required=False, help="起始时刻，如 '2026-12-21 17:35:54'")
    parser.add_argument("--end", default=None, help="结束时刻")
    parser.add_argument("--journal", default=DEFAULT_JOURNAL)
    parser.add_argument("--max-round-trips", type=int, default=6, help="登录往返上限，默认 6")
    parser.add_argument("--max-per-account", type=int, default=2, help="单账号成功登录上限，默认 2")
    parser.add_argument("--selftest", action="store_true", help="跑内置样例自检")
    args = parser.parse_args()

    if args.selftest:
        return selftest()

    if not args.since:
        print("缺 --since（例：--since '2026-12-21 17:35:54'）", file=sys.stderr)
        return 2

    now = datetime.datetime.now()
    since = parse_when(args.since, now)
    end = parse_when(args.end, now) if args.end else None
    if since is None:
        print("无法解析 --since", file=sys.stderr)
        return 2

    records = load_records(args.journal)
    logins, _, _ = analyze(records, since, end)
    reads = [x for x in logins if x["kind"] == "read"]
    success = [x for x in logins if x["kind"] == "success"]
    fails = [x for x in logins if x["kind"] == "fail"]

    per_account = {}
    for item in success:
        key = item.get("account") or "(未识别)"
        per_account[key] = per_account.get(key, 0) + 1

    problems = []
    if len(reads) > args.max_round_trips:
        problems.append("登录往返 %d 次 > 上限 %d 次" % (len(reads), args.max_round_trips))
    for account, count in sorted(per_account.items()):
        if count > args.max_per_account:
            problems.append("账号 %s 成功登录 %d 次 > 上限 %d 次" % (account, count, args.max_per_account))
    if fails:
        problems.append("出现登录失败 %d 次（失败必须写进复盘并说明根因）" % len(fails))

    print("登录往返 %d 次（上限 %d）｜成功 %d 次｜失败 %d 次"
          % (len(reads), args.max_round_trips, len(success), len(fails)))
    print("分账号：" + ("、".join("%s×%d" % (k, v) for k, v in sorted(per_account.items())) or "无"))
    if problems:
        print("🔴 不合规：")
        for item in problems:
            print("  - " + item)
        return 1
    print("🟢 合规")
    return 0


def selftest():
    """内置样例：正常样本绿、超限样本红、失败样本红。"""
    cases = [
        ("正常：往返3次、每账号1次", [("read", ""), ("success", "{{船长}}"), ("read", ""), ("success", "{{大副}}"), ("read", ""), ("success", "{{轮机长}}")], 0),
        ("超限：往返9次", [("read", "")] * 9 + [("success", "{{大副}}")] * 4 + [("success", "{{船长}}")] * 4, 1),
        ("有失败：往返2次含1次失败", [("read", ""), ("fail", ""), ("read", ""), ("success", "{{船长}}")], 1),
    ]
    ok = True
    for name, seq, expect in cases:
        reads = sum(1 for k, _ in seq if k == "read")
        success = [a for k, a in seq if k == "success"]
        fails = sum(1 for k, _ in seq if k == "fail")
        per = {}
        for a in success:
            per[a] = per.get(a, 0) + 1
        problems = []
        if reads > 6:
            problems.append("往返超限")
        for a, c in per.items():
            if c > 2:
                problems.append("%s 登录 %d 次超限" % (a, c))
        if fails:
            problems.append("含失败")
        got = 1 if problems else 0
        flag = "🟢" if got == expect else "🔴"
        if got != expect:
            ok = False
        print("%s %s → 退出码 %d（期望 %d）" % (flag, name, got, expect))
    print("SELFTEST %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
