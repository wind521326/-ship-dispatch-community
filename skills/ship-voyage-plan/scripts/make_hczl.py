#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""航次指令配置生成器（2026-12-08 新建）。

用法：
  python3 make_hczl.py --no 217 --leg out --quli "2026-12-08 12:00" --out /tmp/hczl_217.json
  python3 make_hczl.py --no 217B --leg back_e --quli "2026-12-08 01:00" --out /tmp/hczl_217B.json

口径（固化，勿改）：
  - 途经港 tjg 恒留空（本船固定航线，用户 2026-12-07 定，不再询问）
  - 载货量 zhl 带单位"吨"（去程）；返程空载留空
  - jhzxsj 格式 YYYY-MM-DD HH:MM:SS
  - 港口按 leg 取 make_cfg.py 同一套 LEGS 常量
  - 默认只填不提交（submit/save 均 False）——发起另行处理
"""
import os
import sys
import json
import argparse
import datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# 航次指令港口口径与 make_cfg.LEGS 同源（避免两处维护）：能 import 就 import，否则用内置表
try:
    import make_cfg as _mc
    LEGS = _mc.LEGS
except Exception:
    LEGS = {
        "out": dict(from_port="{{装货港}}", to_port="{{卸货港}}", cargo_name="渣土"),
        "back_e": dict(from_port="{{卸货港}}", to_port="{{装货港}}", cargo_name=""),
        "back_ww": dict(from_port="{{卸货港}}", to_port="{{装货港}}", cargo_name=""),
        "back_w": dict(from_port="{{卸货港}}", to_port="{{装货港}}", cargo_name=""),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no", required=True, help="航次号，如 217 / 217B")
    ap.add_argument("--leg", default="out", choices=list(LEGS))
    ap.add_argument("--quli", required=True, help="预离时刻 YYYY-MM-DD HH:MM")
    ap.add_argument("--cargo", default="", help="载货量吨数；去程默认 1450，返程空载留空")
    ap.add_argument("--out", default="/tmp/hczl.json")
    a = ap.parse_args()

    leg = LEGS[a.leg]
    # 预离补秒
    quli = a.quli.strip()
    if len(quli) == 16:
        quli += ":00"

    # 载货量：去程默认 {{载货量}} 吨；返程带 B 视为空载留空
    is_back = a.leg.startswith("back") or "B" in a.no
    if is_back:
        cargo = ""
    else:
        raw = a.cargo or "1450"
        cargo = raw if raw.endswith("吨") else raw + "吨"

    cfg = {
        "hc": a.no,
        "jhzxsj": quli,
        "cfg": leg["from_port"],
        "tjg": "",                       # 途经港恒留空
        "mdg": leg["to_port"],
        "nzxhwmc": leg.get("cargo_name", "") if not is_back else "",
        "zhl": cargo,
        "qtxx": ("装载" + leg.get("cargo_name", "") + cargo + "。") if cargo else "",
        "yj_1": "",
        "submit": False,
        "save": False,
    }
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    print("已生成", a.out)
    print(json.dumps(cfg, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
