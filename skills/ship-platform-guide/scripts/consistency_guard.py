#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""复盘草稿与真相源一致性闸（豆包230评估 P0-③，2026-12-24）

病根（取证，非印象）：
  230 复盘草稿第4段称「红线报单前交复盘升级成机器闸本轮未做、留作下一轮」，
  但同批提交已新增 redline_gate.sh、坑库 GF-32 正解已改「已升级成机器闸」；
  第3段写坑库 109 条而真相源实际 112 条。三闸只查格式、不查与真相源一致性，
  于是「复盘与已落地事实自相矛盾」照样绿灯放行——规则有、闸门有、无一致性强制执行点。

正解（本脚本即强制执行点）：
  ① 坑库条数声明：草稿「pitfall_index_guard…共 N 条 / 坑库共 N 条」与坑库索引
     README 的「**共 N 条。**」比对，不一致即红（转述语境「仍写/称/引用」豁免）；
  ② 未落地项与已落地机制冲突：第4段声明某机制「本轮未做/留作下一轮」，而真相源
     对应脚本已存在且坑库正解已标「已升级成机器闸」→ 红（禁把已落地说成未落地）；
  ③ Dify 状态一致性由 dify_report_gate.py 负责，本闸不重复。

用法：
  python3 consistency_guard.py <复盘草稿.md>   # 0 绿 / 1 红
  python3 consistency_guard.py --selftest
