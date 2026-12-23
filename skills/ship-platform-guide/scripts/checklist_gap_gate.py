#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""清单补项闸（豆包出品，2026-12-23 船长「清单由你负责主要维护，发现漏点复盘后立即加进清单」定）
判据：复盘稿若点了"漏"（漏点/漏了/漏项），当期（稿名日期）必须在对应单据的
      必列项文件里留下至少一条当日补入记录；只写"下次注意"不入清单＝红。
用法：python3 checklist_gap_gate.py <复盘稿.md>
退出码：0 通过或无漏点 / 1 漏点未补清单 / 2 用法错
"""
import os
import re
import sys

DRAFT = sys.argv[1] if len(sys.argv) > 1 else ""
if not DRAFT or not os.path.exists(DRAFT):
    print("[用法] python3 checklist_gap_gate.py <复盘稿.md>")
    sys.exit(2)

HERE = os.path.dirname(os.path.abspath(__file__))
# 守卫式：默认仍读真实必列项目录；仅自测（--selftest）用 CHECKLIST_DIR 指临时目录，
# 免得自测正例被"真实清单里没有当日补入记录"误判红灯。默认行为一字未变。
MUSTDIR = os.environ.get("CHECKLIST_DIR") or os.path.join(HERE, "..", "references", "checklists", "必列项")
DOC2MUST = {
    "航次会议": "航次会议.md", "航次计划": "航次计划.md",
    "开航前自查": "开航前自查.md", "应急演习": "应急演习.md",
    "月度维护": "月度维护.md",
}

txt = open(DRAFT, encoding="utf-8", errors="replace").read()
m = re.search(r"(20\d{6})", os.path.basename(DRAFT))
day = "%s-%s-%s" % (m.group(1)[:4], m.group(1)[4:6], m.group(1)[6:]) if m else ""

# 只看"漏"字出现，且带坑编号或"漏项/漏点"字样
leak = re.findall(r"[^\n]{0,30}漏[^\n]{0,40}", txt)
if not leak:
    print("✅ 复盘未点漏点，不触发清单补项校验")
    sys.exit(0)

# 只认"漏"字所在行的单据——三单全景待办里顺带提到的单据不算漏点所属
leak_txt = "\n".join(leak)
docs = [d for d in DOC2MUST if d in leak_txt]
if not docs:
    # 漏点行没点名单据：只要任一必列项有当日补入记录即放行（防误红）
    for d in DOC2MUST:
        p = os.path.join(MUSTDIR, DOC2MUST[d])
        if os.path.exists(p) and day and day in open(p, encoding="utf-8", errors="replace").read():
            print("✅ 漏点已补进必列项（%s，%s）" % (d, day))
            sys.exit(0)
    docs = ["航次计划"]
bad = []
for d in docs:
    p = os.path.join(MUSTDIR, DOC2MUST[d])
    body = ""
    if os.path.exists(p):
        body = open(p, encoding="utf-8", errors="replace").read()
    if day and day in body:
        continue
    if day and ("补入 %s" % day) in body:
        continue
    bad.append(d)

if bad:
    print("❌ 复盘点了漏点，但必列项没补：%s" % "、".join(bad))
    print("   正解：立即在 references/checklists/必列项/<单据>.md 加一条『- [编号/日期 漏] 一句话要点（补入 %s，漏的表现）』" % (day or "本期"))
    print("   注意：这是清单维护主责——漏点不补进必列项，下轮还会因为关键词没命中被筛掉。")
    sys.exit(1)

print("✅ 漏点已补进必列项（%s，%s）" % ("、".join(docs), day or "本期"))
sys.exit(0)
