#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 oneshot_fill.js 需要的 CFG（航次计划整表填写配置）。

用法：
  python3 scripts/make_cfg.py --no 210 --leg out --quli "2026-11-29 01:30" --cargo 1450 \
      --weather "偏北风4级" --wave 轻浪 --count 7 --out /tmp/cfg_210.json

要点：
- 表头字段 id 权威表（2026-11-28 实测）：
  tx_hc 航次 / tx_zhl 载货量 / tx_nzxhwmc 货物名称 / tx_zhc 总航程（带单位）
  tx_yjhxsj 预计开航 / tx_khsj 预离 / sfg_scs 离港艏 / sfg_wcs 离港艉
  tx_mdgmc 目的港 / tx_ydsj 预抵 / mdg_scs 目的港艏 / mdg_wcs 目的港艉 / tx_qtxx 其他
- 吃水（2026-11-28 用户指正）：目的港吃水＝离港吃水（货未卸），不再写空载吃水。
- 预抵：out T+4 / back_e T+3.5 / back_ww T+4.5 / back_w T+5。
"""
import argparse, json, os, re, subprocess, sys, datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import routes  # 航路段唯一来源
# 船级参数（含重载/空载标准吃水）唯一真相源在平台技能，按同级目录定位。
PLATFORM_SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "..", "ship-platform-guide", "scripts"))
if not os.path.isdir(PLATFORM_SCRIPTS):
    PLATFORM_SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "..", "ship-platform-guide", "scripts"))
sys.path.insert(0, PLATFORM_SCRIPTS)
import ship_config
ROOT = os.path.dirname(HERE)

LEGS = {
    "out": dict(points="out", dist="{{去程航程}}海里", sea="{{进港水道}}、{{东口门}}、{{转向地标}}、{{航道地标}}西、{{主航道}}",
                from_port="{{装货港}}", to_port="{{卸货港}}", plus=4.0, cargo_name="渣土"),
    "back_e": dict(points="back_e", dist="29.12海里", sea="{{主航道}}、{{航道地标}}西、{{水道地标}}、螺头水道、{{东口门}}、{{进港水道}}",
                   from_port="{{卸货港}}", to_port="{{装货港}}", plus=3.5, cargo_name=""),
    "back_ww": dict(points="back_ww", dist="34.92海里", sea="佛渡水道、西口",
                    from_port="{{卸货港}}", to_port="{{装货港}}", plus=4.5, cargo_name=""),
    "back_w": dict(points="back_w", dist="{{备用线航程}}海里", sea="{{卸货港}}岛东侧北上、{{西口门}}、{{装货港}}二桥、{{装货港}}一桥",
                   from_port="{{卸货港}}", to_port="{{装货港}}", plus=5.0, cargo_name=""),
}


def points(leg):
    out = subprocess.check_output([sys.executable, os.path.join(HERE, "points.py"), "dump", leg], cwd=ROOT)
    return json.loads(out.decode("utf-8"))


def risks(leg, count, month, season, seed=None):
    # pick_risk 只有 out/back_e/back_w 三档：{{卸货港}}—西口—{{装货港}}（34.92）在 pick_risk 里叫 back_w，
    # make_cfg 里叫 back_ww，这里做一次映射，避免 back_ww 传进去报 invalid choice。
    risk_leg = {"back_ww": "back_w"}.get(leg, leg)
    cmd = [sys.executable, os.path.join(HERE, "pick_risk.py"), "--leg", risk_leg, "--count", str(count), "--month", str(month)]
    if season:
        cmd += ["--season", season]
    if seed:
        cmd += ["--seed", str(seed)]
    tmp = "/tmp/.risk_cfg.json"
    cmd += ["--out", tmp]
    subprocess.check_call(cmd, cwd=ROOT)
    data = json.load(open(tmp, encoding="utf-8"))
    return data["rows"]


def add_hours(t: str, hours: float) -> str:
    d = dt.datetime.strptime(t, "%Y-%m-%d %H:%M")
    d = d + dt.timedelta(hours=hours)
    m = (d.minute // 15) * 15
    return d.replace(minute=m, second=0).strftime("%Y-%m-%d %H:%M")


SAFETY_TPL = os.path.join(ROOT, "references", "templates", "safety-templates.json")

# 按季节挑套顺序（2026-11-29 接 20 套安全信息模板；台风套 A4/C4 按现状作废，不出现在顺序里）
SEASON_ORDER = {
    "winter": {"out": ["A1", "A2"], "back_e": ["B1", "B5", "B6"], "back_w": ["C1", "C2", "C6", "C7"],
               "back_ww": ["C1", "C2", "C6", "C7"]},
    "spring": {"out": ["A3", "A2"], "back_e": ["B2", "B1"], "back_w": ["C3", "C2"], "back_ww": ["C3", "C2"]},
    "summer": {"out": ["A5", "A2"], "back_e": ["B3", "B1"], "back_w": ["C8", "C2"], "back_ww": ["C8", "C2"]},
    "autumn": {"out": ["A6", "A1"], "back_e": ["B4", "B1"], "back_w": ["C5", "C1"], "back_ww": ["C5", "C1"]},
}


def season_of(month: int) -> str:
    if month in (11, 12, 1, 2):
        return "winter"  # 口径：11月下旬起算冬季，10 月仍按秋季
    if month in (3, 4, 5):
        return "spring"
    if month in (6, 7, 8, 9):
        return "summer"
    return "autumn"


def load_safety_tpl():
    if not os.path.exists(SAFETY_TPL):
        return None
    return json.load(open(SAFETY_TPL, encoding="utf-8"))


def pick_safety_tpl(leg, month, sid=None):
    """返回选中的模板 dict；--sid 指定优先，否则按季节顺序挑。找不到返回 None。"""
    data = load_safety_tpl()
    if not data:
        return None
    by_id = {s["id"]: s for s in data["sets"]}
    if sid:
        s = by_id.get(sid.upper())
        if s:
            return s
    for sid2 in SEASON_ORDER.get(season_of(month), {}).get(leg, []):
        if sid2 in by_id:
            return by_id[sid2]
    for s in data["sets"]:
        if s["leg"] == leg:
            return s
    return None


def norm_weather(weather, wave):
    """气象串规范化（2026-12-08 修复）：weather 若已带浪级词（如传"偏北风4级，轻浪"），
    拼上 wave 会变成"偏北风4级，轻浪，轻浪"。这里去掉 weather 尾部的浪级与多余逗号，
    保证 weather 只含风力、wave 只含浪级，拼一次即可。"""
    w = (weather or '').strip().rstrip('，,、 ')
    if wave and w.endswith(wave):
        w = w[:-len(wave)].rstrip('，,、 ')
    return w


def apply_safety_tpl(texts, tpl, L, weather, wave, dist, route_key=None):
    """用模板覆盖三项差异化内容（通航环境/水文气象/其他风险）与定线制；其余四项沿用固定文本。"""
    # 航路段统一由 routes.json 渲染，正文用本套 fz_rest，改航路只改 routes.json 一处
    if tpl.get("route_key") or tpl.get("fz_rest") is not None:
        fz = routes.compose_fz(route_key or tpl.get("route_key") or "back_w", tpl.get("fz_rest"), dist)
    else:
        fz = routes.compose_fz("back_w", (tpl.get("fz") or ""), dist)
    if fz:
        texts["tax_fzsyhthgzwxx"] = fz
    if tpl.get("dsz"):
        texts["tax_tsaqyglgd"] = tpl["dsz"]
    qyb = (tpl.get("qyb") or "").replace("【风向风力，浪级】", f"{norm_weather(weather, wave)}，{wave}")
    # 气象项只留结论句（用户口径：不写推算与影响说明），截到第一个分句
    qyb = re.split(r"[；。\n]", qyb)[0].strip()
    if qyb:
        texts["tax_swtqyb"] = qyb + "。" if not qyb.endswith("。") else qyb
    if tpl.get("qt"):
        texts["tax_qtfxqk"] = tpl["qt"]
    return texts



def fmt_draft(v):
    """吃水一律带单位 m；空值留空，不补 0。"""
    if not v:
        return ""
    t = str(v).strip()
    if t.endswith("m"):
        return t
    return t + "m"


def safety_texts(L, no, weather, wave, dist, npts, cargo, draft):
    fz, bw = L["from_port"], L["to_port"]
    out = (L["points"] == "out")
    texts = {}
    texts["tax_fzsyhthgzwxx"] = (
        routes.route_sentence(L["points"], dist) + f"全程在宁波舟山核心港区内，航经{L['sea']}。"
        "{{进港水道}}属狭水道，{{渡口}}一带渡轮横越；{{东口门}}在{{主航道}}北口6号警戒区附近，{{相邻泊位}}靠离泊大船进出；"
        "{{航道地标}}一带船流集中；{{主航道}}、{{东口门}}水深大，潮流急，进出口船对遇与横越多。全程备车，按计划航线与浮标逐段核对船位。" if out else
        routes.route_sentence(L["points"], dist) + f"全程在宁波舟山核心港区内，航经{L['sea']}。"
        "{{航道地标}}一带船流集中；{{主航道}}、{{东口门}}水深大，潮流急，进出口船对遇与横越多。全程备车，按计划航线与浮标逐段核对船位。"
    )
    texts["tax_tsaqyglgd"] = (
        "按宁波舟山核心港区定线制与{{装货港}}海事处要求航行。{{航道地标}}附近2号警戒区、4号警戒区按甚高频14频道守听与通报；"
        "{{航道地标}}西、{{主航道}}水域严禁追越。本航线渔船、渔网活动不多，遇偶有渔船作业时按甚高频指定频道守听，减速避让。"
        "能见度不良时，按宁波舟山VTS与{{装货港}}海事处管制要求，禁止靠离泊与航行。"
    )
    texts["tax_swtqyb"] = f"{norm_weather(weather, wave)}，{wave}。"
    # 2027-01-02 更新：{{主航道}}特大桥钢箱梁架设施工延期至 2027-04-30（浙航通〔2026〕1431 号）；
    # 走{{主航道}}的航段（out/back_e/back_ww）自动带施工警戒区口径，备用线 back_w 不经{{主航道}}不带。
    SYY_SG = ("{{主航道}}特大桥钢箱梁架设施工延期至2027年4月30日（浙航通〔2026〕1431号），作业区设警戒船（祺顺交9、祺顺交6、舟顺668、振航拖7等），"
              "禁止无关船舶进入，接近作业区须服从警戒船指挥、保持VHF16守听，慢车通过；{{主航道}}水域船流密集，加强瞭望、提前联系VTS与警戒船。")
    texts["tax_jsxx"] = ("开航前已核对宁波舟山VTS发布的最新航行通告与警告，本航次计划航线无禁航、限航与碍航物通报；"
                         "航行中持续守听甚高频与VTS播报，遇临时交通管制按指令执行。"
                         + (SYY_SG if L.get("points") != "back_w" else ""))
    # 2026-12-25 船长定：航次计划/航次会议任何地方不写首/尾吃水具体数值，仅表头四栏可填
    if cargo:
        texts["tax_hwxx"] = (f"本航次装载{cargo}，装货按配载图均衡装载、装毕平舱，防止横倾与稳性下降。")
    else:
        texts["tax_hwxx"] = ("本航次空载返航，无货物载运，无需积载平舱。")
    texts["tax_sbqk"] = ("开航前完成机电与航行设备自查：主机、舵机、锚设备工况正常；雷达、电子海图、船舶自动识别系统、甚高频工作正常；"
                         "本船雷达无自动标绘功能，靠雷达与船舶自动识别系统人工核对来船动态。消防、救生设备齐全有效。")
    texts["tax_qtfxqk"] = ("本航次为国内沿海航行，不涉及战区与海盗活动区域，无战争与武装劫持风险；"
                           "寒潮大风期按舟山中西部海域预报风力阵风9级掌握，达此风力按宁波渣土船联合体要求直接禁止开航。")
    return texts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no", required=True, help="航次号，如 210 / 210B")
    ap.add_argument("--leg", default="out", choices=list(LEGS))
    ap.add_argument("--draft-mode", choices=("auto", "loaded", "ballast"), default="auto",
                    help="吃水模式；默认有货自动重载、无货自动空载，标准值读船况配置表")
    ap.add_argument("--from-fore", help="当次离港艏吃水覆盖（米）")
    ap.add_argument("--from-aft", help="当次离港艉吃水覆盖（米）")
    ap.add_argument("--to-fore", help="当次目的港艏吃水覆盖（米）")
    ap.add_argument("--to-aft", help="当次目的港艉吃水覆盖（米）")
    ap.add_argument("--quli", required=True, help="预离时刻 YYYY-MM-DD HH:MM")
    ap.add_argument("--cargo", default="", help="载货量吨数；返程空载留空")
    ap.add_argument("--weather", default="偏北风4级")
    ap.add_argument("--wave", default="轻浪")
    ap.add_argument("--count", type=int, default=7)
    ap.add_argument("--month", type=int, default=dt.date.today().month)
    ap.add_argument("--season", default="")
    ap.add_argument("--sid", default="", help="指定安全信息模板编号（A1~C8）；留空按航向+月份自动挑")
    ap.add_argument("--no-safety-tpl", action="store_true", help="不用20套模板，退回母版现场拼")
    ap.add_argument("--compilers", default="{{船长}},{{大副}}")
    ap.add_argument("--save", action="store_true", help="填完自动点保存")
    ap.add_argument("--out", default="/tmp/cfg.json")
    a = ap.parse_args()

    L = LEGS[a.leg]
    pts = points(L["points"])
    dist = L["dist"]
    eta = add_hours(a.quli, L["plus"])
    cargo_digits = str(a.cargo).strip().rstrip("吨").strip()  # 兼容传入带单位，去单位保留数字
    cargo_txt = ""
    if cargo_digits:
        cargo_txt = f"{L['cargo_name']}{cargo_digits}吨"
        cargo_no = f"{cargo_digits}吨"  # 2026-11-30 用户定：载货量栏带单位
    else:
        # 返程空载：用户定口径（2026-11-29）载货量栏留空，不填 0
        cargo_no = ""

    draft = ship_config.resolve_drafts(
        a.draft_mode, cargo=a.cargo, overrides={
            "from_fore": a.from_fore, "from_aft": a.from_aft,
            "to_fore": a.to_fore, "to_aft": a.to_aft,
        })

    header = {
        "tx_hc": a.no,
        "tx_zhl": cargo_no,
        "tx_nzxhwmc": L["cargo_name"] or ("空载" if not a.cargo else ""),
        "tx_zhc": dist,
        "tx_yjhxsj": a.quli,
        "tx_khsj": a.quli,
        "sfg_scs": fmt_draft(draft["from_fore"]),
        "sfg_wcs": fmt_draft(draft["from_aft"]),
        "tx_cfgmc": L["from_port"],
        "tx_mdgmc": L["to_port"],
        "tx_ydsj": eta,
        "mdg_scs": fmt_draft(draft["to_fore"]),
        "mdg_wcs": fmt_draft(draft["to_aft"]),
        "tx_qtxx": (f"装载{cargo_txt}。" if cargo_txt else "本航次空载返航。"),
    }

    draft4 = (draft["from_fore"], draft["from_aft"], draft["to_fore"] or "-", draft["to_aft"] or "-")
    safety = safety_texts(L, a.no, a.weather, a.wave, dist, len(pts), cargo_txt, draft4)
    tpl = None if a.no_safety_tpl else pick_safety_tpl(a.leg, a.month, a.sid or None)
    if tpl:
        safety = apply_safety_tpl(safety, tpl, L, a.weather, a.wave, dist, route_key=L["points"])

    rows = []
    for r in risks(a.leg, a.count, a.month, a.season):
        # 风险描述里不再带“本航次自…航程…海里。”的航路首句（累赘），航路段只在安全信息里写一次
        desc = re.sub(r"^本航次自[^。]*海里。", "", r["desc"])
        # 借别的航段的模板行时，把不属于本航段的地名换成实际经过的水域
        LEG_FIX = {
            "back_ww": {"{{东口门}}": "{{主航道}}"},        # {{卸货港}}—西口—{{装货港}}：经{{主航道}}，不经过{{东口门}}
            "back_w": {"{{东口门}}": "条帚门进口航道"},  # {{卸货港}}—{{卸货港}}东—{{西口门}}—{{装货港}}：走条帚门
        }
        fix = LEG_FIX.get(a.leg, {})
        for k, v in fix.items():
            desc = desc.replace(k, v)
            r["measures"] = (r.get("measures") or "").replace(k, v)
        rows.append({
            "unit": r["unit"], "factor": r["factor"], "desc": desc,
            "measure": r["measures"],
            "events": r["events"], "p": str(r["p"]), "s": str(r["s"]),
        })

    cfg = {
        "voyage": {"no": a.no, "leg": a.leg, "quli": a.quli, "eta": eta, "dist": dist, "points": len(pts)},
        "header": header,
        "safety": safety,
        "points": pts,
        "compilers": [x.strip() for x in a.compilers.split(",") if x.strip()],
        "risks": rows,
        "opts": {"save": bool(a.save), "gap": 130, "addGap": 120},
    }
    json.dump(cfg, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"CFG 已生成：{a.out}")
    print(f"  航次 {a.no} / {a.leg}  预离 {a.quli} → 预抵 {eta}  航程 {dist}  转向点 {len(pts)}")
    print(f"  风险 {len(rows)} 行：" + "、".join(f"{r['factor']}({int(r['p'])*int(r['s'])})" for r in rows))
    print(f"  参与编制人员：{cfg['compilers']}   （保存开关 opts.save={cfg['opts']['save']}）")
    print(f"  安全信息模板：{(tpl['id'] + ' ' + tpl['name']) if tpl else '母版现场拼（未接20套）'}")


if __name__ == "__main__":
    main()
