#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""航前会议正文轮换器：在骨架生成器基础上，给商渔船段接 F1~F8、给宣贯段接 B1~B8，
   多维轮换（整篇骨架由 route+season 定 / 商渔船 F 段轮换 / 宣贯 B 段轮换），做到每次正文尽量不同。

用法：
  # 自动轮换（按台账指针取下一个冬季安全 F 段 + 下一个 B 宣贯段，办会后指针自动+1）
  python3 rotate_meeting.py --route out --season winter --hb 224 --json
  # 指定某段（不推进对应指针）
  python3 rotate_meeting.py --route out --season winter --hb 224 --fish F4 --brief B2
  # 只看当前指针不推进
  python3 rotate_meeting.py --route out --season winter --hb 224 --peek

设计（2026-12-15 商渔船两维轮换；2026-12-16 用户指出"本次宣贯重点"连续两次完全一样，
  根因是宣贯段 p3 由骨架固定生成、没进轮换池，故补宣贯 B 段独立轮换，两指针错开）：
  - 商渔船 F 池：冬季 = F1/F2/F3/F4/F5/F6/F8（排除 F7 含"雾中"）；非冬季用全部 8 个。
  - 宣贯 B 池：B1~B8 全部（均不含雾中，冬季通用）；{watchword} 由季节填入。
  - 两类各按 route 独立指针，记在 references/templates/rotation-state.json（fish / brief 两块）。
  - 每次 --rotate（默认）各取该 route 下一个段，写回指针；到池底回绕。
  - 正文 = 骨架 build() 输出，第 2 段替换为 F 变体、第 3 段替换为 B 变体，
    再跑原生成器的 check()（字数/禁用词/必备要素）。不过闸则两指针都回退、报错退出。
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TPL_DIR = HERE.parent / "references" / "templates"
sys.path.insert(0, str(HERE))
import draft_meeting as dm

FISH_F = TPL_DIR / "fish-segments.json"
BRIEF_F = TPL_DIR / "brief-segments.json"
STATE_F = TPL_DIR / "rotation-state.json"

# 商渔船段通用前缀（保留原有口径：不写"密集"、应急只写"报告船长"）
P2_HEAD = "本航段沿线渔船、渔网活动不多，仍按商渔船防碰撞安全指引落实防范措施："
P2_TAIL = "甚高频指定频道守听。"


def load_fish():
    return json.load(open(FISH_F, encoding="utf-8"))


def load_brief():
    return json.load(open(BRIEF_F, encoding="utf-8"))


def load_state():
    return json.load(open(STATE_F, encoding="utf-8"))


