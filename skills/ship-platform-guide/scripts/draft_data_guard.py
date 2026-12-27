#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""首/尾吃水具体数值闸门（2026-12-25 {{船长}}船长定，硬规矩，锚点 RG-NO-DRAFT-DATA）。

口径：航次计划和航次会议，任何地方都不出现首吃水、尾吃水的具体数据，
      唯一例外＝航次计划表头四栏（离港/目的港艏艉吃水 sfg_scs/sfg_wcs/mdg_scs/mdg_wcs）。

用法：
  python3 draft_data_guard.py --cfg /tmp/cfg.json     # 检查 CFG 的 safety/risks 正文（header 表头四栏豁免）
  python3 draft_data_guard.py --body <正文文件>        # 检查航次会议正文
  python3 draft_data_guard.py --scan <目录>            # 扫描生成链路模板/脚本是否残留具体吃水数值
  python3 draft_data_guard.py --selftest               # 红绿双向自检
"""
import argparse, json, os, re, sys

# 具体吃水数值模式：数字与「首/尾/艏/艉吃水」同现，或成对的吃水数值（带 m/米 单位或紧跟吃水字样）
# 只抓「具体数值」，不误伤「吃水差/吃水浅/按表头吃水/实际最大吃水/核对艏艉吃水」等无数值表述
DRAFT_PATTERNS = [
    re.compile(r"(?:首|尾|艏|艉)\s*吃水\s*\d+(?:\.\d+)?\s*(?:m|米|M)?"),
    re.compile(r"吃水\s*\d+(?:\.\d+)?\s*(?:m|米|M)?"),
    re.compile(r"\d+(?:\.\d+)?\s*(?:m|米)\s*/\s*\d+(?:\.\d+)?\s*(?:m|米)"),
    re.compile(r"(?:满|空)载吃水\s*\d+(?:\.\d+)?"),
]
# 表头四栏键（唯一豁免），以及取值所在 header 段
HEADER_KEYS = ("sfg_scs", "sfg_wcs", "mdg_scs", "mdg_wcs")
# 历史取证留痕/脱敏映射目录与文件，非生成链路、不回改
EXCLUDE_PARTS = ("voyages/", "contracts/", "archive/", "preflight-logs/", ".git",
                 "gen_desens.py", "daily-time-ledger.md", "fixes.json", "draft_data_guard.py",
                 "plan-status-log.md", "复盘草稿-")


def find_draft_nums(text):
    """返回命中的具体吃水数值片段列表。"""
    hits = []
    for pat in DRAFT_PATTERNS:
        for m in pat.finditer(text or ""):
            seg = m.group(0).strip()
            if seg not in hits:
                hits.append(seg)
    return hits


def check_cfg(path):
    c = json.load(open(path, encoding="utf-8"))
    bad = []
    # header 只查非表头四栏字段（表头四栏豁免）
    for k, v in (c.get("header") or {}).items():
        if k in HEADER_KEYS:
            continue
        hits = find_draft_nums(str(v or ""))
        if hits:
            bad.append(f"header.{k} 出现具体吃水数值：{hits}")
    for sec in ("safety", "risks", "points"):
        blob = json.dumps(c.get(sec) or [], ensure_ascii=False)
        hits = find_draft_nums(blob)
        if hits:
            bad.append(f"{sec} 正文出现具体吃水数值：{hits}")
    return bad


def check_body(path):
    text = open(path, encoding="utf-8").read()
    hits = find_draft_nums(text)
    return [f"正文出现具体吃水数值：{hits}"] if hits else []


def scan_dir(root):
    bad = []
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in (".git", "__pycache__")]
        for fn in fns:
            if not fn.endswith((".json", ".md", ".py", ".js")):
                continue
            full = os.path.join(dp, fn)
            rel = os.path.relpath(full, root).replace("\\", "/")
            if any(x in rel for x in EXCLUDE_PARTS):
                continue
            try:
                txt = open(full, encoding="utf-8").read()
            except Exception:
                continue
            # 对脚本/说明文件，跳过注释里的历史举例？——不跳过，生成链路一律不许残留具体数值
            hits = find_draft_nums(txt)
            if hits:
                bad.append(f"{rel}：{hits}")
    return bad


def selftest():
    cases = [
        ("绿·无数值正文", "本航次装载渣土{{载货量}}吨，装货按配载图均衡装载、装毕平舱。", False),
        ("绿·表头栏位名", "离港艏吃水、离港艉吃水、目的港艏吃水按表头填列", False),
        ("绿·航海泛述", "空载吃水浅，受风影响大；核对艏艉吃水与横倾", False),
        ("红·艏艉吃水带数值", "本航次艏吃水3.8米、艉吃水4.0米", True),
        ("红·满载吃水数值对", "满载吃水{{去程首吃水}}m/{{去程尾吃水}}m，控制航速", True),
        ("红·空载吃水数值对", "空载吃水0.8/2.0米，横风压船位明显", True),
        ("红·吃水带数值", "始发港吃水 {{去程首吃水}}m", True),
    ]
    ok = True
    for name, text, want_red in cases:
        got = bool(find_draft_nums(text))
        flag = "PASS" if got == want_red else "FAIL"
        if got != want_red:
            ok = False
        print(f"  [{flag}] {name} -> {'命中' if got else '放行'}")
    print("SELFTEST", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cfg")
    ap.add_argument("--body")
    ap.add_argument("--scan")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    bad = []
    if a.cfg:
        bad += check_cfg(a.cfg)
    if a.body:
        bad += check_body(a.body)
    if a.scan:
        bad += scan_dir(a.scan)
    if bad:
        print("首/尾吃水具体数值闸门未通过（表头四栏除外）：")
        for b in bad:
            print("  - " + b)
        return 1
    print("首/尾吃水具体数值闸门通过（表头四栏除外）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
