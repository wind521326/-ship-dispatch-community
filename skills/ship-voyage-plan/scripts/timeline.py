#!/usr/bin/env python3
"""航次计划离线时间/点位计算（2026-11-25 v1）

用途：进平台前把时间全部算好，页面里只照抄，不再边填边算。

口径（2026-11-25 用户确定）：
  预离：按“当前时间 + 1.5h 或 +3h”，四舍五入到 15 分钟（如 08:58 → 09:00）
  预抵：去程 T+4；返程①{{东口门}} T+3.5；返程②{{西口门}} T+4.5
  航行计划表内“预抵时间”列整列留空，本脚本只给“会议通报用”的参考时刻

用法：
  python3 timeline.py --now "2026-11-25 13:33" --dir out --plus 3
  python3 timeline.py --yl "2026-11-25 17:00" --dir out --vessel-v 7.2
"""
import argparse, datetime as dt, json, math

RULES = {
    "out":      {"name": "去程 {{装货港}}→{{卸货港}}",   "nm": 27.23, "h": 4.0},
    "back_e":   {"name": "返程①{{东口门}}",    "nm": 29.09, "h": 3.5},
    "back_w":   {"name": "返程②{{西口门}}",    "nm": 34.86, "h": 4.5},
}

def round15(t: dt.datetime) -> dt.datetime:
    """一律向上取整到 15 分钟（08:58→09:00、16:33→16:45），避免计划时刻早于实际。"""
    base = t.replace(minute=0, second=0, microsecond=0)
    q = (t.minute + 14) // 15
    return base + dt.timedelta(minutes=15 * q)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--now", help="当前时间 YYYY-MM-DD HH:MM")
    ap.add_argument("--plus", type=float, default=3.0, help="加 1.5 或 3 小时")
    ap.add_argument("--yl", help="直接指定预离时间")
    ap.add_argument("--dir", required=True, choices=list(RULES))
    ap.add_argument("--vessel-v", type=float, default=None, help="平均航速（节），给了就按航程推实际时刻")
    a = ap.parse_args()

    if a.yl:
        yl = dt.datetime.strptime(a.yl, "%Y-%m-%d %H:%M")
    else:
        yl = round15(dt.datetime.strptime(a.now, "%Y-%m-%d %H:%M") + dt.timedelta(hours=a.plus))

    r = RULES[a.dir]
    yd = yl + dt.timedelta(hours=r["h"])
    out = {
        "direction": r["name"],
        "nm": r["nm"],
        "pre_leave": yl.strftime("%Y-%m-%d %H:%M"),
        "pre_arrive": yd.strftime("%Y-%m-%d %H:%M"),
        "header_fields": {"预离": yl.strftime("%Y-%m-%d %H:%M"), "预抵": yd.strftime("%Y-%m-%d %H:%M")},
        "plan_table": "预抵时间列整列留空",
        "duration_h": r["h"],
    }
    if a.vessel_v:
        out["eta_by_speed"] = (yl + dt.timedelta(hours=r["nm"] / a.vessel_v)).strftime("%Y-%m-%d %H:%M")
        out["speed_note"] = f"{r['nm']}/{a.vessel_v}节 = {r['nm']/a.vessel_v:.2f}h，与口径 {r['h']}h 偏差 {(r['nm']/a.vessel_v)-r['h']:+.2f}h"
    print(json.dumps(out, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
