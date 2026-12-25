#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
现行参数卡生成器 + 漂移检查（第19条"单点修改"配套）：
  - card  : 从 rules-source.json 生成 references/current-rules-card.md（人一眼可核的现行参数）。
  - check : 检查各叙述文件是否残留与真相源冲突的旧口径（如会议仍写 5′）——漂移即红灯，
            提示"改参数请只改 rules-source.json，叙述口径由本卡为准"。
  闸门(review_guard/dispatch_guard)已改为从 rules_loader 读真相源，故参数卡是"给人看的镜像"，
  不是第二真相源；漂移检查只是防止叙述文字误导人，不影响闸门实际执行口径。
"""
import os, sys
import rules_loader

TRUTH = "/workspace/{{船名}}规则包"
CARD = os.path.join(TRUTH, "skills/ship-platform-guide/references/current-rules-card.md")

# 叙述文件里"禁止残留"的旧口径：出现即视为漂移（沿革说明形如"由5收紧到3"不算，故匹配更具体的旧句式）
DRIFT_RULES = [
    # (文件相对路径, 旧口径正则, 说明)
    ("00-规则总纲.md", r"航次会议\s*5\s*分钟.{0,6}开航前自查\s*5\s*分钟|计划\s*8[′′].{0,4}会议\s*5[′′]|会议\s*5[′′].{0,4}自查\s*5[′′]", "耗时阈值旧值(会议5′)"),
    ("skills/ship-pre-voyage-meeting/SKILL.md", r"耗时\s*>?\s*5\s*分钟|超过\s*5\s*分钟", "会议SKILL旧阈值(5′)"),
]

def gen_card():
    d = rules_loader.load()
    tl = d.get("time_limits_minutes", {})
    fmt = d.get("three_docs_format", {})
    dg = d.get("voyage_plan_delegate", {})
    days, pol = rules_loader.upload()
    lines = [
        "# 现行参数卡（由 rules-source.json 自动生成，勿手改）",
        "",
        "> 唯一真相源：`skills/ship-platform-guide/scripts/rules-source.json`。改参数只改该文件 + 跑 `sync_rules.sh`，本卡与闸门口径自动联动。",
        "",
        "## 单条任务耗时阈值（超时强制深挖+整改）",
        "",
        f"- 航次计划：**{tl.get('航次计划')} 分钟**",
        f"- 开航前自查：**{tl.get('开航前自查')} 分钟**",
        f"- 航次会议：**{tl.get('航次会议')} 分钟**",
        "",
        "## 复盘文末三单全景格式",
        "",
        f"- 标题格式：`{fmt.get('title_format')}`",
        f"- 航次号写在标题：{'是' if fmt.get('voyage_no_in_title') else '否'}；写在每条任务行前：{'是' if fmt.get('voyage_no_prefix_each_task_line') else '否'}",
        f"- 航次号加粗：{'是' if fmt.get('bold_voyage_no') else '否'}；日期时间加粗：{'是' if fmt.get('bold_all_datetime') else '否'}",
        f"- 航次会议两时间：{', '.join(fmt.get('meeting_time_fields', []))}；航次计划：{fmt.get('plan_time_field')}；自查：{fmt.get('selfcheck_field')}",
        "",
        "## 航次计划三按钮授权",
        "",
    ]
    for k in ("船长确认", "参与人确认", "船长审批"):
        v = dg.get(k, {})
        lines.append(f"- {k}：mode={v.get('mode')}，需询问={v.get('need_ask')}，日期={v.get('date_rule')}，顺序={v.get('order', '—')}")
        if v.get("timing"):
            lines.append(f"    - 时机：{v['timing']}")
        if v.get("report_before_ask"):
            lines.append(f"    - 询问前先报：{', '.join(v['report_before_ask'])}")
    pp = d.get("points_priority", {})
    if pp:
        lines += ["", "## 积分使用优先顺位（机器参数 points_priority）", "",
                  f"- 主原则：{pp.get('rule')}",
                  f"- Loomy 内部顺序：{' → '.join(pp.get('loomy_internal_order', []))}",
                  f"- 首选模型：{', '.join(pp.get('preferred_models', []))}",
                  f"- Loomy 不可用时补位：{' → '.join(pp.get('fallback_order_when_loomy_unusable', []))}",
                  f"- 平台边界：{pp.get('platform_boundary')}",
                  f"- 沙箱桌面版通道：{pp.get('sandbox_desktop_route', {}).get('why', '')}", ""]
    lines += ["", "## 上传节奏", "", f"- 每 **{days} 日**上传一次；入库：{', '.join(pol.get('to_library', []))}；仅本地：{', '.join(pol.get('local_only', []))}", ""]
    os.makedirs(os.path.dirname(CARD), exist_ok=True)
    with open(CARD, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"已生成现行参数卡：{CARD}")

def check_drift():
    import re
    drifts = []
    if not rules_loader.source_ok():
        print("⚠️  rules-source.json 缺失，闸门走内置默认参数")
        return 0
    for rel, pat, desc in DRIFT_RULES:
        p = os.path.join(TRUTH, rel)
        if not os.path.isfile(p):
            continue
        txt = open(p, encoding="utf-8").read()
        for m in re.finditer(pat, txt):
            # 沿革说明（含"收紧/改为/覆盖/旧口径"）豁免
            ctx = txt[max(0, m.start()-40):m.end()+40]
            if any(w in ctx for w in ("收紧", "改为", "覆盖", "旧口径", "由 5", "由5")):
                continue
            drifts.append(f"  ⚠️  {rel}: 疑似旧口径「{desc}」→ {m.group(0)}")
    if drifts:
        print("检测到叙述漂移（闸门执行不受影响，但请据现行参数卡订正叙述）：")
        for d in drifts:
            print(d)
    else:
        print("叙述与真相源无漂移。")
    return 0  # 漂移只告警不失败，闸门执行以 rules-source.json 为准

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "card"
    if mode == "card":
        gen_card()
    elif mode == "check":
        check_drift()
    elif mode == "all":
        gen_card()
        check_drift()
    else:
        print("用法: gen_rules.py [card|check|all]")
