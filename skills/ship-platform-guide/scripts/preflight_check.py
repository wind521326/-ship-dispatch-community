#!/usr/bin/env python3
"""{{船名}} 单据提交前体检（跨单据，业务口径校验，不碰页面）

用法：
  python3 preflight_check.py ../references/voyages/208B.json
  python3 preflight_check.py ../references/voyages/208B.json --json

设计：每航次一张 voyages/<航次>.json 当单一事实源，开工先填卡片、三单都从卡片取数；
      提交前跑本脚本，把"航次号不一致、自查带时分、会议确认栏越界、下一执行人越白名单、
      正文写成渔船密集/冬季雾中"这类会返工的错挡在前面。
      船级参数（港口、下一执行人白名单、三岗分工）一律经 ship_config 读船况配置表，
      改参数只改 ship-config.json 一处、本脚本自动联动。
退出码：0 = 全部通过或有 WARN；1 = 有 FAIL。
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ship_config  # 船况配置表：改参数只改 ship-config.json 一处，本脚本自动联动

OK, WARN, FAIL = "PASS", "WARN", "FAIL"

_SC = ship_config.load()
# 以下取值一律来自船况配置表（船级参数唯一真相源），禁在本文件硬写
DEFAULT_PORT = {  # 按航向的默认会议地点（用户口径）
    "out": _SC["ports"]["departure"]["value"],
    "back": _SC["ports"]["destination"]["value"],
}
NEXT_RY_ALLOWED = _SC["submit"]["next_executor_allowed"]      # 船长提交的单：下一执行人白名单
NEXT_RY_BLOCKED = _SC["submit"].get("next_executor_blocked", [])  # 硬禁止名单（判 FAIL）
DUTY_SPLIT = _SC["selfcheck"]["duty_split"]                   # 三岗分工（29/8/6）


def _get(d, path, default=None):
    cur = d
    for k in path.split("."):
        if not isinstance(cur, dict) or k not in cur:
            return default
        cur = cur[k]
    return cur


def check(card):
    res = []

    def add(level, item, msg):
        res.append({"level": level, "item": item, "msg": msg})

    hb = str(_get(card, "voyage.no", "")).strip()
    direction = _get(card, "voyage.direction", "")
    if not hb:
        add(FAIL, "航次号", "voyage.no 为空")
    if direction not in ("out", "back"):
        add(FAIL, "航向", f"voyage.direction 必须是 out/back，当前 {direction!r}")
    expect_selfcheck = f"Voyage {hb}"
    if direction == "back" and not re.fullmatch(r"\d+B", hb):
        add(WARN, "航次号", f"返程航次号建议用「基号+B」，当前 {hb}")
    if direction == "out" and re.fullmatch(r"\d+B", hb):
        add(WARN, "航次号", f"去程航次号不带 B，当前 {hb}")

    # 三单航次号一致
    for k in ("plan.no", "selfcheck.no", "meeting.no"):
        v = _get(card, k)
        if v is None:
            add(WARN, "三单一致", f"卡片缺少 {k}（还没办就可不填，办了必须与航次号一致）")
        elif str(v).strip() != hb:
            add(FAIL, "三单一致", f"{k}={v}，与航次号 {hb} 不一致")

    # 自查：当前港带 Voyage 号、下一港不带号
    dqgk = _get(card, "selfcheck.dqgk", "") or ""
    xygk = _get(card, "selfcheck.xygk", "") or ""
    if dqgk and expect_selfcheck not in dqgk:
        add(FAIL, "自查港口", f"当前港「{dqgk}」要写成「港口 Voyage {hb}」")
    if xygk and "Voyage" in xygk:
        add(FAIL, "自查港口", f"下一港「{xygk}」只写地名，不要缀航次号")
    rq = _get(card, "selfcheck.confirm_date", "") or ""
    if rq and re.search(r"\d{1,2}:\d{2}", rq):
        add(FAIL, "自查日期", f"确认日期「{rq}」只到日，禁止带时分")
    yj = _get(card, "selfcheck.comment", "") or ""
    if yj and f"第{hb}航次" not in yj:
        add(FAIL, "自查意见", "确认意见必须带「第" + hb + "航次」")

    # 下一执行人（白名单/黑名单均来自船况配置表）
    nxt = _get(card, "submit.next_executor", "") or ""
    if nxt and any(b in nxt for b in NEXT_RY_BLOCKED):
        add(FAIL, "下一执行人", f"船长提交的单，下一执行人只能在船况配置表白名单内，当前「{nxt}」")
    elif nxt and not any(x in nxt for x in NEXT_RY_ALLOWED):
        add(WARN, "下一执行人", f"「{nxt}」不在船况配置表白名单之列，须先问用户")

    # 会议：地点、结束时刻、确认栏、正文
    hydd = _get(card, "meeting.place", "") or ""
    want = DEFAULT_PORT.get(direction)
    if hydd and want and hydd != want:
        add(WARN, "会议地点", f"当前「{hydd}」，按航向默认为「{want}」（用户另指以用户为准）")
    end = _get(card, "meeting.end_time", "") or ""
    ck = _get(card, "meeting.confirm_time", "") or ""
    if end:
        try:
            end_dt = datetime.strptime(end, "%Y-%m-%d %H:%M")
        except ValueError:
            add(FAIL, "会议结束时刻", f"格式应为 YYYY-MM-DD HH:MM，当前「{end}」")
            end_dt = None
        if end_dt:
            if ck:
                try:
                    ck_dt = datetime.strptime(ck, "%Y-%m-%d %H:%M")
                except ValueError:
                    add(FAIL, "确认栏时刻", f"格式应为 YYYY-MM-DD HH:MM，当前「{ck}」")
                    ck_dt = None
                if ck_dt:
                    delta = (ck_dt - end_dt).total_seconds() / 60
                    if not (4 <= delta <= 8):
                        add(FAIL, "确认栏时刻", f"确认栏距结束 {delta:+.0f} 分钟，须在 +4～+8 分钟")
                    if ck_dt > datetime.now():
                        add(FAIL, "确认栏时刻", f"「{ck}」晚于当前系统时刻，属填未来时刻")
            else:
                add(WARN, "确认栏时刻", "还没填，按「记录栏 + 4～8 分钟随机」填（记录栏 = 会议结束时刻原样）")
    body = _get(card, "meeting.body", "") or ""
    if body:
        n = len(re.sub(r"\s", "", body))
        if not (500 <= n <= 650):
            add(WARN, "会议正文长度", f"{n} 字，目标 500～650（写全风险点，不为压字删条目）")
        for w in ("渔船密集", "渔网密集", "密集水域"):
            if w in body:
                add(FAIL, "会议正文", f"命中禁用词「{w}」（本航线渔船渔网不多）")
        winter = re.search(r"冬季|初冬|11月|12月|1月|2月|3月", end or "")
        if winter:
            for w in ("雾中", "海雾", "平流雾"):
                if w in body:
                    add(FAIL, "会议正文", f"冬季不宜写「{w}」，应写寒潮大风/雨雪/能见度不良")
        if direction == "back" and "西口" in body:
            if "{{装货港}}二桥" not in body or "{{装货港}}一桥" not in body:
                add(FAIL, "会议正文", "返程②（{{西口门}}）要写清{{装货港}}二桥→{{装货港}}一桥，码头在一桥桥下")
        if "14频道" in body:
            if not re.search(r"2\s*号.{0,6}4\s*号|2号、4号警戒区", body):
                add(FAIL, "会议正文", "14 频道只能写在 2 号、4 号警戒区那条，别全文统一")
        if "分区频道" in body and "其余航段" in body:
            add(WARN, "会议正文", "「其余航段按分区频道」读着别扭，渔船段改「甚高频指定频道守听」")

    # 自查三不适用
    na = _get(card, "selfcheck.na_items", [])
    if na:
        if len(na) != 3:
            add(WARN, "自查不适用", f"通常 3 项（保安检查/向乘客宣传/锅炉），当前 {len(na)} 项，须逐项报用户核对")
    else:
        add(WARN, "自查不适用", "卡片未列不适用项，办单前必须逐项列给用户核对")
    if hb:
        add(WARN, "提示", f"自查 27 项应 = 是 24 / 不适用 3 / 否 0（航次 {hb}）")
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("card", help="voyages/<航次>.json 路径")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    p = Path(a.card)
    if not p.is_absolute():
        p = (Path.cwd() / p).resolve()
    card = json.loads(p.read_text(encoding="utf-8"))
    res = check(card)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        icon = {OK: "✓", WARN: "!", FAIL: "✗"}
        order = {FAIL: 0, WARN: 1, OK: 2}
        print(f"体检：{card.get('voyage', {}).get('no', '?')}  （{p.name}）")
        for r in sorted(res, key=lambda x: order[x["level"]]):
            print(f"{icon[r['level']]} [{r['item']}] {r['msg']}")
        fails = sum(1 for r in res if r["level"] == FAIL)
        print(f"\n合计 {len(res)} 条，FAIL {fails}")
    sys.exit(1 if any(r["level"] == FAIL for r in res) else 0)


if __name__ == "__main__":
    main()