def save_state(st):
    json.dump(st, open(STATE_F, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def pool(season_key, fishdata):
    if season_key == "winter":
        return [f for f in fishdata["winter_safe"] if f in fishdata["segments"]]
    return list(fishdata["segments"].keys())


def _next(block, route_key, ids, advance):
    """通用轮换：在 state[block] 里按 route 取下一个 id。返回 (id, next, size, cur)。"""
    st = load_state()
    bucket = st.setdefault(block, {})
    cur = bucket.get(route_key, -1)
    nxt = (cur + 1) % len(ids)
    fid = ids[nxt]
    if advance:
        bucket[route_key] = nxt
        save_state(st)
    return fid, nxt, len(ids), cur


def next_fish(route_key, season_key, advance=True):
    fishdata = load_fish()
    return _next("winter" if season_key == "winter" else "other",
                 route_key, pool(season_key, fishdata), advance)


def next_brief(route_key, advance=True):
    briefdata = load_brief()
    ids = list(briefdata["segments"].keys())
    # 稳定顺序：按 B 编号排序，避免 dict 插入顺序漂移
    ids = sorted(ids, key=lambda x: int(x[1:]) if x[1:].isdigit() else 999)
    return _next("brief", route_key, ids, advance)


def make_p3(bid, season, briefdata):
    seg = briefdata["segments"][bid]
    return seg.format(watchword=season["watchword"])


def make_p2(fid, season, fishdata):
    seg = fishdata["segments"][fid]
    core = "商渔船防碰撞：本航段渔船、渔网不多，口门与岛礁浅水有流网、张网、拖网作业，按海事局防范商渔船碰撞指引执行，具体如下："
    if seg.startswith(core):
        pure = seg[len(core):]
    else:
        pure = seg
    # 去掉变体里重复出现的 CORE（F3 曾有重复）
    pure = pure.replace(core, "")
    return P2_HEAD + pure + season["lookout_trigger"] + "；" + P2_TAIL


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--route", required=True, choices=["out", "back-e", "back-w", "back_ww"])
    ap.add_argument("--season", default="winter", choices=["winter", "fog", "typhoon"])
    ap.add_argument("--hb", required=True)
    ap.add_argument("--tons", type=int, default=1450)
    ap.add_argument("--fish", default=None, help="指定商渔船 F 段编号，不推进 fish 指针")
    ap.add_argument("--brief", default=None, help="指定宣贯 B 段编号，不推进 brief 指针")
    ap.add_argument("--peek", action="store_true", help="只看当前两指针将取哪两段，不推进")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    fishdata = load_fish()
    briefdata = load_brief()

    fid_nxt = bid_nxt = None  # 自检回退用
    if a.peek:
        fid, fn, fsize, fc = next_fish(a.route, a.season, advance=False)
        bid, bn, bsize, bc = next_brief(a.route, advance=False)
        print(json.dumps({"route": a.route, "season": a.season,
                          "fish_will_use": fid, "fish_pointer": fn, "fish_pool_size": fsize,
                          "brief_will_use": bid, "brief_pointer": bn, "brief_pool_size": bsize},
                         ensure_ascii=False))
        return 0

    if a.fish:
        fid = a.fish.upper()
        if fid not in fishdata["segments"]:
            sys.exit(f"未知 F 段：{fid}")
        if a.season == "winter" and fid not in fishdata["winter_safe"]:
            sys.exit(f"冬季不宜用 {fid}（含雾中），冬季安全池：{fishdata['winter_safe']}")
        fish_info = "商渔船手工指定（指针不动）"
    else:
        fid, fn, fsize, fc = next_fish(a.route, a.season, advance=True)
        fid_nxt = (fc, "winter" if a.season == "winter" else "other")
        fish_info = f"商渔船轮换 {fc}→{fn}/{fsize}"

    if a.brief:
        bid = a.brief.upper()
        if bid not in briefdata["segments"]:
            sys.exit(f"未知 B 段：{bid}")
        brief_info = "宣贯手工指定（指针不动）"
    else:
        bid, bn, bsize, bc = next_brief(a.route, advance=True)
        bid_nxt = bc
        brief_info = f"宣贯轮换 {bc}→{bn}/{bsize}"

    # 生成骨架正文
    body, tpl, route, season = dm.build(a.route, a.season, a.hb, a.tons)
    paras = body.split("\n")
    if len(paras) < 4:
        sys.exit("骨架正文分段异常，拒绝替换")
    paras[1] = make_p2(fid, season, fishdata)
    paras[2] = make_p3(bid, season, briefdata)
    body = "\n".join(paras)

    res = dm.check(body, tpl, route, a.season, a.hb)
    if res["problems"]:
        # 自检不过：两指针都回退（仅自动轮换的）
        st = load_state()
        if fid_nxt:
            st[fid_nxt[1]][a.route] = fid_nxt[0]
        if bid_nxt is not None:
            st.setdefault("brief", {})[a.route] = bid_nxt
        save_state(st)
        for p in res["problems"]:
            print("✗ " + p, file=sys.stderr)
        sys.exit("自检未过，已回退指针，正文作废")

    out = {"body": body, "fish": fid, "brief": bid, "pointer": fish_info + "；" + brief_info,
           "route": route["label"], "season": season["label"], "check": res}
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(body)
        print("\n—— 自检 ——")
        print(f"字数（去空白）: {res['chars']}；F段: {fid}；B段: {bid}；{fish_info}；{brief_info}")
        for w in res["warnings"]:
            print("! " + w)
        print("✓ 禁用词与必备要素检查通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
