#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成开航前自查一次性填单配置（SCFG），配合 oneshot_selfcheck.js 使用。

2026-12-15 升级：支持散货船 43 项（通用 27 + 散货船增项 16），默认 43；--tpl 27 可回旧单。

用法：
  # 1) {{船长}}发起（当前港/下一港 + 43 项岗位指派）
  python3 scripts/make_scfg.py --no 223B --stage init --submit --confirm-ok --out /tmp/scfg_223B_init.json
  # 2) {{大副}}检查（29 项）
  python3 scripts/make_scfg.py --no 223B --stage inspect --role {{大副}} --submit --confirm-ok --out /tmp/scfg_223B_zzg.json
  # 3) {{轮机长}}检查（8 项）
  python3 scripts/make_scfg.py --no 223B --stage inspect --role {{轮机长}} --submit --confirm-ok --out /tmp/scfg_223B_ysy.json
  # 4) {{船长}}确认（意见+日期）
  python3 scripts/make_scfg.py --no 223B --stage confirm --long --submit --confirm-ok --out /tmp/scfg_223B_cz.json
  # 旧 27 项单：任意命令加 --tpl 27

判定口径（真相源 references/templates/selfcheck-43.json）：
- 去程重载 / 空载返程分别取 value_out / value_back；散货船增项两程不同已内置。
- 序号20 货物积载隔离绑扎系固：去程重载=1 是、返程空放=3 不适用（本船固定规则，模板该值置 null 由脚本按方向补）。
- 通用项除序号20 外两程一致；序号4/11/24 固定不适用。
- 港口写法：当前港=港口+" Voyage "+航次号，下一港只写地名；确认日期只到日。
- 43 项全表：去程 是33/不适用10；返程 是29/不适用14。
"""
import argparse, json, os, datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TPL_DIR = os.path.join(ROOT, "references", "templates")
PEOPLE = {"{{船长}}": "船长", "{{大副}}": "大副", "{{轮机长}}": "轮机长"}


def item_value(it, direction):
    """按方向求该项勾选值：1 是 / 2 否 / 3 不适用。"""
    vo = it.get("value_out", it.get("value"))
    vb = it.get("value_back")
    if vb is not None and vo is not None:
        return vo if direction == "out" else vb
    if vo is not None:
        return vo
    if it.get("idx") == 20:
        return 1 if direction == "out" else 3
    cond = it.get("conditional")
    if cond:
        return cond["by_dir"][direction]
    raise SystemExit(f"第 {it.get('idx')} 项无判定值，请补模板")


def role_match(it, person, duty):
    """43 模板散货船项 role='大副 {{大副}}'，通用项 role='大副'，两者都认。"""
    r = it.get("role", "")
    if r == duty:
        return True
    parts = r.split()
    return len(parts) >= 2 and parts[0] == duty and parts[-1] == person


def plain_role(r):
    """岗位下拉 option 只有职务名；复合角色'大副 {{大副}}'→'大副'（init 指派专用）。"""
    return (r or "").split()[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no", required=True, help="航次号，如 223 / 223B")
    ap.add_argument("--tpl", default="43", choices=["27", "43"], help="模板：43（默认，散货船）/27（旧单）")
    ap.add_argument("--dir", default="", choices=["", "out", "back"], help="去程 out / 返程 back；留空按航次号带 B 判")
    ap.add_argument("--stage", required=True, choices=["init", "inspect", "confirm"])
    ap.add_argument("--role", default="", help="inspect 阶段的账号：{{船长}}/{{大副}}/{{轮机长}}")
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--long", action="store_true", help="确认意见用长句")
    ap.add_argument("--submit", action="store_true", help="填完点提交（须同时 --confirm-ok）")
    ap.add_argument("--confirm-ok", action="store_true", help="用户已明确同意提交/确认，缺此项只保存")
    ap.add_argument("--save", action="store_true", help="只保存不提交")
    ap.add_argument("--out", default="/tmp/scfg.json")
    a = ap.parse_args()

    tpl_file = "selfcheck-43.json" if a.tpl == "43" else "selfcheck-27.json"
    t = json.load(open(os.path.join(TPL_DIR, tpl_file), encoding="utf-8"))
    direction = a.dir or ("back" if a.no.upper().endswith("B") else "out")
    p = t["ports"][direction]
    dqgk = f"{p['dqgk']} Voyage {a.no}"
    xygk = p["xygk"]

    items = []
    for src in t["items"]:
        it = dict(src)
        v = item_value(it, direction)
        it["value"] = v
        if v == 3 and direction == "back":
            cond = it.get("conditional")
            if cond and cond.get("na_reason_back"):
                it["na_reason"] = cond["na_reason_back"]
        items.append(it)

    if a.stage == "init":
        # 发起页岗位下拉 option 只有纯职务名；散货船项的复合 role（"大副 {{大副}}"）须规整，
        # 否则 oneshot 的 setRole 用整串匹配 option 文本必失败（2026-12-15 223B 实单踩坑）。
        for it in items:
            it["role"] = plain_role(it.get("role", ""))

    if a.stage == "inspect":
        if not a.role:
            raise SystemExit("inspect 阶段必须给 --role（{{船长}}/{{大副}}/{{轮机长}}）")
        if a.role not in PEOPLE:
            raise SystemExit(f"未知账号 {a.role}")
        duty = PEOPLE[a.role]
        items = [x for x in items if role_match(x, a.role, duty)]
        if not items:
            raise SystemExit(f"{a.role}（{duty}）名下没有自查项")

    opinion = ""
    if a.stage == "confirm":
        tpl = t["opinion"]["long_tpl"] if a.long else t["opinion"]["tpl"]
        opinion = tpl.format(no=a.no)

    cfg = {
        "voyage": {"no": a.no, "dir": direction, "tpl": a.tpl, "dqgk": dqgk, "xygk": xygk},
        "stage": a.stage, "role": a.role,
        "dqgk": dqgk if a.stage == "init" else "",
        "xygk": xygk if a.stage == "init" else "",
        "items": items,
        "zgms": t.get("zgms", "无"),
        "opinion": opinion if a.stage == "confirm" else "",
        "date": a.date if a.stage == "confirm" else "",
        "submit": bool(a.submit and a.confirm_ok),
        "save": bool(a.save or not (a.submit and a.confirm_ok)),
    }
    json.dump(cfg, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    def stat(rows):
        return (len(rows), sum(1 for x in rows if x["value"] == 1),
                sum(1 for x in rows if x["value"] == 3),
                sum(1 for x in rows if x["value"] == 2))

    n, yes, na, no = stat(items)
    print(f"SCFG 已生成：{a.out}（模板 {a.tpl}）")
    print(f"  航次 {a.no}（{'重载去程' if direction=='out' else '空载返程'}）  当前港 {dqgk}  下一港 {xygk}  阶段 {a.stage}" + (f"  账号 {a.role}" if a.role else ""))
    print(f"  本阶段代入 {n} 项：是 {yes} / 不适用 {na} / 否 {no}")
    na_items = [x for x in items if x["value"] == 3]
    if na_items:
        print("  需核对的不适用项：")
        for x in na_items:
            print(f"    · 序号 {x['idx']}（{x['group']}）{x['name']}" + (f" —— {x.get('na_reason','')}" if x.get("na_reason") else ""))
    if opinion:
        print(f"  确认意见：{opinion}   日期 {a.date}")

    # 全表办结话术（动作闸门：脚本按实际值算好，办单收尾照念，不靠临场记）
    allrows = []
    for src in t["items"]:
        it = dict(src)
        it["value"] = item_value(it, direction)
        allrows.append(it)
    _, _, na_all, _ = stat(allrows)
    na_gen = sum(1 for x in allrows if x["value"] == 3 and x.get("group") == "散货船增项")
    na_com = na_all - na_gen
    label = "重载去程" if direction == "out" else "空载返程"
    print(f"  【办结话术·闸门】本次为{label}，不适用共勾选 {na_all} 项（通用 {na_com} 项＋散货船增项 {na_gen} 项），其余为「是」。")


if __name__ == "__main__":
    main()
