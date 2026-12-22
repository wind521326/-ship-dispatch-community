#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把《船况配置表.json》里填好的真实信息，替换全包中的 {{占位符}}。
用法：
  1. 编辑 船况配置表.json，把 value 换成你船的真实值（删除【必填】等提示文字）
  2. python3 apply_config.py
  3. 运行自检：bash skills/ship-platform-guide/scripts/rule_guard.sh
说明：
  - 值仍以【 开头或为空的项会被跳过（保持占位符，留待运行时手填）
  - 会话token / 人员id 是运行时动态值，永远跳过
  - 替换前自动备份到 _backup_before_apply/
"""
import os, json, shutil

ROOT = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.join(ROOT, "船况配置表.json")
BACKUP = os.path.join(ROOT, "_backup_before_apply")
SKIP = {"会话token", "人员id"}

def main():
    cfg = json.load(open(CFG, encoding="utf-8"))
    replacements = {}
    for k, v in cfg.items():
        if k.startswith("_"):
            continue
        if k in SKIP:
            continue
        if not isinstance(v, str):
            continue
        v = v.strip()
        if not v or v.startswith("【"):
            continue
        replacements[k] = v
    if not replacements:
        print("没有可替换项：请先在《船况配置表.json》里填入真实值（删掉【必填】提示）。")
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

    # 替换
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
                token = "{{" + k + "}}"
                if token in new:
                    hits += new.count(token)
                    new = new.replace(token, v)
            if new != t:
                open(p, "w", encoding="utf-8").write(new)
                files_changed += 1

    print(f"已替换 {len(replacements)} 个字段、共 {hits} 处占位符，改写 {files_changed} 个文件。")
    print(f"原文件已备份到 {BACKUP}/（如需回退，把备份拷回即可）。")
    print("下一步：bash skills/ship-platform-guide/scripts/rule_guard.sh（退出码 0 即规则完整）")

if __name__ == "__main__":
    main()
