#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
开工门读坑回访闸门（2026-12-22 豆包 P1「开工门读坑闭环回访」整改）。
目的：坑写进库不算数，要能回答「这一单开工门到底读了哪几篇、命中哪几条」，
      并周统计「零命中坑」——长期零命中的坑要么过时、要么映射关键词失效，须复核。

命令：
  python3 pitfall_visit_gate.py report [天数]   # 出读坑回访表（默认近7天）
  python3 pitfall_visit_gate.py --selftest       # 自检
"""
import sys, os, re, glob, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
REFS = os.path.abspath(os.path.join(HERE, "../references"))
LOGDIR = os.path.join(REFS, "preflight-logs")
PITDIR = os.path.join(REFS, "pitfalls")

# 任务名 → 坑篇映射（与 preflight_gate.sh ③之二保持一致）
TASK_MAP = {
    "航次计划.md": ["航次计划", "航次指令", "voyage"],
    "航次会议.md": ["会议", "例会", "meeting"],
    "开航前自查.md": ["自查", "selfcheck", "开航前"],
    "月度维护.md": ["月保", "月度", "维护", "maintenance"],
    "应急演习.md": ["演习", "训练", "drill"],
    "进出港报告.md": ["进出港", "进港", "出港", "port"],
    "规则与复盘坑.md": ["规则", "复盘", "改规", "review"],
    "脱敏与还原.md": ["脱敏", "还原", "desens"],
    "飞轮与备份.md": ["飞轮", "备份", "出包", "backup"],
}


def pitfall_ids(path):
    if not os.path.isfile(path):
        return []
    return re.findall(r'^###\s+([A-Z]{2}-\d+)\s', open(path, encoding="utf-8").read(), re.M)


def all_pitfall_files():
    return sorted(os.path.basename(p) for p in glob.glob(os.path.join(PITDIR, "*.md"))
                  if os.path.basename(p) not in ("README.md",))


def parse_logs(days):
    """返回 [(任务名, 日期, 读到的坑篇集合, 判定), ...]"""
    cutoff = datetime.date.today() - datetime.timedelta(days=days)
    rows = []
    for p in sorted(glob.glob(os.path.join(LOGDIR, "*.actions"))):
        m = re.match(r'(\d{8})-', os.path.basename(p))
        if not m:
            continue
        try:
            d = datetime.datetime.strptime(m.group(1), "%Y%m%d").date()
        except ValueError:
            continue
        if d < cutoff:
            continue
        txt = open(p, encoding="utf-8").read()
        # 只读坑功能上线后（含 _index 标记）的留痕，上线前的旧留痕不计入回访，避免误报"缺"
        if "read:shared:pitfalls/_index" not in txt:
            continue
        task = re.sub(r'^\d{8}-\d{6}-', '', os.path.basename(p))[:-len(".actions")]
        read = set(re.findall(r'read:shared:pitfalls/([^\s]+\.md)', txt))
        # 期望篇目：通用篇 + 任务名命中的单据篇
        expect = {"通用-平台机制坑.md"}
        for f, kws in TASK_MAP.items():
            if any(k in task for k in kws):
                expect.add(f)
        missing = expect - read
        rows.append((task, d.isoformat(), read, "OK" if not missing else "缺:" + ",".join(sorted(missing))))
    return rows


def cmd_report(days):
    print(f"=== 开工门读坑回访（近 {days} 天）===")
    rows = parse_logs(days)
    if not rows:
        print("  近 %d 天无开工门留痕（无办单动作）" % days)
    read_files = set()
    for task, d, read, judge in rows:
        for f in sorted(read):
            read_files.add(f)
        detail = "、".join(f"{f}({len(pitfall_ids(os.path.join(PITDIR, f)))}条)" for f in sorted(read)) or "无"
        print(f"  | {d} | {task} | 读 {detail} | {judge} |")
    # 零命中坑：坑库篇目中从未被任何开工门读到的
    zero = [f for f in all_pitfall_files() if f not in read_files]
    print(f"\n  零命中坑篇（近 {days} 天开工门从未读到，须复核是否过时或映射关键词失效）：")
    if zero:
        for f in zero:
            ids = pitfall_ids(os.path.join(PITDIR, f))
            print(f"    · {f}（{len(ids)} 条：{','.join(ids[:6])}{'…' if len(ids)>6 else ''}）")
    else:
        print("    无（全部坑篇近 %d 天均被读到）" % days)
    print("\n  （本表由 pitfall_visit_gate.py report 生成；读坑记录源自 preflight-logs/*.actions）")
    return 0


def selftest():
    ok = True
    # 正例：坑库篇目能读出编号
    ids = pitfall_ids(os.path.join(PITDIR, "通用-平台机制坑.md"))
    if len(ids) >= 10 and "GP-01" in ids:
        print("  ✅ 场景1 坑编号解析正常（GP-01 等 %d 条）" % len(ids))
    else:
        print("  ❌ 场景1 坑编号解析失败"); ok = False
    # 正例：TASK_MAP 覆盖全部单据篇（除通用篇）
    mapped = set(TASK_MAP) | {"通用-平台机制坑.md"}
    missing = set(all_pitfall_files()) - mapped
    if not missing:
        print("  ✅ 场景2 任务→坑篇映射覆盖全部坑篇（无零映射死坑）")
    else:
        print("  ❌ 场景2 以下坑篇无任务映射：%s" % missing); ok = False
    print("SELFTEST PASS" if ok else "SELFTEST FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["--selftest"]:
        sys.exit(selftest())
    elif a[:1] == ["report"]:
        days = int(a[1]) if len(a) > 1 else 7
        sys.exit(cmd_report(days))
    else:
        print(__doc__)
        sys.exit(2)
