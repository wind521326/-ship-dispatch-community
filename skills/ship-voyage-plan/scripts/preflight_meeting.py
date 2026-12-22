#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""航前会议配置保存前自检。

用法：python3 scripts/preflight_meeting.py --cfg /tmp/meeting_210B.json
"""
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import routes

BAD_WORDS = ["密集", "UKC", "雾中"]          # 渔船/渔网禁写“密集”；正文禁英文缩写；冬季禁写“雾中”
LEG_FORBIDDEN = {"out": ["{{水道地标}}", "{{西口门}}", "{{装货港}}二桥"],
                 "back_e": ["{{西口航道地标}}"],
                 "back_ww": ["{{东口门}}", "{{水道地标}}", "螺头水道"],
                 "back_w": ["{{东口门}}", "{{水道地标}}", "螺头水道"]}
LOCATION = {"out": "{{装货港}}", "back_e": "{{卸货港}}", "back_ww": "{{卸货港}}", "back_w": "{{卸货港}}"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cfg", required=True)
    a = ap.parse_args()
    c = json.load(open(a.cfg, encoding="utf-8"))
    h = c.get("header", {})
    body = h.get("hynr", "")
    leg = c.get("tpl", {}).get("leg", "")
    bad = []

    n = len(body)
    if not (500 <= n <= 650):
        bad.append(f"正文 {n} 字，超出 500~650")

    for w in BAD_WORDS:
        if w in body:
            bad.append(f"正文出现禁用词：{w}")
    for w in LEG_FORBIDDEN.get(leg, []):
        if w in body:
            bad.append(f"正文出现不属于本航段的地名：{w}")

    want = routes.route_sentence(leg)
    if not body.startswith(want):
        bad.append("会议内容开头的航路段与 routes.json 不一致")

    no = h.get("cbhc", "")
    if h.get("hyzt") != f"航前会议{no}":
        bad.append(f"会议主题应为「航前会议{no}」，实为「{h.get('hyzt')}」")
    if h.get("hydd") != LOCATION.get(leg):
        bad.append(f"地点应为「{LOCATION.get(leg)}」，实为「{h.get('hydd')}」")
    if len(c.get("people", {}).get("签到", [])) < 4:
        bad.append("签到人数少于 4 人")
    if c.get("people", {}).get("主持人") != "{{船长}}":
        bad.append("主持人应为{{船长}}")

    if bad:
        print("自检未通过：")
        for b in bad:
            print("  - " + b)
        return 1
    print(f"自检通过：{c['tpl']['id']} {c['tpl']['name']}｜正文 {n} 字｜{c['attend']}｜{h.get('hyzt')}｜{h.get('hydd')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
