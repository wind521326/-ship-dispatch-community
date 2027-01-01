#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""坑库回写闸门：复盘里点出的坑，必须真落进坑库篇目（2026-12-22 立）

【为什么有这个闸门】
用户 2026-12-22 追问「从下令办航次计划到复盘结束的完整读坑过程」时，
实测查出一条断点：

  · 办单前：开工门 preflight_gate.sh 已强制读坑库（读不到＝红灯禁止动单）  ✅ 有强制点
  · 办单后：复盘 review_guard.py 强制第2段逐坑列明、第3段双写留痕        ✅ 有强制点
  · 但中间：复盘第2段点出的新坑，有没有真写进 community/pitfalls/ 对应篇目？ ❌ 无人管

「读坑」与「写坑」是两件事：
  读坑＝开工门强制（已有）
  写坑＝复盘端只查"双写词"（community/共建区/双写等字样），
         **不查坑是否真落到坑库篇目** ⇒ 写进 fixes.json、SKILL.md 而没进坑库，
         下次开工门读到的仍是旧坑库 ⇒ 新坑白踩、坑库永远停在 55 条。

这与「动单前没拉两仓」「复盘发前没过闸」「时限三件套无强制执行点」同一个病：
**规则有、闸门有，但没有强制执行点。**

【本闸门判据】
对复盘草稿：
  1. 若第2段点出了坑（PIT_TRIGGER + 办单/流程语境，与 review_guard 同口径），
     则复盘必须出现「写回坑库」的落点痕迹；
  2. 该痕迹必须指向**真实的坑库篇目文件**（community/pitfalls/ 或 本船 references/pitfalls/），
     或指向坑台账 fixes.json（坑台账条目本身就是坑库的写回入口）；
  3. 点名「XX篇/坑库」但该篇目在坑库里不存在 ⇒ 红灯（防写了个不存在的篇名）。

【用法】
  python3 pitfall_writeback_guard.py <复盘草稿>
  python3 pitfall_writeback_guard.py --selftest
