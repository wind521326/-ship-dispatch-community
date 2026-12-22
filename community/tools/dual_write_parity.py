#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
双写一致性比对（剥船名前缀 + 按文件基名集合比对）。

背景：私有实名仓与公开共写仓双写维护，命名有系统性差异——
  私有仓技能目录 skills/{{prefix}}-*、真身在船名子目录下；
  公开仓技能目录 skills/ship-*、平铺在仓根、另有 community/ 共建区。
  路径级比对会把大量"命名差异"误报成"内容差异"，历史多次因此返工。

口径：先归一化命名（剥船名子目录前缀、技能前缀对齐），再按文件基名(basename)
      集合比对。两仓本就有合法差异（共建区只在公开仓、凭证与运维脚本只在私有仓），
      故默认只出差异报告（exit 0）；--check-core 仅对核心规则文件基名集合强校验，
      核心集缺失才 exit 1，挂进推仓前闸门抓"漏双写/漂移"。

零实名：本脚本不写死任何船名/人名/仓名，两仓路径与前缀一律自动探测。

用法：
  python3 dual_write_parity.py                 # 出完整差异报告
  python3 dual_write_parity.py --check-core    # 仅校验核心规则基名集合一致（推仓闸门用）
  python3 dual_write_parity.py --vault PATH --shared PATH  # 显式指定两仓
退出码：0=通过 / 1=--check-core 发现核心集缺失 / 2=探测不到两仓。
"""
import os
import sys
import glob
import argparse

WS = "/workspace"

# 核心规则文件基名：双写必须一一对应（相对各自仓的通用命名，剥前缀后比对）
CORE_BASENAMES = {
    "00-规则总纲.md",
    "README.md",
    "install.sh",
    "update.sh",
    "fixes.json",
    "crosscheck.py",
    "shared_guard.py",
    "history_leak_scan.py",
    "review_guard.py",
    "fix_guard.py",
    "航次计划.md",
    "规则与复盘坑.md",
}


def detect_repos(explicit_vault=None, explicit_shared=None):
    """自动探测两仓：公开仓＝remote 指向 *ship-dispatch-community* 的那个唯一仓；
    私有仓＝有 remote 但不是公开仓、且含 skills/*platform-guide* 的仓。
    生成的干净仓/旧脱敏包无 remote 或 remote 不符，一律不抢占。"""
    vault = explicit_vault
    shared = explicit_shared
    fallback_vault = None
    try:
        names = sorted(os.listdir(WS))
    except OSError:
        names = []
    for name in names:
        p = os.path.join(WS, name)
        if not os.path.isdir(os.path.join(p, ".git")):
            continue
        try:
            r = os.popen(f'git -C "{p}" remote get-url origin 2>/dev/null').read()
        except Exception:
            r = ""
        if "ship-dispatch-community" in r:
            if not shared:
                shared = p
        elif r:
            # 真私有仓 remote 指向 *vault*；其他带 .git 的工具仓（如本地装的 dify）
            # 不得抢占 vault 候选。无 vault 字样时，仅认含 platform-guide 技能目录的仓作兜底。
            if "vault" in r.lower():
                if not vault:
                    vault = p
            elif not fallback_vault and glob.glob(os.path.join(p, "*", "skills", "*platform-guide*")):
                fallback_vault = p
    if not vault:
        vault = fallback_vault
    return vault, shared


def collect(repo):
    """收集仓内受管文件（排除 .git / __pycache__ / .local），返回 {basename: relpath}"""
    out = {}
    try:
        listed = os.popen(f'git -C "{repo}" ls-files -z 2>/dev/null').read().split("\0")
    except Exception:
        listed = []
    if not listed or listed == [""]:
        return out
    for rel in listed:
        if not rel or "/.git/" in rel:
            continue
        base = os.path.basename(rel)
        # 同一基名可能多处，取首个即可（集合比对只关心"篇名在不在"）
        out.setdefault(base, rel)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vault")
    ap.add_argument("--shared")
    ap.add_argument("--check-core", action="store_true")
    a = ap.parse_args()
    vault, shared = detect_repos(a.vault, a.shared)
    if not vault or not shared:
        print("❌ 探测不到两仓（可用 --vault / --shared 显式指定）")
        return 2
    v, s = collect(vault), collect(shared)
    vb, sb = set(v), set(s)
    common = vb & sb
    only_v = sorted(vb - sb)
    only_s = sorted(sb - vb)
    print(f"=== 双写一致性比对（按文件基名集合）===")
    print(f"  私有仓 {os.path.basename(vault)}: {len(vb)} 个唯一基名")
    print(f"  公开仓 {os.path.basename(shared)}: {len(sb)} 个唯一基名")
    print(f"  两仓共有: {len(common)} 个基名")
    if a.check_core:
        miss = sorted(CORE_BASENAMES - common)
        if miss:
            print(f"  ❌ 核心规则基名双写缺失 {len(miss)} 项：")
            for m in miss:
                side = "公开仓缺" if m in vb else ("私有仓缺" if m in sb else "两仓均缺")
                print(f"     - {m} ({side})")
            return 1
        print(f"  ✅ 核心规则基名 {len(CORE_BASENAMES)} 项双写齐全")
        return 0
    print(f"  仅私有仓 {len(only_v)} 项（凭证/运维/实名专属，正常）：")
    for x in only_v[:20]:
        print(f"     - {x}")
    print(f"  仅公开仓 {len(only_s)} 项（共建区/脱敏产物，正常）：")
    for x in only_s[:20]:
        print(f"     - {x}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
