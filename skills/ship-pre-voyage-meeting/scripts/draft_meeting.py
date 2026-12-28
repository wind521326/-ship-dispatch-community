#!/usr/bin/env python3
"""航前会议正文生成器（平台会议单用 · 船名/签到名单取自船况配置表）

用法：
  python3 draft_meeting.py --route back-w --season winter --hb 208B
  python3 draft_meeting.py --route out --season winter --hb 208 --tons 1450 --signin 7 --json

设计：正文由 references/templates/meeting-body.json 的骨架 + 片段拼装，
      不是整篇死文本；生成后立即跑禁用词与要素自检，不通过就报警。
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

TPL = Path(__file__).resolve().parent.parent / "references" / "templates" / "meeting-body.json"
# 船况配置表（船级参数唯一真相源）：改参数只改 ship-config.json 一处、本脚本自动联动
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ship-platform-guide" / "scripts"))
import ship_config  # noqa: E402

_SC = ship_config.load()
SHIP_NAME = _SC["ship"]["name_cn"]["value"]
SIGNIN_7 = _SC["meeting"]["signin_7"]
SIGNIN_DECK = _SC["meeting"]["signin_deck"]
SIGNIN_HINT_7 = _SC["meeting"]["signin_hint_7"]
SIGNIN_HINT_DECK = _SC["meeting"]["signin_hint_deck"]


def load_tpl():
    with TPL.open(encoding="utf-8") as f:
        return json.load(f)


def build(route_key, season_key, hb, tons, load=None):
    tpl = load_tpl()
    route = tpl["routes"][route_key]
    season = tpl["seasons"][season_key]
    is_back = route_key != "out"
    if load is None:
        load = tpl["load_phrase"]["back"] if is_back else tpl["load_phrase"]["out"].format(tons=tons or 1450)

    hazards = "；".join(route["hazards"])
    p1 = tpl["skeleton"]["p1"].format(**{
        "hb": hb, "from": route["from"], "load": load, "to": route["to"],
        "nm": route["nm"],
        "weather": season["weather"], "prep": season["prep"]})
    body = "\n".join([
        p1,
        tpl["skeleton"]["p2"].format(lookout_trigger=season["lookout_trigger"]),
        tpl["skeleton"]["p3"].format(watchword=season["watchword"]),
        tpl["skeleton"]["p4"].format(hazards=hazards, extra_hazard=season["extra_hazard"]),
    ])
    return body, tpl, route, season


def check(body, tpl, route, season_key, hb):
    problems = []
    warn = []
    chars = len(re.sub(r"\s", "", body))
    lo, hi = tpl["_meta"]["length_target"]
    if not (lo <= chars <= hi):
        # 2026-12-27 231 复盘：原先只 warn，导致 657 字离线自检全绿、到浏览器 hyjlFastFill 才硬拦，
        # 白烧一次完整生成+判读+填表。与浏览器闸（500–650）统一为拦截项。
        problems.append(f"字数 {chars} 超出 {lo}-{hi}（浏览器 hyjlFastFill 同口径硬拦，须先压/补字再填表）")
    elif chars > hi - 15:
        warn.append(f"字数 {chars} 距上限 {hi} 仅 {hi - chars} 字，再改必超闸，慎动段落")

    # 官方原文引用豁免（2026-12-17 用户定）：查禁用词前，先把 quote_exempt_phrases
    # 里的整句从扫描副本剔除；只豁免这些整句内的禁用词，正文别处出现仍照拦。
    scan_body = body
    for phrase in tpl["_meta"].get("quote_exempt_phrases", []):
        scan_body = scan_body.replace(phrase, "")
    for w in tpl["_meta"]["forbidden_always"]:
        if w in scan_body:
            problems.append(f"命中禁用词：{w}")
    if season_key == "winter":
        for w in tpl["_meta"]["forbidden_in_winter"]:
            if w in body:
                problems.append(f"冬季出现不宜表述：{w}")

    must = [hb, route["from"], route["to"], "了望", "避让", "14、28频道", "险情"]
    for m in must:
        if m not in body:
            problems.append(f"缺少要素：{m}")

    if SHIP_NAME not in body:
        problems.append("缺少船名")
    if season_key != "winter" and "寒潮" in body:
        warn.append("非冬季却写了寒潮")
    # 2026-12-25 船长定 RG-NO-DRAFT-DATA：航次会议任何地方不出现首/尾吃水具体数值
    import re as _re
    _draft_pats = [
        _re.compile(r"(?:首|尾|艏|艉)\s*吃水\s*\d+(?:\.\d+)?\s*(?:m|米|M)?"),
        _re.compile(r"吃水\s*\d+(?:\.\d+)?\s*(?:m|米|M)?"),
        _re.compile(r"\d+(?:\.\d+)?\s*(?:m|米)\s*/\s*\d+(?:\.\d+)?\s*(?:m|米)"),
    ]
    _hits = []
    for _p in _draft_pats:
        for _m in _p.finditer(body):
            if _m.group(0).strip() not in _hits:
                _hits.append(_m.group(0).strip())
    if _hits:
        problems.append(f"会议正文出现首/尾吃水具体数值（2026-12-25船长定禁写）：{_hits}")
    return {"chars": chars, "problems": problems, "warnings": warn}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--route", required=True, choices=["out", "back-e", "back-w", "back_ww"])
    ap.add_argument("--season", default="winter", choices=["winter", "fog", "typhoon"])
    ap.add_argument("--hb", required=True, help="航次号，如 208 / 208B")
    ap.add_argument("--tons", type=int, default=1450)
    ap.add_argument("--load", default=None, help="覆盖载货短语，如『空载』『装载渣土{{载货量}}吨』")
    ap.add_argument("--signin", default=None, choices=["7", "deck"],
                    help="签到档位提示（7=7人档，deck=甲板部4人档），只进提示不进正文")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    body, tpl, route, season = build(a.route, a.season, a.hb, a.tons, a.load)
    res = check(body, tpl, route, a.season, a.hb)

    if a.json:
        out = {"body": body, "check": res,
               "route": route["label"], "season": season["label"]}
        if a.signin:
            out["signin_hint"] = (SIGNIN_HINT_7 if a.signin == "7" else SIGNIN_HINT_DECK)
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(body)
        print("\n—— 自检 ——")
        print(f"字数（去空白）: {res['chars']}")
        for p in res["problems"]:
            print("✗ " + p)
        for w in res["warnings"]:
            print("! " + w)
        if not res["problems"]:
            print("✓ 禁用词与必备要素检查通过")
        if a.signin:
            print("签到提示: " + (SIGNIN_HINT_7 if a.signin == "7" else SIGNIN_HINT_DECK))

    return 1 if res["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
