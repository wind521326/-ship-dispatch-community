#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
船况配置表联动器（船级参数唯一真相源 · 第19条"单点修改"架构的船况侧）
==========================================================================
为什么有它（2026-12-28 船长口述「生成一份{{船名}}船况配置表，以后改参数直接改这张表，
其他地方自动联动」后立，硬规矩）：

  病根＝船级参数（港口、签到名单、三岗分工、下一执行人白名单、字典 id、项数）
  散落在多个脚本与文档里：preflight_check.py 硬写 DEFAULT_PORT／BAD_NEXT_RY，
  draft_meeting.py 硬写 7 人名单与船名，航次卡片各写各的 ⇒
  ① 改一个参数要动三四处，漏一处就出现"新口径一处生效、旧口径还在跑"的分裂；
  ② 漂移无检测点，靠人记（与「动单前没拉两仓」「复盘发前没过闸」同一个病：规则有、无强制执行点）。

  正解＝本脚本 + references/ship-config.json：
    · 〔锚点:RG-SHIP-CONFIG-SINGLE-SOURCE〕船级参数只在 ship-config.json 维护一处；
    · 脚本一律经 load() 读本表（改表即联动）；
    · `check` 扫引用处：未接线（还在硬编码）或残留旧值 ⇒ 红灯，拦住"改表不联动"；
    · `card` 由本表生成人读表（{{船名}}/船况配置表.md），给人看的是镜像、不是第二真相源；
    · `gen-voyage` 由本表继承生成航次卡片骨架（references/voyages/<航次>.json），
      航次级参数（航次号/载货/预离预抵）仍属航次卡片，不进本表。

用法：
  python3 ship_config.py show                 # 打印当前生效船况参数
  python3 ship_config.py set-draft --mode loaded --from-fore 3.8 --from-aft 4.0 --to-fore 3.8 --to-aft 4.0
  python3 ship_config.py set-draft --mode ballast --from-fore 0.8 --from-aft 2.0 --to-fore "" --to-aft ""
  python3 ship_config.py card                 # 由本表生成人读表（改表后跑）
  python3 ship_config.py check                # 漂移检测：未接线/残留硬编码/残留旧值 ⇒ exit 1
  python3 ship_config.py gen-voyage --no 231 --direction out --pre-departure "..." --arrive "..."
  python3 ship_config.py selftest             # 红绿双向自检
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))          # 仓库根
SRC = os.path.join(HERE, "..", "references", "ship-config.json")       # 真相源
CARD = os.path.join(ROOT, "{{船名}}", "船况配置表.md")                   # 人读表（生成物）
VOYAGES = os.path.join(HERE, "..", "references", "voyages")             # 航次卡片目录
SELF = os.path.abspath(__file__)

# 回退默认（真相源缺失时用；与 ship-config.json 当前值保持一致）
_DEFAULTS = {
    "ship": {"name_cn": {"value": "{{船名}}"}, "name_en": {"value": "{{船名英文}}"},
             "mmsi": {"value": "{{MMSI}}"}, "gross_tonnage": {"value": "985"},
             "ship_type": {"value": "国内沿海散货船"}},
    "drafts": {
        "loaded": {"from_fore": {"value": "3.8"}, "from_aft": {"value": "4.0"},
                   "to_fore": {"value": "3.8"}, "to_aft": {"value": "4.0"}},
        "ballast": {"from_fore": {"value": "0.8"}, "from_aft": {"value": "2.0"},
                    "to_fore": {"value": ""}, "to_aft": {"value": ""}},
    },
    "ports": {"departure": {"value": "{{装货港}}"}, "destination": {"value": "{{卸货港}}"}},
    "crew": {"order": ["{{船长}}", "{{大副}}", "{{大管轮}}", "{{轮机长}}", "{{机工}}", "{{水手}}", "{{水手}}"],
             "roles": {"船长": "{{船长}}", "大副": "{{大副}}", "轮机长": "{{轮机长}}"}},
    "meeting": {"signin_7": "7人档（{{船长}}、{{大副}}、{{大管轮}}、{{轮机长}}、{{机工}}、{{水手}}、{{水手}}）",
                "signin_deck": "甲板部档（{{船长}}、{{大副}}、{{水手}}、{{水手}}）"},
    "selfcheck": {"items_total": 43, "duty_split": {"{{大副}}": 29, "{{轮机长}}": 8, "{{船长}}": 6}},
    "submit": {"next_executor_allowed": ["{{海务}}", "{{海务}}"]},
    "drift_watch": {"items": []},
}