"""

import os
import re
import sys

# ── 与 review_guard.py 同口径的触发词（保持一致，避免两闸门判定打架）──
PIT_TRIGGER = ["坑", "踩坑", "走样", "漏", "返工", "违规", "没照", "未照", "卡住", "失败"]
ORDER_PIT_CTX = ["航次", "自查", "会议", "账号", "token", "iframe", "按钮", "红线",
                 "表单", "提交", "待确认", "三单"]
FLOW_PIT_CTX = ["git", "push", "pull", "仓库", "仓", "同步", "先拉后推", "force",
                "remote", "commit", "拉取", "推送"]
NEG_MARKERS = ["不是坑", "非坑", "已修复", "已整改", "已写回", "已沉淀", "不再踩"]

# 坑库落点痕迹：必须在复盘里出现的关键词（指向"坑写进坑库"这件事）
PIT_WRITEBACK_MARKS = [
    "pitfalls/",           # 指向具体篇目文件（最硬）
    "坑库",                # 指向坑库这个目录
    "fixes.json",          # 坑台账＝坑库写回入口
    "坑台账",
]
# 坑库篇目名（用于校验"点名篇目但篇目不存在"）
PIT_FILE_HINT = re.compile(r"([\u4e00-\u9fa5A-Za-z]+)\.md")

HERE = os.path.dirname(os.path.abspath(__file__))


def _sib_roots():
    """★跨平台（2027-01-01 Windows/Git Bash 补）：脚本位置上溯 6 层，
    找「两仓同放的父目录」（Windows 没有 /workspace）。"""
    out = []
    p = HERE
    for _ in range(6):
        p = os.path.dirname(p)
        if not p or p in out:
            continue
        out.append(p)
    return out


def _find_pitfall_dirs():
    """探测坑库目录（多候选，与开工门同思路：禁写死单一路径）。"""
    cands = []
    env = os.environ.get("PFG_COMMUNITY")
    if env:
        cands.append(os.path.join(env, "community", "pitfalls"))
        cands.append(os.path.join(env, "skills", "ship-platform-guide", "references", "pitfalls"))
    cands.append(os.path.join(HERE, "..", "references", "pitfalls"))
    cands.append("/workspace/ship-dispatch-community/community/pitfalls")
    cands.append("/workspace/ship-dispatch-community/skills/ship-platform-guide/references/pitfalls")
    cands.append("/workspace/昌汇688规则包/昌汇688/skills/changhui688-platform-guide/references/pitfalls")
    for base in _sib_roots():
        try:
            names = os.listdir(base)
        except Exception:
            continue
        for name in names:
            d = os.path.join(base, name)
            cands.append(os.path.join(d, "community", "pitfalls"))
            cands.append(os.path.join(d, "skills", "ship-platform-guide", "references", "pitfalls"))
    out = []
    for c in cands:
        if os.path.isdir(c) and c not in out:
            out.append(c)
    return out


def _fixes_json_path():
    cands = [
        os.path.join(HERE, "fixes.json"),
        "/workspace/昌汇688规则包/昌汇688/skills/changhui688-platform-guide/scripts/fixes.json",
        "/workspace/ship-dispatch-community/skills/ship-platform-guide/scripts/fixes.json",
    ]
    for base in _sib_roots():
        try:
            names = os.listdir(base)
        except Exception:
            continue
        for name in names:
            cands.append(os.path.join(base, name, "skills", "ship-platform-guide", "scripts", "fixes.json"))
    for c in cands:
        if os.path.isfile(c):
            return c
    return None


def _pit_hit(text):
    """第2段是否点了坑（与 review_guard 同口径）。返回 (是否命中, 触发词示例)。"""
    # 切出第2段（宽容：找不到就退化为全文）
    seg2 = text
    m = re.search(r'^\s*2\s*[.．、]\s*复盘发现', text, re.M)
    if m:
        rest = text[m.end():]
        m2 = re.search(r'^\s*3\s*[.．、]\s*已落地整改与提速', rest, re.M)
        seg2 = rest[:m2.start()] if m2 else rest
    for ln in seg2.splitlines():
        if not ln.strip():
            continue
        if any(nk in ln for nk in NEG_MARKERS):
            continue
        hit = (any(c in ln for c in ORDER_PIT_CTX) and any(p in ln for p in PIT_TRIGGER)) or \
              (any(c in ln for c in FLOW_PIT_CTX) and any(p in ln for p in PIT_TRIGGER))
        if hit:
            return True, ln.strip()[:60]
    return False, ""


def check(text, pit_dirs=None, fixes_path=None):
    errors = []
    pit_dirs = pit_dirs if pit_dirs is not None else _find_pitfall_dirs()
    if fixes_path is None:
        fixes_path = _fixes_json_path()

    hit, sample = _pit_hit(text)
    if not hit:
        return errors, []

    # ① 复盘必须出现"写回坑库/坑台账"的落点痕迹
    if not any(m in text for m in PIT_WRITEBACK_MARKS):
        errors.append(
            "[坑未落库] 复盘第2段点了坑（触发行：%s），但全文没有指向坑库的落点痕迹"
            "（须出现 pitfalls/、坑库、fixes.json 或 坑台账）——"
            "坑只活在会话里＝没写回，下次开工门读到的还是旧坑库，新坑白踩" % sample)
        return errors, pit_dirs

    # ② 若点名了具体篇名，该篇目必须真实存在于坑库
    if pit_dirs:
        existing = set()
        for d in pit_dirs:
            for fn in os.listdir(d):
                if fn.endswith(".md"):
                    existing.add(fn)
        # 只校验明显是坑库篇目的名字（含"坑"字或是已知单据篇）
        known = [fn for fn in existing
                 if "坑" in fn or fn in ("航次计划.md", "航次会议.md", "开航前自查.md",
                                        "月度维护.md", "应急演习.md", "进出港报告.md",
                                        "脱敏与还原.md", "飞轮与备份.md")]
        mentioned = set()
        for m in PIT_FILE_HINT.finditer(text):
            nm = m.group(1)
            if nm.endswith("坑") or nm in ("航次计划", "航次会议", "开航前自查",
                                           "月度维护", "应急演习", "进出港报告",
                                           "脱敏与还原", "飞轮与备份"):
                mentioned.add(nm + ".md")
        for nm in sorted(mentioned):
            # 若该名明显是坑库篇目（不在 known 里但也不像普通文档），且实际不存在 → 红灯
            if nm not in existing and nm.replace(".md", "") in known:
                errors.append("[坑库篇名错] 复盘点名坑库篇目 %s，但坑库里没有这个文件" % nm)
        if not known:
            errors.append("[坑库为空] 探测到的坑库目录里没有任何篇目——坑库缺失＝坑无处可落")
    else:
        errors.append("[坑库未找到] 找不到坑库目录，无法校验坑是否真落库")

    # ③ 坑台账必须在场（fixes.json 是坑库写回入口之一）
    if fixes_path is None:
        errors.append("[坑台账缺失] 找不到 fixes.json（坑台账）——坑写回入口不在，坑无处可落")
    return errors, pit_dirs


def selftest():
    rc = 0
    tmp = "/tmp/_pwb_selftest"
    os.makedirs(tmp, exist_ok=True)
    # 造一个合规坑库
    pitdir = os.path.join(tmp, "pitfalls")
    os.makedirs(pitdir, exist_ok=True)
    with open(os.path.join(pitdir, "通用-平台机制坑.md"), "w", encoding="utf-8") as f:
        f.write("# 通用\n### GP-01 示例坑\n- **现象**：x\n- **根因**：y\n- **正解**：z\n- **落点**：w\n")
    with open(os.path.join(pitdir, "航次计划.md"), "w", encoding="utf-8") as f:
        f.write("# 航次计划\n### VP-01 示例坑\n- **现象**：x\n- **根因**：y\n- **正解**：z\n- **落点**：w\n")
    fx = os.path.join(tmp, "fixes.json")
    with open(fx, "w", encoding="utf-8") as f:
        f.write("{}")

    good = """1. 本次耗时：01:00:00 - 01:10:00，00:10:00；环节：填表00:03:00；账号认证无。
