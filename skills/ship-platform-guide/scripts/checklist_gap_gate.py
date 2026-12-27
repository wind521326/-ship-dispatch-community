#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""清单补项闸（豆包出品，2026-12-23 船长「清单由你负责主要维护，发现漏点复盘后立即加进清单」定）

判据：复盘稿若点了"漏"（漏点/漏了/漏项），当期（稿名日期）必须在对应单据的
      必列项文件里留下至少一条当日补入记录；只写"下次注意"不入清单＝红。

★GF-49（2026-12-24 12:35 助手落地）：原判据只认**日期字符串**（`2026-12-24` 或
"补入 2026-12-24"）出现在清单正文，而清单条目真实体例是 `- [GF-48] 一句话要点`、
**正文可以完全不带日期** ⇒ 豆包 230 轮真补了 GF-48/GP-33 两条仍被判红。
更正：日期痕迹**或该稿点名的坑编号**（`GF-/GP-/VP-/HY-/ZK-/YP-/YJ-/KB-/TM-/FL-`）
任一命中即认定已补；两者皆无才算漏补。

用法：python3 checklist_gap_gate.py <复盘稿.md>
      python3 checklist_gap_gate.py --selftest
退出码：0 通过或无漏点 / 1 漏点未补清单 / 2 用法错
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# 守卫式：默认仍读真实必列项目录；仅自测（--selftest）用 CHECKLIST_DIR 指临时目录，
# 免得自检正例被"真实清单里没有当日补入记录"误判红灯。默认行为一字未变。
# ★GF-49：MUSTDIR 必须在**每次判定时**从环境读取——原为模块加载期求值的常量，
#   自检里改 os.environ["CHECKLIST_DIR"] 不生效 ⇒ 反例读到真目录、假绿。
def _mustdir():
    return os.environ.get("CHECKLIST_DIR") or os.path.join(HERE, "..", "references", "checklists", "必列项")
DOC2MUST = {
    "航次会议": "航次会议.md", "航次计划": "航次计划.md",
    "开航前自查": "开航前自查.md", "应急演习": "应急演习.md",
    "月度维护": "月度维护.md",
}
PITFALL_ID = re.compile(r"\b(?:GF|GP|VP|HY|ZK|YP|YJ|KB|TM|FL)-\d+\b")


def _has_marker(body, day, draft_txt):
    """清单里是否留下"已补入"痕迹：日期痕迹 **或** 该稿点名的坑编号。

    GF-49 更正点：原实现只认日期，与清单真实体例脱节 ⇒ 真补了也判红。
    """
    if day and day in body:
        return True
    if day and ("补入 %s" % day) in body:
        return True
    for pid in PITFALL_ID.findall(draft_txt or ""):
        if pid in body:
            return True
    return False