# ────────────────────────── 读真相源 ──────────────────────────
def load(path=None):
    """读船况配置表；读不到回退内置默认（保证脚本拷到别处仍能自检）。"""
    p = path or os.path.abspath(SRC)
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else json.loads(json.dumps(_DEFAULTS))
    except Exception:
        return json.loads(json.dumps(_DEFAULTS))


def source_ok(path=None):
    return os.path.isfile(path or os.path.abspath(SRC))


def _dig(cfg, key):
    """点路径取值：'ports.departure' → cfg['ports']['departure']（可能是 {value:..} 或裸值）。"""
    cur = cfg
    for part in key.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    if isinstance(cur, dict) and "value" in cur:
        return cur["value"]
    return cur


def resolve_drafts(mode="auto", cargo=None, cfg=None, overrides=None):
    """返回航次计划表头四栏吃水：离港艏、离港艉、目的港艏、目的港艉。

    mode: auto（有货→loaded，无货→ballast）/ loaded / ballast。
    overrides: 可传 from_fore/from_aft/to_fore/to_aft，覆盖当次航次标准值。
    """
    cfg = cfg or load()
    if mode == "auto":
        mode = "loaded" if str(cargo or "").strip() else "ballast"
    if mode not in ("loaded", "ballast"):
        raise ValueError("吃水模式只能是 auto / loaded / ballast")
    block = (cfg.get("drafts") or {}).get(mode) or {}
    out = {}
    for key in ("from_fore", "from_aft", "to_fore", "to_aft"):
        out[key] = _dig(block, key)
        if out[key] is None:
            out[key] = ""
    for key, val in (overrides or {}).items():
        if key in out and val is not None:
            out[key] = val
    return out


def _fingerprints(value):
    """把配置取值转成"字面量指纹"列表：改了配置，这些字面量就该从引用文件里消失。

    只收字符串型取值（长度≥2）：数字型（29/8/6 这类小整数）极易与无关数字撞车、
    误报一片，数值型参数的旧值残留改由 _old_values 登记机制查。
    """
    out = []
    if isinstance(value, dict):
        for v in value.values():
            out.extend(_fingerprints(v))
    elif isinstance(value, (list, tuple)):
        for v in value:
            out.extend(_fingerprints(v))
    elif isinstance(value, str):
        # 数字字符串（如吃水 4.0、航时 4.5）极易与无关数字撞车，漂移靠 required/forbidden_tokens 守。
        if len(value) >= 2 and not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value.strip()):
            out.append(value)
    return out


# ────────────────────────── set-draft（快速改标准吃水） ──────────────────────────
def set_draft_values(cfg_path, mode, updates):
    """只改 ship-config.json 中一个模式的标准吃水，返回更新后的配置。"""
    if mode not in ("loaded", "ballast"):
        raise ValueError("模式只能是 loaded / ballast")
    allowed = ("from_fore", "from_aft", "to_fore", "to_aft")
    changes = {k: str(v).strip() for k, v in updates.items() if k in allowed and v is not None}
    if not changes:
        raise ValueError("至少给一个吃水字段")
    for k, v in changes.items():
        if v and not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", v):
            raise ValueError("%s 必须是数字或留空" % k)
    with open(cfg_path, encoding="utf-8") as f:
        cfg = json.load(f)
    for k, v in changes.items():
        cell = cfg["drafts"][mode].setdefault(k, {})
        cell["value"] = v
        cell.setdefault("unit", "m")
        cell["evidence"] = "2026-12-28 船长口述快速改表（ship_config.py set-draft）"
    tmp = cfg_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, cfg_path)
    return cfg


def cmd_set_draft(cfg, args):
    if args.cfg:
        print("set-draft 只允许改默认唯一真相源，不能指定 --cfg")
        return 2
    try:
        cfg = set_draft_values(SRC, args.mode, {
            "from_fore": args.from_fore, "from_aft": args.from_aft,
            "to_fore": args.to_fore, "to_aft": args.to_aft,
        })
    except Exception as e:
        print("❌ 改吃水失败：%s" % e)
        return 1
    print("✅ 已改唯一真相源：%s（%s）" % (os.path.relpath(SRC, ROOT), args.mode))
    return cmd_card(cfg, args)


