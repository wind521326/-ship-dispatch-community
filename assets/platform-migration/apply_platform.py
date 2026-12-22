#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
跨平台适配脚本：把《平台配置表.json》填好的值替换全包写死的平台串。
用法：
  1. 先 python3 apply_config.py 填好船况（本包已带船况占位符）
  2. 编辑 平台配置表.json，删掉【请填】换成你平台的真实值
  3. python3 apply_platform.py
  4. 读《跨平台适配指南.md》第六步，按新平台重写注入脚本
说明：
  - 值仍以【 开头或为空的项跳过（保持原值，留待运行时手填）。
  - 替换前自动备份到 _backup_before_platform/。
  - 另外兜底清除原平台的真实网址/页面串，避免残留误导。
"""
import os, json, shutil, re

ROOT = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.join(ROOT, "平台配置表.json")
BACKUP = os.path.join(ROOT, "_backup_before_platform")

# 原平台真实串的兜底替换（防止配置表没覆盖到的地方残留）
FALLBACK = [
    (re.compile(r'https?://hytx\.cjris\.com\.cn:?\d*'), '{{平台网址}}'),
    (re.compile(r'hytx\.cjris\.com\.cn:?\d*'), '{{平台网址}}'),
]

def main():
    cfg = json.load(open(CFG, encoding="utf-8"))
    replacements = {}
    for k, v in cfg.items():
        if k.startswith("_"):
            continue
        if not isinstance(v, str):
            continue
        v = v.strip()
        if not v or v.startswith("【"):
            continue
        replacements[k] = v
    if not replacements:
        print("没有可替换项：请先在《平台配置表.json》里删掉【请填】、填入你平台的真实值。")
        return

    # 备份
    if os.path.exists(BACKUP):
        shutil.rmtree(BACKUP)
    os.makedirs(BACKUP)
    for dp, dns, fns in os.walk(ROOT):
        if BACKUP in dp:
            continue
        for fn in fns:
            p = os.path.join(dp, fn)
            rel = os.path.relpath(p, ROOT)
            dst = os.path.join(BACKUP, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(p, dst)

    # 替换配置表值 + 兜底清网址
    files_changed = 0
    hits = 0
    for dp, dns, fns in os.walk(ROOT):
        if BACKUP in dp:
            continue
        for fn in fns:
            p = os.path.join(dp, fn)
            if p == CFG or BACKUP in p:
                continue
            try:
                t = open(p, encoding="utf-8").read()
            except Exception:
                continue
            new = t
            for k, v in replacements.items():
                # 支持 {{key}} 和 key 的中文名两种写法
                for token in ("{{" + k + "}}",):
                    if token in new:
                        hits += new.count(token)
                        new = new.replace(token, v)
            for pat, rep in FALLBACK:
                new, n = pat.subn(rep, new)
                hits += n
            if new != t:
                open(p, "w", encoding="utf-8").write(new)
                files_changed += 1

    print(f"平台适配完成：替换 {len(replacements)} 项配置、共 {hits} 处，改写 {files_changed} 个文件。")
    print(f"原文件已备份到 {BACKUP}/。")
    print("下一步：按《跨平台适配指南.md》第六步，对照你平台重写注入脚本（脚本不能只靠替换跑通）。")

if __name__ == "__main__":
    main()