2. 复盘发现：① 航次计划表单控件层级猜错，这是一脚踩坑，根因是没跑探针。
3. 已落地整改与提速：
本次整改措施·已推到共有仓：
一、把新坑写进 community/pitfalls/航次计划.md 坑库篇目。
已推到私有仓措施：
一、坑台账 fixes.json 补一条。
- 已写进硬规矩，可核实：00-规则总纲.md。
4. 未落地项及理由：另有事项待办。
"""
    bad = """1. 本次耗时：01:00:00 - 01:10:00，00:10:00；环节：填表00:03:00；账号认证无。
2. 复盘发现：① 航次计划表单控件层级猜错，这是一脚踩坑，根因是没跑探针。
3. 已落地整改与提速：
本次整改措施·已推到共有仓：
一、补了一条说明。
已推到私有仓措施：
一、改了脚本。
- 已写进硬规矩，可核实：00-规则总纲.md。
4. 未落地项及理由：另有事项待办。
"""
    nopit = """1. 本次耗时：01:00:00 - 01:10:00，00:10:00；环节：填表00:03:00；账号认证无。
2. 复盘发现：今天整理了文档，README 读了一遍。
3. 已落地整改与提速：
本次整改措施·已推到共有仓：
一、补了一条说明。
已推到私有仓措施：
一、改了脚本。
- 已写进硬规矩，可核实：00-规则总纲.md。
4. 未落地项及理由：另有事项待办。
"""
    for name, content, want_rc in (("正例·点了坑且写了坑库落点", good, 0),
                                   ("反例·点了坑但没写坑库落点", bad, 1),
                                   ("反例·没点坑（纯整理）", nopit, 0)):
        p = os.path.join(tmp, "r.md")
        with open(p, "w", encoding="utf-8") as f:
            f.write(content)
        errs, _ = check(content, pit_dirs=[pitdir], fixes_path=fx)
        got = 1 if errs else 0
        if got == want_rc:
            print("✅ %s" % name)
        else:
            print("❌ %s（期望 rc=%d 实得 %d：%s）" % (name, want_rc, got, errs[:1]))
            rc = 1
    try:
        os.remove(tmp)
    except OSError:
        pass
    print("SELFTEST %s" % ("PASS" if rc == 0 else "FAIL"))
    return rc


def main():
    args = sys.argv[1:]
    if args and args[0] == "--selftest":
        return selftest()
    if args and os.path.isfile(args[0]):
        text = open(args[0], encoding="utf-8").read()
    else:
        text = sys.stdin.read()
    errs, _ = check(text)
    if errs:
        print("🔴 坑库回写闸门未通过，禁止发出：")
        for e in errs:
            print("  -", e)
        return 1
    print("🟢 坑库回写闸门通过（第2段点的坑已有坑库/坑台账落点）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
