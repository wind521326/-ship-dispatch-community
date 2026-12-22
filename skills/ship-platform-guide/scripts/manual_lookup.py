#!/usr/bin/env python3
"""按页码/章节/关键词检索平台操作手册纯文本。

用法：
  python3 manual_lookup.py page 332
  python3 manual_lookup.py range 328 340
  python3 manual_lookup.py section 4.10.2
  python3 manual_lookup.py grep "月度计划执行"
  python3 manual_lookup.py grep "开航前自查" --doc admin
  加 --doc admin 查《公司管理员操作手册》，默认查《PC/小程序端操作手册》。

页码即手册打印页码，与目录页码一致。
"""
import argparse
import os
import re
import sys

REF = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "references")
DOCS = {
    "pc": ("pc-manual.txt", "pc-manual-index.md"),
    "admin": ("admin-manual.txt", "admin-manual-index.md"),
}


def load(doc):
    txt_name, idx_name = DOCS[doc]
    with open(os.path.join(REF, txt_name), encoding="utf-8") as f:
        pages = f.read().split("\f")
    with open(os.path.join(REF, idx_name), encoding="utf-8") as f:
        idx = f.read()
    return pages, idx


def toc(idx):
    """解析索引 md：返回 [(num, title, page)]，按出现顺序。"""
    items = []
    for line in idx.split("\n"):
        m = re.match(r"^\s*-\s+\*\*(\d+(?:\.\d+)*)\*\*\s+(.+?)\s+—\s+P(\d+)", line)
        if m:
            items.append((m.group(1), m.group(2), int(m.group(3))))
    return items


def cmd_page(pages, n, pad=0):
    if n < 1 or n > len(pages):
        print(f"页码超出范围 1..{len(pages)}")
        return
    print(f"===== 手册第 {n} 页 =====")
    print(pages[n - 1].rstrip())


def cmd_range(pages, a, b):
    for n in range(max(1, a), min(b, len(pages)) + 1):
        cmd_page(pages, n)
        print()


def cmd_section(pages, idx, num):
    items = toc(idx)
    hit = None
    for i, (n, t, pg) in enumerate(items):
        if n == num:
            hit = i
            break
    if hit is None:
        print(f"目录中未找到章节 {num}，可用 grep 搜索关键词")
        return
    depth = num.count(".")
    end = len(pages)
    for n, t, pg in items[hit + 1:]:
        if n.count(".") <= depth:
            end = pg - 1
            break
    else:
        end = len(pages)
    title = items[hit][1]
    start = items[hit][2]
    print(f"# 章节 {num} {title} —— P{start}~P{end}\n")
    cmd_range(pages, start, end)


def cmd_grep(pages, kw, limit):
    found = 0
    for i, p in enumerate(pages, start=1):
        if kw in p:
            lines = [l.strip() for l in p.split("\n") if kw in l]
            body = "\n".join(lines[:6])
            print(f"[P{i}] {body}")
            found += 1
            if found >= limit:
                print(f"... 已达上限 {limit} 页，可加 --max 调大")
                return
    if not found:
        print(f"未找到包含「{kw}」的页面")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["page", "range", "section", "grep"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--doc", choices=list(DOCS), default="pc")
    ap.add_argument("--max", type=int, default=30, help="grep 模式最多列出多少页")
    ns = ap.parse_args()

    pages, idx = load(ns.doc)

    if ns.mode == "page":
        cmd_page(pages, int(ns.args[0]))
    elif ns.mode == "range":
        cmd_range(pages, int(ns.args[0]), int(ns.args[1]))
    elif ns.mode == "section":
        cmd_section(pages, idx, ns.args[0])
    else:
        cmd_grep(pages, ns.args[0], ns.max)


if __name__ == "__main__":
    main()
