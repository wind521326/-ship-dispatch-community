#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""写坑前置闸（豆包出品，2026-12-23 船长「每次写坑库先拉后推；规则、坑已有的不必重复写；规则打架的必须明确」定）
三判据：
  ① 先拉后推：fetch 后本地与远端必须 0/0，落后或分叉一律拒写；
  ② 不重复写：本次新增的 `### ` 条目与既有条目做 2-gram Jaccard 比对，
     相似度 ≥ 0.60 视为重复，必须写明"并入/覆盖 XX"才算合规；
  ③ 冲突须明确：新增条目若声明与既有条目的关系（覆盖/废止/并入），
     被点名条目的编号必须真实存在，不许虚指。
用法：python3 pitfall_add_gate.py [仓根]     （默认自动定位到 git 仓根）
退出码：0 通过 / 1 红 / 2 用法错
"""
import os
import re
import subprocess
import sys


def sh(*args, cwd=None):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True).stdout


def repo_root(start):
    out = sh("git", "rev-parse", "--show-toplevel", cwd=start).strip()
    return out or start


def _blocks(out):
    blocks, cur = [], []
    for line in out.split("\n"):
        if line.startswith("+++") or line.startswith("---"):
            continue
        if line.startswith("+### "):
            if cur:
                blocks.append("\n".join(cur))
            cur = [line[1:]]
        elif line.startswith("+") and cur:
            cur.append(line[1:])
        elif cur:
            blocks.append("\n".join(cur))
            cur = []
    if cur:
        blocks.append("\n".join(cur))
    seen, res = set(), []
    for b in blocks:
        k = b.strip()[:80]
        if k and k not in seen:
            seen.add(k)
            res.append(b)
    return res


def new_entries(root):
    """取未提交 diff ＋ 最近一次提交里的新增 ### 条目"""
    blocks = []
    # 优先看未提交改动（本轮要写的坑）；无未提交改动时才回看最近一次提交（先 commit 后过闸的情形），
    # 两批不混用——混用会把上轮已过闸的坑也当"新增"，报错方向就乱了。
    uncommitted = _blocks(sh("git", "diff", "-U0", "HEAD", cwd=root))
    if uncommitted:
        return uncommitted
    for args in (["git", "show", "--unified=0", "HEAD"],):
        out = sh(*args, cwd=root)
        cur = []
        for line in out.split("\n"):
            if line.startswith("+++") or line.startswith("---"):
                continue
            if line.startswith("+### "):
                if cur:
                    blocks.append("\n".join(cur))
                cur = [line[1:]]
            elif line.startswith("+") and cur:
                cur.append(line[1:])
            elif cur and not line.startswith("+"):
                cur and blocks.append("\n".join(cur))
                cur = []
        if cur:
            blocks.append("\n".join(cur))
    # 去重
    seen, out = set(), []
    for b in blocks:
        k = b.strip()[:80]
        if k and k not in seen:
            seen.add(k)
            out.append(b)
    return out


def grams(text, n=2):
    t = re.sub(r"[\s`*_|#>\[\]()（）]", "", text)
    return {t[i:i + n] for i in range(len(t) - n + 1)}


def parse_all(root):
    """仓内所有坑篇的既有条目：[(编号, 标题, 正文)]"""
    rows = []
    for dirpath, _, files in os.walk(root):
        if ".git" in dirpath:
            continue
        for fn in files:
            if not fn.endswith(".md"):
                continue
            p = os.path.join(dirpath, fn)
            # 复盘草稿的「### 已推到私有仓/共有仓」是整改分类标题，不是坑库条目；
            # 纳入既有条目会与复盘草稿自身误判相似度 1.00，拦住正常复盘收尾。
            if "/docs/复盘/" in p or p.startswith("docs/复盘/"):
                continue
            try:
                txt = open(p, encoding="utf-8", errors="replace").read()
            except Exception:
                continue
            if "### " not in txt:
                continue
            for blk in re.split(r"\n(?=###\s)", txt):
                m = re.match(r"###\s+(.+)", blk)
                if not m:
                    continue
                head = m.group(1).strip()
                c = re.match(r"([A-Z]{2}-\d+)", head)
                rows.append((c.group(1) if c else "", head, blk, p))
    return rows


def main():
    start = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
    root = repo_root(start)
    fail = 0

    # ① 先拉后推
    sh("git", "fetch", "-q", "origin", cwd=root)
    cnt = sh("git", "rev-list", "--left-right", "--count", "HEAD...origin/HEAD", cwd=root).strip()
    if cnt and cnt != "0\t0":
        print("❌ 先拉后推：本地与远端分叉 %s（应是 0 0）——先 pull --rebase 再写坑" % cnt.replace("\t", "/"))
        fail = 1
    else:
        print("✅ 先拉后推：本地与远端 0/0")

    ents = [b for b in new_entries(root)
            if not re.match(r"^###\s*已推到(私有仓|共有仓)", b.split("\n")[0])]
    if not ents:
        print("✅ 本次无新增坑条目，无需查重")
        print("PASS" if not fail else "FAIL")
        return 1 if fail else 0

    existing = parse_all(root)
    codes = {r[0] for r in existing if r[0]}
    for blk in ents:
        head = blk.split("\n")[0]
        code = (re.match(r"###\s*([A-Z]{2}-\d+)", head) or [None, ""])[1] if re.match(r"###\s*([A-Z]{2}-\d+)", head) else ""
        g = grams(head + "\n" + blk)
        best, bestc = 0.0, ""
        for c, h, b, _ in existing:
            if c and c == code:
                continue
            gg = grams(h + "\n" + b)
            if not gg:
                continue
            inter = len(g & gg)
            j = inter / float(len(g | gg) or 1)
            if j > best:
                best, bestc = j, c or h[:12]
        mark = "覆盖" in blk or "废止" in blk or "并入" in blk or "关系：" in blk or "关系:" in blk
        if best >= 0.60 and not mark:
            print("❌ 疑似重复写：%s 与既有 %s 相似度 %.2f，却没写并入/覆盖关系" % (head[:50], bestc, best))
            print("   正解：已有就不必新写；确要改口径，写明『覆盖 %s（原因）』再落" % bestc)
            fail = 1
        elif best >= 0.45 and not mark:
            print("⚠️  建议核一下：%s 与 %s 相似度 %.2f（未到红线，留意别重复）" % (head[:40], bestc, best))
        # ③ 点名的被覆盖条目必须存在
        for m in re.finditer(r"(?:覆盖|废止|并入)\s*([A-Z]{2}-\d+)", blk):
            if m.group(1) not in codes:
                print("❌ 冲突声明虚指：%s 说覆盖/并入 %s，但坑库里没有这条" % (head[:40], m.group(1)))
                fail = 1

    print("PASS" if not fail else "FAIL")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