def _judge(draft_path):
    """跑一遍判据，返回 (退出码, 打印文本列表)。"""
    out = []
    if not draft_path or not os.path.exists(draft_path):
        return 2, ["[用法] python3 checklist_gap_gate.py <复盘稿.md>"]
    txt = open(draft_path, encoding="utf-8", errors="replace").read()
    m = re.search(r"(20\d{6})", os.path.basename(draft_path))
    day = "%s-%s-%s" % (m.group(1)[:4], m.group(1)[4:6], m.group(1)[6:]) if m else ""

    # 只看"漏"字出现，且带坑编号或"漏项/漏点"字样
    # ★GF-57：先剔除整改闸报告固定用语「命中0漏／0漏／无漏项」，
    #   否则「fix_guard verify 2/2 命中0漏」被误判为点了漏点，强制要求补必列项＝假红。
    clean = re.sub(r"命中\s*0\s*漏|0\s*漏|无漏项|漏点行|漏点提取|漏点所属", "", txt)
    # ★（与 GF-57 同源）：跨端共写的 fixes.json「他端环境条目」在整改表里带「不计本端漏项」字样，
    #   那是台账用词、不是本轮复盘点的漏点 ⇒ 剔除含「他端」的表格行，防误红（与 GF-57 同源）。
    clean = "\n".join(l for l in clean.split("\n") if "他端" not in l)
    leak = re.findall(r"[^\n]{0,30}漏[^\n]{0,40}", clean)
    if not leak:
        return 0, ["✅ 复盘未点漏点，不触发清单补项校验"]

    # 只认"漏"字所在行的单据——三单全景待办里顺带提到的单据不算漏点所属
    leak_txt = "\n".join(leak)
    docs = [d for d in DOC2MUST if d in leak_txt]
    if not docs:
        # 漏点行没点名单据：只要任一必列项有补入痕迹即放行（防误红）
        for d in DOC2MUST:
            p = os.path.join(_mustdir(), DOC2MUST[d])
            if os.path.exists(p) and _has_marker(open(p, encoding="utf-8", errors="replace").read(), day, txt):
                return 0, ["✅ 漏点已补进必列项（%s，%s）" % (d, day)]
        docs = ["航次计划"]
    bad = []
    for d in docs:
        p = os.path.join(_mustdir(), DOC2MUST[d])
        body = ""
        if os.path.exists(p):
            body = open(p, encoding="utf-8", errors="replace").read()
        if _has_marker(body, day, txt):
            continue
        bad.append(d)
    if bad:
        out.append("❌ 复盘点了漏点，但必列项没补：%s" % "、".join(bad))
        out.append("   正解：立即在 references/checklists/必列项/<单据>.md 加一条"
                   "『- [编号/日期 漏] 一句话要点（补入 %s，漏的表现）』" % (day or "本期"))
        out.append("   注意：这是清单维护主责——漏点不补进必列项，下轮还会因为关键词没命中被筛掉。")
        return 1, out
    return 0, ["✅ 漏点已补进必列项（%s，%s）" % ("、".join(docs), day or "本期")]