"""
import os
import re
import sys
import tempfile
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "../../../.."))
PITFALL_README_CANDS = [
    os.path.join(ROOT, "昌汇688/skills/changhui688-platform-guide/references/pitfalls/README.md"),
    os.path.join(ROOT, "昌汇688/skills/changhui688-platform-guide/references/community/pitfalls/README.md"),
    os.path.join(ROOT, "skills/changhui688-platform-guide/references/community/pitfalls/README.md"),
    "/workspace/ship-dispatch-public/community/pitfalls/README.md",   # 2026-12-27 补现行副本名（旧写 shared 已 404）
    "/workspace/ship-dispatch-shared/community/pitfalls/README.md",
    "/workspace/ship-dispatch-community/community/pitfalls/README.md",
]
# 共享仓路径多候选探测（禁写死单一仓名：换沙箱/仓改名就断链，
# 反例2 会因读不到坑库正解而假绿，连 publish_assets 一起被卡）；与 lib_path.sh 同口径。
GF32_CANDS = [
    # ★2026-12-27 实测补两处：现行副本名 public＋私有仓镜像篇。旧版只写 shared/community，
    #   本沙箱两者都不存在 → 反例2 读不到正解判据、假绿（自检 FAIL）。禁写死单一仓名的同一条总纲要求。
    "/workspace/ship-dispatch-public/community/pitfalls/规则与复盘坑.md",
    os.path.join(ROOT, "昌汇688/skills/changhui688-platform-guide/references/pitfalls/规则与复盘坑.md"),
    "/workspace/ship-dispatch-shared/community/pitfalls/规则与复盘坑.md",
    "/workspace/ship-dispatch-community/community/pitfalls/规则与复盘坑.md",
    os.path.join(ROOT, "昌汇688/skills/changhui688-platform-guide/references/community/pitfalls/规则与复盘坑.md"),
]

# 已落地机制探针：(第4段关键词, 真相源脚本, 坑库落地标记)
LANDED = [
    ("机器闸", "redline_gate.sh", "已升级成机器闸"),
]


def pitfall_total():
    for p in PITFALL_README_CANDS:
        if os.path.isfile(p):
            m = re.search(r"\*\*共\s*(\d+)\s*条[。.、]?\s*\*\*",
                          open(p, encoding="utf-8", errors="replace").read())
            if m:
                return int(m.group(1))
    return None


def seg4(txt):
    m = re.search(r"(?:^|\n)\s*4\.\s*未落地项及理由([\s\S]*?)(?=\n\s*(?:三单全景待办|未完结状态卡|Dify\s*状态)|$)", txt)
    return m.group(1) if m else ""


def check(txt, total=None, root=ROOT):
    errs = []
    total = pitfall_total() if total is None else total
    # ① 坑库总数声明（排除转述：仍写/称/引用/写道）
    if total is not None:
        for ln in txt.splitlines():
            if any(w in ln for w in ("仍写", "称「", "写道", "引用", "坑①", "坑②", "坑③")):
                continue
            for m in re.finditer(r"(?:pitfall_index_guard[^\n]{0,40}|坑库)[^\n]{0,12}?共\s*(\d+)\s*条", ln):
                n = int(m.group(1))
                if n != total:
                    errs.append("[一致性·坑库条数] 草稿声明坑库共 %d 条，真相源索引实际 %d 条"
                                "（须与当轮真相源一致，禁沿用旧条数）" % (n, total))
    # ② 未落地项与已落地机制冲突（只查第4段断言，不查第2段转述）
    s4 = seg4(txt)
    for kw, script, landed_mark in LANDED:
        if kw not in s4:
            continue
        if not re.search(r"本轮未做|留作下一轮|未落地", s4):
            continue
        sp = os.path.join(HERE, script)
        gf = ""
        for cand in GF32_CANDS:
            if os.path.isfile(cand):
                gf = open(cand, encoding="utf-8", errors="replace").read()
                break
        if os.path.isfile(sp) and landed_mark in gf:
            errs.append("[一致性·未落地项冲突] 第4段称『%s…本轮未做/留作下一轮』，"
                        "但真相源 %s 已存在且坑库正解已标『%s』——禁把已落地说成未落地"
                        % (kw, script, landed_mark))
    return errs


def selftest():
    ok = True
    T = tempfile.mkdtemp()
    # 反例1：坑库条数声明旧值 109（真相源 112）→ 红
    bad1 = os.path.join(T, "bad1.md")
    open(bad1, "w", encoding="utf-8").write(
        "3. 已落地整改与提速\n`pitfall_index_guard.py` 50 项全绿共 109 条。\n4. 未落地项及理由：无。\n"
    )
    e = check(open(bad1, encoding="utf-8").read(), total=112)
    if any("一致性·坑库条数" in x for x in e):
        print("✅ 反例1（坑库条数旧值 109 vs 真相源 112）→ 红灯（拦住）")
    else:
        print("❌ selftest 失败：坑库条数不一致未拦住", e); ok = False
    # 反例2：第4段称机器闸本轮未做（真相源已落地）→ 红
    bad2 = os.path.join(T, "bad2.md")
    open(bad2, "w", encoding="utf-8").write(
        "4. 未落地项及理由：把红线报单前交复盘升级成机器闸本轮未做，留作下一轮专项。\n"
    )
    e = check(open(bad2, encoding="utf-8").read(), total=112)
    if any("一致性·未落地项冲突" in x for x in e):
        print("✅ 反例2（已落地机器闸说成本轮未做）→ 红灯（拦住）")
    else:
        print("❌ selftest 失败：未落地项冲突未拦住", e); ok = False
    # 正例1：条数与实际一致、无冲突声明 → 绿
    good = os.path.join(T, "good.md")
    open(good, "w", encoding="utf-8").write(
        "3. 已落地整改与提速\n`pitfall_index_guard.py` 50 项全绿共 112 条。\n4. 未落地项及理由：历史敏感重写按不重建仓库边界留待船长拍板。\n"
    )
    e = check(open(good, encoding="utf-8").read(), total=112)
    if not e:
        print("✅ 正例1（条数一致、无冲突）→ 绿灯（放行）")
    else:
        print("❌ selftest 失败：正例被误判", e); ok = False
    # 正例2：第2段转述「仍写109条」作证据 → 豁免不误红
    quote = os.path.join(T, "quote.md")
    open(quote, "w", encoding="utf-8").write(
        "2. 复盘发现\n- 坑③：草稿第3段仍写坑库109条而实际112条。\n4. 未落地项及理由：无。\n"
    )
    e = check(open(quote, encoding="utf-8").read(), total=112)
    if not e:
        print("✅ 正例2（转述语境豁免）→ 绿灯（不误红）")
    else:
        print("❌ selftest 失败：转述被误判", e); ok = False
    shutil.rmtree(T)
    print("SELFTEST %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def main():
    a = sys.argv[1:]
    if "--selftest" in a:
        return selftest()
    if not a or not os.path.isfile(a[0]):
        print("用法：python3 consistency_guard.py <复盘草稿.md>  （自检：--selftest）")
        return 2
    errs = check(open(a[0], encoding="utf-8", errors="replace").read())
    if errs:
        print("❌ 复盘与真相源一致性闸：%d 项不一致" % len(errs))
        for x in errs:
            print("  -", x)
        return 1
    print("✅ 复盘与真相源一致性闸通过（坑库条数/未落地项与真相源一致）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
