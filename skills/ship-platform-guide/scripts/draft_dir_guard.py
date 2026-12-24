#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""复盘草稿目录唯一性闸（豆包230评估 P2-⑦，2026-12-24）

病根（取证）：230 草稿在仓根 docs/复盘/，上一轮整改草稿在船名子目录
  {{船名}}/docs/复盘/，成对校验默认只扫前者，同一天草稿分散两处、漏记难查。
正解：唯一权威落点＝仓根 docs/复盘/；船名子目录 {{船名}}/docs/复盘/ 下
  不得再有复盘草稿/报告（已全部迁出）。挂进 sync_rules.sh E 段。

用法：
  python3 draft_dir_guard.py            # 校验（0 绿 / 1 红）
  python3 draft_dir_guard.py --selftest # 红绿双向自检
"""
import os
import sys
import tempfile
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
# ★GF-43 同族修（2026-12-24）：脚本经 <船名仓> 与 <船名仓>/{{船名}} 两种根路径调用，
#   docs/复盘 权威目录在仓根；逐级上溯到真正含 docs/复盘 的那一层，避免符号链接/子目录两种调用口径一绿一红。
_CAND = os.path.abspath(os.path.join(HERE, "../../.."))
ROOT = _CAND if os.path.isdir(os.path.join(_CAND, "docs", "复盘")) else os.path.abspath(os.path.join(_CAND, ".."))
CANON = "docs/复盘"
OLD = os.path.join("{{船名}}", "docs", "复盘")


def check(root=ROOT):
    errs = []
    canon = os.path.join(root, CANON)
    old = os.path.join(root, OLD)
    if not os.path.isdir(canon):
        errs.append("唯一权威复盘目录缺失：%s（复盘草稿须落仓根 docs/复盘/）" % CANON)
    if os.path.isdir(old):
        leftovers = [f for f in os.listdir(old)
                     if f.endswith((".md", ".markdown")) and os.path.isfile(os.path.join(old, f))]
        if leftovers:
            errs.append("船名子目录 %s 仍有 %d 篇复盘草稿（%s）——统一迁至 %s，禁双目录并存"
                        % (OLD, len(leftovers), ", ".join(leftovers[:3]), CANON))
    return errs


def selftest():
    T = tempfile.mkdtemp()
    ok = True
    os.makedirs(os.path.join(T, CANON))
    os.makedirs(os.path.join(T, OLD))
    open(os.path.join(T, OLD, "复盘草稿-旧目录.md"), "w").write("x")
    e = check(T)
    if any("禁双目录并存" in x for x in e):
        print("✅ 反例1（旧子目录仍有草稿）→ 红灯（拦住）")
    else:
        print("❌ selftest 失败：双目录未拦住", e); ok = False
    os.remove(os.path.join(T, OLD, "复盘草稿-旧目录.md"))
    e = check(T)
    if not e:
        print("✅ 正例1（仅仓根唯一目录）→ 绿灯")
    else:
        print("❌ selftest 失败：唯一目录被误判", e); ok = False
    os.rmdir(os.path.join(T, CANON)); os.rmdir(os.path.join(T, OLD))
    e = check(T)
    if any("权威复盘目录缺失" in x for x in e):
        print("✅ 反例2（权威目录缺失）→ 红灯（拦住）")
    else:
        print("❌ selftest 失败：权威目录缺失未拦住", e); ok = False
    shutil.rmtree(T)
    print("SELFTEST %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def main():
    a = sys.argv[1:]
    if "--selftest" in a:
        return selftest()
    errs = check()
    if errs:
        print("❌ 复盘草稿目录唯一性闸：%d 项" % len(errs))
        for x in errs:
            print("  -", x)
        return 1
    print("✅ 复盘草稿目录唯一性通过（唯一落点 %s/，无双目录并存）" % CANON)
    return 0


if __name__ == "__main__":
    sys.exit(main())