# ────────────────────────── show ──────────────────────────
def cmd_show(cfg, args):
    print("=== {{船名}} 船况配置表（生效值 · 真相源 %s）===" % os.path.relpath(SRC, ROOT))
    for sec in ("ship", "drafts", "ports", "routes", "crew", "accounts", "dicts", "meeting", "selfcheck", "submit"):
        v = cfg.get(sec)
        if v is None:
            continue
        print("\n[%s]" % sec)
        if sec == "drafts":
            for mode in ("loaded", "ballast"):
                d = resolve_drafts(mode, cfg=cfg)
                print("  %-22s = 离港艏 %s m / 离港艉 %s m / 目的港艏 %s m / 目的港艉 %s m"
                      % (mode, d["from_fore"], d["from_aft"], d["to_fore"] or "空", d["to_aft"] or "空"))
            continue
        if isinstance(v, dict):
            for k, val in v.items():
                if k.startswith("_"):
                    continue
                if isinstance(val, dict) and "value" in val:
                    extra = ""
                    if val.get("unit"):
                        extra += " " + val["unit"]
                    if val.get("distance_nm"):
                        extra += " (%s nm)" % val["distance_nm"]
                    if val.get("evidence"):
                        extra += "  ← " + str(val["evidence"])[:48]
                    print("  %-22s = %s%s" % (k, val["value"], extra))
                elif isinstance(val, dict):
                    print("  %-22s = %s" % (k, ", ".join("%s:%s" % (a, b) for a, b in list(val.items())[:6])))
                elif isinstance(val, list):
                    print("  %-22s = %s" % (k, "、".join(str(x) for x in val)))
                else:
                    print("  %-22s = %s" % (k, val))
    return 0


