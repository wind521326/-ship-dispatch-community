#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""启动记忆按条款取并集合并器（2026-12-23 用户「先拉后推取并集」老规矩落到启动记忆同步链，硬规矩）。

病根：sync_rules.sh [A]/[A2] 与 update.sh SyncMemoryFromVault 原用 cp -f 整份覆盖，
多账号共写时谁本地旧、谁后写，就把另一端新增的条款整条抹掉（实例：一.68 被旧版反向抹除）。
正解：按 `## ` 分节、以「编号+主题核心」为键取并集——同键取正文更全者，不同键全保留，
      谁的新条款都不许被谁的旧版本盖掉。这就是总纲第6节「取并集·禁覆盖」在启动记忆链上的强制执行点。

用法：memory_union.py --out <输出文件> <主文件> [其他文件...]
      memory_union.py --selftest
"""
import os
import re
import sys
import tempfile

SEC = re.compile(r'(?=^## )', re.M)
HEAD_RE = re.compile(r'^##\s*([一二三四五六七八九十]+(?:\.\d+)?)[、\s]*(.*)$', re.M)


def split_sections(text):
    """返回 (head, [(key, num, order, body), ...])。"""
    parts = SEC.split(text)
    head = parts[0] if parts else ""
    secs = []
    for order, p in enumerate(parts[1:]):
        body = p.rstrip("\n")
        first = body.split("\n", 1)[0]
        m = HEAD_RE.match(first)
        if m:
            num, title = m.group(1), m.group(2)
            # 主题核心：去掉日期括号说明，取前 16 字，消解同编号不同措辞
            core = re.split(r'[（(]', title)[0].strip()[:16]
            key = (num, core)
        else:
            num, key = "", ("__", first[:24])
        secs.append((key, num, order, body))
    return head, secs


def union_files(paths):
    """按主文件顺序为骨架，合并所有文件条款；同键取正文最长者，新增节插到「二、」之前。"""
    head = ""
    merged = {}  # key -> (num, order, body)
    main_order = []
    for idx, p in enumerate(paths):
        if not os.path.isfile(p):
            continue
        text = open(p, encoding="utf-8").read()
        h, secs = split_sections(text)
        if idx == 0:
            head = h
        for key, num, order, body in secs:
            if key not in merged:
                merged[key] = (num, order, body)
                if idx == 0:
                    main_order.append(key)
            else:
                old = merged[key][2]
                if len(body) > len(old):
                    merged[key] = (num, merged[key][1], body)
    # 骨架：主文件所有节按原顺序；再从其余文件补入缺失节，插到「二、」之前
    order = list(main_order)
    for key, (num, o, body) in merged.items():
        if key not in order:
            # 找「二、」应插位置
            pos = next((i for i, k in enumerate(order) if k[0] == "二"), len(order))
            order.insert(pos, key)
    out = [head.rstrip("\n")] if head.strip() else []
    for key in order:
        out.append(merged[key][2])
    return "\n\n".join(out).rstrip("\n") + "\n"


def selftest():
    d = tempfile.mkdtemp(prefix="memunion_")
    a = os.path.join(d, "a.md")
    b = os.path.join(d, "b.md")
    # 主文件：新版详述 + 独有条款一.8
    open(a, "w", encoding="utf-8").write(
        "# 头\n\n## 一.65、办完即备份（新口径）\n新版详述很长很长很长\n\n"
        "## 一.7、复盘第2段必须逐坑列明\n逐坑列明内容\n\n"
        "## 一.8、开工先拉\n开工先拉内容\n\n## 二、开工第一件事\n二的内容\n"
    )
    # 另一分支：旧版一.65 + 独有条款一.68 + 编号撞车的一.7大字排版
    open(b, "w", encoding="utf-8").write(
        "# 头\n\n## 一.65、办完即备份（旧口径）\n旧版短\n\n"
        "## 一.68、开工自检·Dify 自动建\nDify内容\n\n"
        "## 一.7、回复大字排版\n大字排版内容\n\n## 二、开工第一件事\n二的内容\n"
    )
    res = union_files([a, b])
    assert "新版详述很长很长很长" in res and "旧版短" not in res, "同键未取最长正文"
    assert "Dify内容" in res, "独有条款一.68 丢失"
    assert "开工先拉内容" in res, "主文件独有条款一.8 丢失"
    assert "逐坑列明内容" in res and "大字排版内容" in res, "编号撞车两条未都保留"
    assert res.count("## 一.65") == 1, "同键重复"
    assert res.index("## 二、") > res.index("## 一.68"), "新增节未插到二之前"
    # 幂等
    c = os.path.join(d, "c.md")
    open(c, "w", encoding="utf-8").write(res)
    assert union_files([c, b]) == res, "并集不幂等"
    print("SELFTEST OK: 同键取长/独有全保留/编号撞车并存/插位正确/幂等")
    return 0


def main():
    args = sys.argv[1:]
    if "--selftest" in args:
        return selftest()
    if "--out" not in args:
        print("用法: memory_union.py --out <输出> <主文件> [其他文件...]", file=sys.stderr)
        return 2
    oi = args.index("--out")
    out = args[oi + 1]
    paths = [p for p in args[:oi] + args[oi + 2:] if not p.startswith("--")]
    if not paths:
        print("缺少输入文件", file=sys.stderr)
        return 2
    text = union_files(paths)
    tmp = out + ".tmp"
    open(tmp, "w", encoding="utf-8").write(text)
    os.replace(tmp, out)
    print(f"UNION OK: {len(paths)} 份 → {out}（{len(text.splitlines())} 行）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
