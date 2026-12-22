#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""航前会议配置生成：从 meeting-templates.json 取套，按平台表单字段输出 JSON。

用法：
  python3 scripts/make_meeting_cfg.py --no 210 --leg out --season winter --time "2026-11-29 08:00" --out /tmp/meeting_210.json
  python3 scripts/make_meeting_cfg.py --no 210B --leg back_ww --sid C1 --time ... --attend 4 --out ...

字段与 ship-pre-voyage-meeting/references/form-schema.json 对齐：
hyzt 会议主题 / cbhc 航次 / sj 日期 / jlsj 会议时间 / hydd 地点 / hynr 会议内容，
另行给出主持人、签到人员、记录人（姓名，供 xm-select 选人）。
"""
import argparse, json, os, sys, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TPL = os.path.join(ROOT, "references", "templates", "meeting-templates.json")

ATTEND7 = ["{{船长}}", "{{大副}}", "{{大管轮}}", "{{轮机长}}", "{{机工}}", "{{水手}}", "{{水手}}"]
ATTEND4 = ["{{船长}}", "{{大副}}", "{{水手}}", "{{水手}}"]          # 甲板部档，仅培训记录使用，航次会议不用
LOCATION = {"out": "{{装货港}}", "back_e": "{{卸货港}}", "back_ww": "{{卸货港}}", "back_w": "{{卸货港}}"}
SEASON_OF_TPL = {"winter": ["cold", "cold_fair", "night", "tide"], "spring": ["fog_out", "fog_back"],
                 "summer": ["storm", "typhoon", "rain"], "autumn": ["autumn"]}


def pick(leg, season=None, sid=None):
    d = json.load(open(TPL, encoding="utf-8"))
    by_id = {s["id"]: s for s in d["sets"]}
    if sid:
        return by_id.get(sid.upper())
    cands = [s for s in d["sets"] if s["leg"] == leg]
    if season:
        prefer = [s for s in cands if s["season"] in SEASON_OF_TPL.get(season, [season])]
        cands = prefer or cands
    return cands[0] if cands else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no", required=True, help="航次号，如 210 / 210B")
    ap.add_argument("--leg", required=True, choices=["out", "back_e", "back_ww", "back_w"])
    ap.add_argument("--season", default="", choices=["", "winter", "spring", "summer", "autumn"])
    ap.add_argument("--sid", default="", help="指定模板编号 A1~C8")
    ap.add_argument("--time", required=True, help="会议开始时刻 YYYY-MM-DD HH:MM")
    ap.add_argument("--minutes", type=int, default=40, help="会议时长，默认 40 分钟")
    ap.add_argument("--attend", default="7", choices=["7", "4"], help="航次会议固定 7 人档；4 人档仅培训记录使用")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    t = pick(a.leg, a.season or None, a.sid or None)
    if not t:
        sys.exit("找不到该航段的会议模板")
    if a.leg == "back_w" and not a.sid:
        sys.exit("{{卸货港}}—{{卸货港}}东—{{西口门}}—{{装货港}}为备用航线，需用 --sid 明确指定模板才会生成")

    st = datetime.datetime.strptime(a.time, "%Y-%m-%d %H:%M")
    et = st + datetime.timedelta(minutes=a.minutes)
    people = ATTEND7

    cfg = {
        "tpl": {"id": t["id"], "name": t["name"], "leg": t["leg"], "body_chars": len(t["body"])},
        "attend": "7人档",
        "header": {
            "hyzt": f"航前会议{a.no}",                     # 主题口径：航前会议+航次号
            "cbhc": a.no,
            "sj": st.strftime("%Y-%m-%d"),
            "jlsj": st.strftime("%Y-%m-%d %H:%M"),
            "hydd": LOCATION[a.leg],
            "hynr": t["body"],
        },
        "people": {"主持人": "{{船长}}", "记录人": "{{大副}}", "签到": people,
                   "确认时间": (et + datetime.timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M")},
        "conclusion": t["conclusion"],
        "opts": {"save": False},
    }
    json.dump(cfg, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"模板 {t['id']} {t['name']}｜正文 {len(t['body'])} 字｜签到 {cfg['attend']}（{len(people)} 人）")
    print(f"主题 {cfg['header']['hyzt']}｜航次 {a.no}｜{cfg['header']['jlsj']}~{et.strftime('%H:%M')}｜地点 {cfg['header']['hydd']}")
    print(f"CFG 已写出 {a.out}")


if __name__ == "__main__":
    main()