# ────────────────────────── card（人生成表） ──────────────────────────
def cmd_card(cfg, args):
    lines = ["# {{船名}} 船况配置表（由 ship-config.json 自动生成，勿手改）", "",
             "> 唯一真相源：`skills/ship-platform-guide/references/ship-config.json`。",
             "> 改参数只改该文件 → 跑 `python3 skills/ship-platform-guide/scripts/ship_config.py card` 重生成本表，",
             "> 再跑 `... ship_config.py check` 核引用处是否已联动；脚本与文档一律读本表，改一处即联动。",
             "> 当次航次参数（航次号/载货量/实际吃水/预离预抵）不在本表，见 `references/voyages/<航次>.json`。", "",
             "> **快速改吃水**：只改下面「二、重载/空载标准吃水」四个值；`make_cfg.py` 与航次卡片自动联动。",
             "> 最快命令：`python3 skills/ship-platform-guide/scripts/ship_config.py set-draft --mode loaded --from-fore 3.8 --from-aft 4.0 --to-fore 3.8 --to-aft 4.0`（空载把 `loaded` 改 `ballast`）。", ""]
    order = [("ship", "一、船舶静态参数"), ("drafts", "二、重载/空载标准吃水（改这里即联动）"),
             ("ports", "三、港口与码头"), ("routes", "四、习惯航线"),
             ("crew", "五、船员编制"), ("accounts", "六、账号与角色（口令见 01-平台与账号.md）"),
             ("dicts", "七、平台字典 id"), ("meeting", "八、航次会议签到档"),
             ("selfcheck", "九、开航前自查项数与三岗分工"), ("submit", "十、提交与下一执行人")]
    for sec, title in order:
        v = cfg.get(sec)
        if not v:
            continue
        lines += ["## %s" % title, ""]
        if sec == "drafts":
            lines += ["| 模式 | 离港艏吃水 | 离港艉吃水 | 目的港艏吃水 | 目的港艉吃水 |",
                      "|---|---:|---:|---:|---:|"]
            for mode, label in (("loaded", "重载"), ("ballast", "空载")):
                d = resolve_drafts(mode, cfg=cfg)
                lines.append("| %s | %s | %s | %s | %s |" % (
                    label, d["from_fore"], d["from_aft"], d["to_fore"] or "留空", d["to_aft"] or "留空"))
            lines += ["", "单位：米。重载目的港通常同离港；空载目的港按既有口径留空。", ""]
            continue
        for k, val in v.items():
            if k.startswith("_"):
                continue
            if isinstance(val, dict) and "value" in val:
                unit = (" " + val["unit"]) if val.get("unit") else ""
                nm = ("，%s" % val["distance_nm"]) if val.get("distance_nm") else ""
                note = ("  ← " + str(val["evidence"])) if val.get("evidence") else ""
                lines.append("- **%s**：%s%s%s%s" % (k, val["value"], unit, nm, note))
            elif isinstance(val, dict):
                inner = "、".join("%s：%s" % (a, b) for a, b in val.items() if not str(a).startswith("_"))
                lines.append("- **%s**：%s" % (k, inner))
            elif isinstance(val, list):
                lines.append("- **%s**：%s" % (k, "、".join(str(x) for x in val)))
            else:
                lines.append("- **%s**：%s" % (k, val))
        lines.append("")
    os.makedirs(os.path.dirname(CARD), exist_ok=True)
    with open(CARD, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("✅ 人读表已生成：%s（%d 字节）" % (CARD, os.path.getsize(CARD)))
    return 0


# ────────────────────────── check（漂移检测） ──────────────────────────
def check(cfg, root=ROOT, cfg_path=None):
    """返回 (错误列表, 说明列表)。错误非空＝有漂移。"""
    errs, notes = [], []
    watch = (cfg.get("drift_watch") or {}).get("items") or []
    old_values = cfg.get("_old_values") or []
    for item in watch:
        key = item.get("key")
        targets = item.get("targets") or []
        val = _dig(cfg, key)
        if val is None:
            errs.append("[配置缺项] drift_watch 登记的 %s 在配置表里取不到值" % key)
            continue
        fps = _fingerprints(val)
        for rel in targets:
            path = os.path.join(root, rel)
            if not os.path.isfile(path):
                errs.append("[引用文件缺失] %s（%s 的引用处）" % (rel, key))
                continue
            txt = open(path, encoding="utf-8", errors="replace").read()
            if "ship_config" not in txt:
                errs.append("[未接线] %s 未读船况配置表（%s）——改表不会联动到此文件，须改为经 ship_config 取值"
                            % (rel, key))
                continue
            missing = [t for t in (item.get("required_tokens") or []) if t not in txt]
            if missing:
                errs.append("[接线不完整] %s 缺少调用「%s」（%s）——参数不会真正联动"
                            % (rel, "、".join(missing), key))
            forbidden = [t for t in (item.get("forbidden_tokens") or []) if t in txt]
            if forbidden:
                errs.append("[旧结构残留] %s 仍含「%s」（%s）——须删除旧硬编码结构"
                            % (rel, "、".join(forbidden), key))
            for fp in fps:
                if fp in txt:
                    errs.append("[残留硬编码] %s 里仍写死「%s」（%s 的值）——须改为经 ship_config 取值"
                                % (rel, fp, key))
                    break
    # 旧值残留（人工登记历史值，改参数时把旧值写进 _old_values）
    for old in old_values:
        for rel in (cfg.get("drift_watch") or {}).get("scan_files") or []:
            path = os.path.join(root, rel)
            if not os.path.isfile(path):
                continue
            txt = open(path, encoding="utf-8", errors="replace").read()
            if old in txt:
                errs.append("[残留旧值] %s 里仍是旧值「%s」——参数已改，请同步引用处" % (rel, old))
    notes.append("已核 %d 项登记参数、%d 个引用文件" % (len(watch), sum(len(i.get("targets") or []) for i in watch)))
    if not source_ok(cfg_path):
        errs.append("[真相源缺失] %s 不存在" % os.path.relpath(SRC, ROOT))
    return errs, notes


def cmd_check(cfg, args):
    errs, notes = check(cfg, cfg_path=None if args.cfg is None else os.path.abspath(args.cfg))
    for n in notes:
        print("  · %s" % n)
    if errs:
        print("🔴 船况配置表漂移检测未通过（%d 处）：" % len(errs))
        for e in errs:
            print("   ❌ %s" % e)
        print("  正解：改 %s 一处 → 跑 `ship_config.py card` 重生成人读表 → 按提示同步引用处 → 再跑 check。"
              % os.path.relpath(SRC, ROOT))
        return 1
    print("🟢 船况配置表漂移检测通过（改表已联动到全部登记引用处）")
    return 0


# ────────────────────────── gen-voyage（航次卡片继承） ──────────────────────────
def cmd_gen_voyage(cfg, args):
    if not args.no:
        print("用法：ship_config.py gen-voyage --no <航次号> [--direction out|back] [...]")
        return 2
    direction = args.direction or "out"
    dep = _dig(cfg, "ports.departure")
    dst = _dig(cfg, "ports.destination")
    if direction.startswith("back"):
        dq, xy = dst, dep
    else:
        dq, xy = dep, dst
    route = _dig(cfg, "routes.out" if not direction.startswith("back") else "routes.back_ww")
    draft_mode = args.draft_mode or ("loaded" if (args.cargo or args.tonnage) else "ballast")
    draft = resolve_drafts(draft_mode, cargo=args.cargo or args.tonnage, cfg=cfg, overrides={
        "from_fore": args.from_fore, "from_aft": args.from_aft,
        "to_fore": args.to_fore, "to_aft": args.to_aft,
    })
    card = {
        "_说明": "由 ship_config.py gen-voyage 生成（船级字段继承船况配置表）；航次级参数按当次填写。",
        "_来源": "船况配置表 skills/ship-platform-guide/references/ship-config.json",
        "voyage": {
            "no": args.no, "direction": direction, "route_name": route,
            "cargo": args.cargo or "", "tonnage": args.tonnage or "",
            "sail_plan": {"start": args.pre_departure or "", "end": args.arrive or "",
                          "eta": args.arrive or ""},
        },
        "plan": {"no": args.no, "guid": "", "status": "未办"},
        "draft": {"mode": draft_mode, **draft,
                  "source": "ship-config.json drafts.%s" % draft_mode,
                  "note": "当次实际吃水不同时，只改本航次卡片此段；全局标准改 ship-config.json"},
        "selfcheck": {"no": args.no, "zcid": "", "dqgk": "%s Voyage %s" % (dq, args.no),
                      "xygk": xy, "tpl": _dig(cfg, "selfcheck.items_total"),
                      "duty_split": _dig(cfg, "selfcheck.duty_split"), "status": "未办"},
        "meeting": {"no": args.no, "guid": "", "place": dq,
                    "signin": _dig(cfg, "meeting.signin_7"),
                    "end_time": args.meeting_end or "", "confirm_time": "", "body": "", "status": "未办"},
        "submit": {"next_executor": "",
                   "note": cfg.get("submit", {}).get("note", "")},
        "platform_status": {"plan": "未办", "selfcheck": "未办", "meeting": "未办", "updated": ""},
    }
    os.makedirs(VOYAGES, exist_ok=True)
    fname = args.out or ("%s.json" % args.no)
    path = os.path.join(VOYAGES, fname)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(card, f, ensure_ascii=False, indent=2)
    print("✅ 航次卡片已生成：%s（船级字段继承船况配置表；航次级参数请按当次填写）" % path)
    return 0


# ────────────────────────── selftest（红绿双向） ──────────────────────────
def cmd_selftest(cfg, args):
    import tempfile
    import shutil
    tmp = tempfile.mkdtemp(prefix="shipcfg_")
    rc = 0
    try:
        # 造一份临时仓库：只放被检文件与配置副本
        repo = os.path.join(tmp, "repo")
        os.makedirs(repo)
        cfg2 = json.loads(json.dumps(cfg))
        cfg2["drift_watch"]["items"] = [
            {"key": "ports.departure", "targets": ["a.py"]},
            {"key": "crew.order", "targets": ["b.py"]},
        ]
        cfg_path = os.path.join(tmp, "ship-config.json")
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(cfg2, f, ensure_ascii=False, indent=2)
        # 正例：两个文件都从配置取值、无字面量
        with open(os.path.join(repo, "a.py"), "w", encoding="utf-8") as f:
            f.write("import ship_config\nP = ship_config.load()['ports']['departure']['value']\n")
        with open(os.path.join(repo, "b.py"), "w", encoding="utf-8") as f:
            f.write("import ship_config\nO = ship_config.load()['crew']['order']\n")
        errs, _ = check(cfg2, root=repo, cfg_path=cfg_path)
        if errs:
            print("❌ 正例（已接线、无字面量）被判红：%s" % errs)
            rc = 1
        else:
            print("✅ 正例（已接线、无字面量）→ 绿")
        # 反例1：未接线（没 import ship_config）
        with open(os.path.join(repo, "a.py"), "w", encoding="utf-8") as f:
            f.write("P = 'hardcoded'\n")
        errs, _ = check(cfg2, root=repo, cfg_path=cfg_path)
        if any("未接线" in e for e in errs):
            print("✅ 反例1（未接线）→ 红灯（拦住『改表不联动』）")
        else:
            print("❌ 反例1 未被拦住")
            rc = 1
        # 反例2：接线了但仍写死字面量
        with open(os.path.join(repo, "a.py"), "w", encoding="utf-8") as f:
            f.write("import ship_config\nP = '{{装货港}}'\n")
        errs, _ = check(cfg2, root=repo, cfg_path=cfg_path)
        if any("残留硬编码" in e for e in errs):
            print("✅ 反例2（接线但残留硬编码）→ 红灯")
        else:
            print("❌ 反例2 未被拦住")
            rc = 1
        # 吃水联动：重载/空载自动继承，当次覆盖只影响当次
        loaded = resolve_drafts("auto", cargo="1450", cfg=cfg2)
        ballast = resolve_drafts("auto", cargo="", cfg=cfg2)
        custom = resolve_drafts("loaded", cfg=cfg2, overrides={"from_fore": "3.9"})
        if loaded["from_fore"] == _dig(cfg2, "drafts.loaded.from_fore") and ballast["from_fore"] == _dig(cfg2, "drafts.ballast.from_fore") and custom["from_fore"] == "3.9":
            print("✅ 正例（重载/空载自动继承＋当次覆盖）→ 绿")
        else:
            print("❌ 吃水继承或覆盖失败")
            rc = 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("SHIP_CONFIG SELFTEST %s" % ("PASS" if rc == 0 else "FAIL"))
    return rc


# ────────────────────────── main ──────────────────────────
def main(argv=None):
    ap = argparse.ArgumentParser(description="{{船名}} 船况配置表联动器")
    ap.add_argument("cmd", nargs="?", default="show",
                    help="show | set-draft | card | check | gen-voyage | selftest")
    ap.add_argument("--cfg", help="指定配置表路径（默认内置真相源）")
    ap.add_argument("--no", help="航次号（gen-voyage 用）")
    ap.add_argument("--direction", help="out | back（gen-voyage 用）")
    ap.add_argument("--cargo", help="货载描述（gen-voyage 用）")
    ap.add_argument("--tonnage", help="载重吨（gen-voyage 用）")
    ap.add_argument("--pre-departure", help="预离时间（gen-voyage 用）")
    ap.add_argument("--arrive", help="预抵时间（gen-voyage 用）")
    ap.add_argument("--meeting-end", help="会议结束时间（gen-voyage 用）")
    ap.add_argument("--out", help="输出文件名（默认 <航次号>.json；示例可用 _example_from_config.json）")
    ap.add_argument("--draft-mode", choices=("auto", "loaded", "ballast"), help="吃水模式；默认按有货/无货自动")
    ap.add_argument("--from-fore", help="当次离港艏吃水覆盖（米）")
    ap.add_argument("--from-aft", help="当次离港艉吃水覆盖（米）")
    ap.add_argument("--to-fore", help="当次目的港艏吃水覆盖（米）")
    ap.add_argument("--to-aft", help="当次目的港艉吃水覆盖（米）")
    ap.add_argument("--mode", choices=("loaded", "ballast"), help="set-draft：重载/空载")
    args = ap.parse_args(argv)
    cfg = load(args.cfg)
    if args.cmd == "show":
        return cmd_show(cfg, args)
    if args.cmd == "set-draft":
        if not args.mode:
            print("set-draft 必须给 --mode loaded|ballast")
            return 2
        return cmd_set_draft(cfg, args)
    if args.cmd == "card":
        return cmd_card(cfg, args)
    if args.cmd == "check":
        return cmd_check(cfg, args)
    if args.cmd == "gen-voyage":
        return cmd_gen_voyage(cfg, args)
    if args.cmd == "selftest":
        return cmd_selftest(cfg, args)
    print("未知命令：%s（可用：show / set-draft / card / check / gen-voyage / selftest）" % args.cmd)
    return 2


if __name__ == "__main__":
    sys.exit(main())
