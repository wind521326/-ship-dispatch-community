#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
参数规则加载器（第19条"单点修改"架构核心）：
  量化/枚举/授权类规则的唯一真相源 = 同目录 rules-source.json。
  闸门脚本(review_guard/dispatch_guard)一律经本加载器读参数，
  改参数只改 rules-source.json 一处，闸门口径自动联动——不再多处手改。
  读不到真相源时回退到内置默认值，保证脚本拷到别处仍能独立自检。
"""
import json, os

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.join(_HERE, "rules-source.json")

# 回退默认值（与 rules-source.json 保持一致；仅真相源缺失时用）
_DEFAULTS = {
    "time_limits_minutes": {"航次计划": 8, "开航前自查": 5, "航次会议": 3},
    "three_docs_format": {
        "voyage_no_in_title": True, "voyage_no_prefix_each_task_line": True,
        "bold_voyage_no": True, "bold_all_datetime": True,
        "meeting_time_fields": ["会议结束jlsj", "确认栏chj_optime_2"],
        "plan_time_field": "预计离泊时间",
        "selfcheck_field": "不适勾选N项(真读checked且value=3)",
        "title_format": "【复盘行动 · <任务名>·航次<号>】",
    },
    "voyage_plan_delegate": {
        "船长确认": {"mode": "auto_delegate", "need_ask": False, "date_rule": "同岸基审核日期(zdy_rq_003)", "opinion": "已确认", "order": "按航次号升序(如223→223B→224→224B)"},
        "参与人确认": {"mode": "auto_delegate", "need_ask": False, "accounts": ["{{船长}}", "{{大副}}"], "order": "按航次号升序", "timing": "仅巡查时点，办单过程中不点"},
        "船长审批": {"mode": "ask_then_delegate", "need_ask": True, "report_before_ask": ["航次号", "该航次预离时间"], "date_rule": "同预计离泊时间的日期"},
    },
    "upload_rhythm_days": 7,
    "upload_policy": {"to_library": ["脱敏包", "跨平台通用包"], "local_only": ["实名规则包", "一键接手包(含明文口令)"]},
}

def load():
    try:
        with open(_SRC, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else dict(_DEFAULTS)
    except Exception:
        return dict(_DEFAULTS)

def source_ok():
    return os.path.isfile(_SRC)

def time_limits():
    return load().get("time_limits_minutes", _DEFAULTS["time_limits_minutes"])

def three_docs_format():
    return load().get("three_docs_format", _DEFAULTS["three_docs_format"])

def delegate():
    return load().get("voyage_plan_delegate", _DEFAULTS["voyage_plan_delegate"])

def upload():
    return load().get("upload_rhythm_days", _DEFAULTS["upload_rhythm_days"]), load().get("upload_policy", _DEFAULTS["upload_policy"])

if __name__ == "__main__":
    print(json.dumps(load(), ensure_ascii=False, indent=2))
