#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""航路段唯一来源的读取与拼装。

所有单据里的航路段文字都必须经这里生成，不要在别处硬写字符串。
"""
import json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROUTES = os.path.join(ROOT, "references", "templates", "routes.json")


def load():
    return json.load(open(ROUTES, encoding="utf-8"))["legs"]


def route_sentence(leg, dist=None):
    """返回该航段的航路首句，如“本航次自…离泊，…，航程34.92海里。”"""
    legs = load()
    r = legs.get(leg) or legs["back_w"]
    d = dist if dist else r["dist"]
    d = str(d).replace("海里", "").strip()
    return r["sentence"].format(depart=r["depart"], via=r["via"], arrive=r["arrive"], dist=d)


def compose_fz(route_key, rest, dist=None):
    """安全信息“航行区域通航环境”= 航路首句 + 本套剩余正文。"""
    rest = (rest or "").strip()
    sent = route_sentence(route_key, dist)
    return sent + (rest if rest else "")


def split_fz(fz):
    """把旧的整段 fz 拆成（航路首句, 其余正文）。"""
    t = (fz or "").strip()
    if t.startswith("本航次自"):
        i = t.find("海里。")
        if i > 0:
            return t[:i + 3], t[i + 3:]
    return "", t