def _selftest():
    """★GF-49 自检：改了判据的闸必须自带红绿双向自检，否则下轮无从发现判据被改坏。

    每个反例用**独立目录 + 独立稿**（原版共用目录，文件被后一反例覆盖，
    反例2 读到反例3 留下的 GP-32 条目 ⇒ 假绿）。自检全程不碰真实清单。
    """
    import tempfile
    t = tempfile.mkdtemp(prefix="checklist_gap_selftest_")
    d = "2026-12-24"
    dr = os.path.join(t, "r1.md")
    open(dr, "w", encoding="utf-8").write(
        "【复盘行动】\n1. 本次耗时：x\n2. 复盘发现：\n   - 坑1【GF-48 漏】航次计划 漏点了 GP-32 的验证码读图\n"
        "3. 已落地整改与提速：\n   - 已落坑库 GP-32\n4. 未落地项及理由：无\n")
    dr4 = os.path.join(t, "r4.md")
    open(dr4, "w", encoding="utf-8").write("【复盘行动】\n1. 本次耗时：x\n2. 复盘发现：ok\n")

    def _mk(tag):
        md = os.path.join(t, "must_" + tag)
        os.makedirs(md, exist_ok=True)
        return md

    cases = []
    # 反例1：清单只写编号不带日期（真补了）→ 应放行（GF-49 修复点）
    md = _mk("c1")
    open(os.path.join(md, "航次计划.md"), "w", encoding="utf-8").write("- [GF-48] 一句话要点\n")
    os.environ["CHECKLIST_DIR"] = md
    rc, _ = _judge(dr)
    cases.append(("反例1 清单只写编号不带日期（真补了）应放行", rc == 0))
    # 反例2：清单里没有本稿坑号 → 应判红
    md = _mk("c2")
    open(os.path.join(md, "航次计划.md"), "w", encoding="utf-8").write("- [VP-01] 别的条目\n")
    os.environ["CHECKLIST_DIR"] = md
    rc, _ = _judge(dr)
    cases.append(("反例2 清单未补应判红", rc == 1))
    # 反例3：带日期的补入记录 → 放行（老口径不能被改坏）
    md = _mk("c3")
    open(os.path.join(md, "航次计划.md"), "w", encoding="utf-8").write(
        "- [GP-32 漏] 读码要点（补入 %s，漏的表现：首登连错）\n" % d)
    os.environ["CHECKLIST_DIR"] = md
    rc, _ = _judge(dr)
    cases.append(("反例3 带日期补入记录放行（老口径不回归）", rc == 0))
    # 反例4：没点漏点 → 直接放行
    os.environ["CHECKLIST_DIR"] = _mk("c4")
    rc, _ = _judge(dr4)
    cases.append(("反例4 未点漏点直接放行", rc == 0))
    # 反例5：稿不存在 → 用法错
    os.environ["CHECKLIST_DIR"] = _mk("c5")
    rc, _ = _judge(os.path.join(t, "nope.md"))
    cases.append(("反例5 稿不存在返回用法错", rc == 2))
    # 反例6：漏点行点名「开航前自查」时，只查该单据的清单（不得用别的单据清单顶替）
    dr6 = os.path.join(t, "r6.md")
    open(dr6, "w", encoding="utf-8").write(
        "【复盘行动】\n1. 本次耗时：x\n2. 复盘发现：\n   - 坑1【GF-50 漏】开航前自查 漏点了 GP-32\n"
        "3. 已落地整改与提速：\n   - 已落坑库 GP-32\n4. 未落地项及理由：无\n")
    md = _mk("c6")
    open(os.path.join(md, "开航前自查.md"), "w", encoding="utf-8").write("- [VP-09] 不相关条目\n")
    os.environ["CHECKLIST_DIR"] = md
    rc, _ = _judge(dr6)
    cases.append(("反例6 点名单据的清单未补应判红（不拿别单据清单顶替）", rc == 1))
    # 反例7（GF-57）：复盘仅含整改闸固定用语「命中0漏」→ 不点漏点，直接放行
    dr7 = os.path.join(t, "r7.md")
    open(dr7, "w", encoding="utf-8").write(
        "【复盘行动】\n1. 本次耗时：x\n2. 复盘发现：ok\n"
        "3. 已落地整改与提速：闸门实测 fix_guard verify 2/2 命中0漏\n4. 未落地项及理由：无\n")
    os.environ["CHECKLIST_DIR"] = _mk("c7")
    rc, _ = _judge(dr7)
    cases.append(("反例7 固定用语『命中0漏』不误判漏点（GF-57）", rc == 0))
    # 反例8（GF-59）：fix_guard report 原文中的「漏点行／漏点提取」属闸门术语，不误判点了漏点
    dr8 = os.path.join(t, "r8.md")
    open(dr8, "w", encoding="utf-8").write(
        "【复盘行动】\n1. 本次耗时：x\n2. 复盘发现：ok\n"
        "3. 已落地整改与提速：checklist_gap_gate.py 在提取漏点行前剔除固定用语；"
        "fix_guard report 含『漏点提取』术语\n4. 未落地项及理由：无\n")
    os.environ["CHECKLIST_DIR"] = _mk("c8")
    rc, _ = _judge(dr8)
    cases.append(("反例8 闸门术语『漏点行/漏点提取』不误判漏点（GF-59）", rc == 0))
    ok = True
    for name, good in cases:
        print("%s %s" % ("✅" if good else "❌", name))
        if not good:
            ok = False
    passed = sum(1 for _, g in cases if g)
    print("CHECKLIST_GAP_GATE SELFTEST %s（%d/%d）" % ("PASS" if ok else "FAIL", passed, len(cases)))
    sys.exit(0 if ok else 1)


def _main():
    if "--selftest" in sys.argv:
        return _selftest()
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    rc, out = _judge(args[0] if args else "")
    for line in out:
        print(line)
    return rc


if __name__ == "__main__":
    sys.exit(_main())
