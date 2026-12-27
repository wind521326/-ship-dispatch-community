#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""航次计划配置保存前自检（一票否决制）。

用法：
  python3 scripts/preflight.py --cfg /tmp/cfg_210B.json
  python3 scripts/preflight.py --cfg /tmp/cfg_210B.json --leg back_ww   # 航段不给则按 cfg 里的 leg

检查项：
  1 吃水全部带单位 m，空值不补 0
  2 返程空载口径：货物名称“空载”，载货量留空
  3 转向点行数与航段基准一致（out 18 / back_e 21 / back_ww 19 / back_w 25）
  4 风险 6~7 行，p×s 全部小于 20
  5 风险描述不重复“本航次自…航程…海里。”的航路首句
  6 风险描述/措施不含不属于本航段的地名（E 口、{{水道地标}}、螺头水道等）
  7 安全信息七项齐全、无空项
  8 参与编制人员至少 2 人
  9 安全信息航路段必须等于 routes.json 的渲染结果
  10 除表头四栏外，任何正文/风险/描述不得出现首/尾吃水具体数值（2026-12-25 船长定，RG-NO-DRAFT-DATA）
"""
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import routes


def _draft_guard_module():
    """定位同仓平台指南的 draft_data_guard.py（两仓脱敏目录名不同，按后缀匹配）。"""
    base = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    if not os.path.isdir(base):
        return None
    for d in os.listdir(base):
        if d.endswith("-platform-guide"):
            p = os.path.join(base, d, "scripts", "draft_data_guard.py")
            if os.path.isfile(p):
                sys.path.insert(0, os.path.dirname(p))
                import draft_data_guard as g
                return g
    return None

POINT_BASE = {"out": 18, "back_e": 21, "back_ww": 19, "back_w": 25}
# back_e = {{卸货港}}—东口—{{装货港}}；back_ww = {{卸货港}}—西口—{{装货港}}；back_w = {{卸货港}}—{{卸货港}}东—{{西口门}}—{{装货港}}
FORBIDDEN = {
    "out": ["{{水道地标}}", "{{西口门}}", "{{装货港}}二桥"],
    "back_e": ["{{西口航道地标}}", "{{水道地标}}由南向北"],
    "back_ww": ["{{东口门}}", "{{水道地标}}", "螺头水道"],
    "back_w": ["{{东口门}}", "{{水道地标}}", "螺头水道"],
}
SAFETY_KEYS = ["tax_fzsyhthgzwxx", "tax_tsaqyglgd", "tax_swtqyb", "tax_jsxx",
               "tax_hwxx", "tax_sbqk", "tax_qtfxqk"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cfg", required=True)
    ap.add_argument("--leg", default="")
    a = ap.parse_args()
    c = json.load(open(a.cfg, encoding="utf-8"))
    leg = a.leg or c.get("voyage", {}).get("leg", "")
    h = c.get("header", {})
    bad = []

    # 1 吃水单位
    for k in ("sfg_scs", "sfg_wcs", "mdg_scs", "mdg_wcs"):
        v = str(h.get(k, "") or "")
        if v and not v.endswith("m"):
            bad.append(f"{k} 缺单位：{v}")

    # 2 返程空载口径
    if leg.startswith("back"):
        if str(h.get("tx_zhl", "") or "").strip() not in ("", None):
            bad.append(f"返程载货量应留空，实为 {h.get('tx_zhl')}")
        if str(h.get("tx_nzxhwmc", "") or "").strip() != "空载":
            bad.append(f"返程货物名称应为空载，实为 {h.get('tx_nzxhwmc')}")

    # 3 转向点
    npts = len(c.get("points") or [])
    base = POINT_BASE.get(leg)
    if base and npts != base:
        bad.append(f"转向点 {npts} 行，基准为 {base} 行")

    # 4/5/6 风险行
    rows = c.get("risks") or []
    if not (6 <= len(rows) <= 7):
        bad.append(f"风险行 {len(rows)} 行，应为 6~7 行")
    for i, r in enumerate(rows, 1):
        p = str(r.get("p", "")).strip()
        s = str(r.get("s", "")).strip()
        try:
            v = int(p) * int(s)
        except Exception:
            v = None
        if v is not None and v >= 20:
            bad.append(f"第{i}行 {r.get('factor')} 风险值 {v} ≥ 20")
        desc = r.get("desc", "")
        if desc.startswith("本航次自"):
            bad.append(f"第{i}行描述仍带航路首句")
        blob = desc + " " + (r.get("measure") or "")
        for kw in FORBIDDEN.get(leg, []):
            if kw in blob:
                bad.append(f"第{i}行出现不属于本航段的地名：{kw}")

    # 7 安全信息
    for k in SAFETY_KEYS:
        if not str((c.get("safety") or {}).get(k, "") or "").strip():
            bad.append(f"安全信息缺项：{k}")

    # 8 参与人员
    if len(c.get("compilers") or []) < 2:
        bad.append(f"参与编制人员只有 {len(c.get('compilers') or [])} 人")

    # 9 安全信息航路段必须等于 routes.json 的渲染结果（唯一来源）
    fz = str((c.get("safety") or {}).get("tax_fzsyhthgzwxx", ""))
    if fz:
        want = routes.route_sentence(leg, c.get("voyage", {}).get("dist"))
        if not fz.startswith(want):
            bad.append("安全信息航路段与 routes.json 不一致")

    # 10 除表头四栏外，正文/风险/描述不得出现首/尾吃水具体数值（RG-NO-DRAFT-DATA）
    g = _draft_guard_module()
    if g:
        for k, v in (c.get("header") or {}).items():
            if k in g.HEADER_KEYS:
                continue
            hits = g.find_draft_nums(str(v or ""))
            if hits:
                bad.append(f"header.{k} 出现首/尾吃水具体数值（表头四栏除外）：{hits}")
        for sec in ("safety", "risks", "points"):
            hits = g.find_draft_nums(json.dumps(c.get(sec) or [], ensure_ascii=False))
            if hits:
                bad.append(f"{sec} 出现首/尾吃水具体数值（表头四栏除外）：{hits}")

    if bad:
        print("自检未通过：")
        for b in bad:
            print("  - " + b)
        return 1
    print(f"自检通过：航次 {c.get('voyage', {}).get('no')} / {leg}，"
          f"{npts} 转向点，{len(rows)} 行风险，七项安全信息齐全。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
