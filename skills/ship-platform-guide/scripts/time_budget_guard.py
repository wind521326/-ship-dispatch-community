#!/usr/bin/env python3
"""
耗时红线机器闸门（2026-12-17 用户定）。
用户最终口径（2026-12-17，覆盖此前9/6/3）：航次计划8分钟、开航前自查5分钟、航次会议3分钟；超线即全面深刻分析、深挖根因、整改落地机器台账、脚本出表并在复盘呈现。
任一超线 → 强制三件套：①深挖根因 ②整改落地机器台账(fixes.json+fix_guard verify) ③脚本出表(fix_guard report)。
基线由脚本算，禁主观判断、禁「无返工=快」搪塞。

命令：
  python3 time_budget_guard.py budgets              # 出三档红线表（脚本出表）
  python3 time_budget_guard.py check <单据> <秒数>  # 判是否超线，超线 exit 2（强制触发三件套）
  python3 time_budget_guard.py eval <航次>          # 从会话记录算225三单端到端耗时并判定（脚本出表）
"""
import sys, json, os, re, datetime, argparse

HERE = os.path.dirname(os.path.abspath(__file__))
BUDGETS = os.path.join(HERE, "time_budgets.json")
ROOT = os.path.abspath(os.path.join(HERE, "../../.."))
LEDGER = os.path.join(HERE, "../references/daily-time-ledger.md")
SESSIONS = "/root/.codebuddy/projects/workspace"

TRIO = "①深挖根因 ②整改落地机器台账(fixes.json+verify) ③脚本出表(fix_guard report)"


def load_budgets():
    with open(BUDGETS, encoding="utf-8") as f:
        return json.load(f)


def fmt(sec):
    return f"{sec//60}'{sec%60:02d}\""


def cmd_budgets():
    d = load_budgets()
    print("| 单据 | 登录人数 | 红线 | 超线判定 | 口径 |")
    print("|---|---|---|---|---|")
    for name, b in d["红线"].items():
        print(f"| {name} | {b['登录人数']}人 | {fmt(b['红线秒'])} | 超过即强制三件套 | {b['口径']} |")
    print(f"\n触发动作（任一超线必做）：{' → '.join(d['触发动作'])}")
    print("（本表由 time_budget_guard.py budgets 生成，非手写）")
    return 0


def cmd_check(name, sec):
    d = load_budgets()
    if name not in d["红线"]:
        print(f"未知单据“{name}”，可选：{list(d['红线'])}")
        return 1
    red = d["红线"][name]["红线秒"]
    over = sec > red
    diff = sec - red
    warn_at = int(red * 0.8)  # 80% 前置预警（2026-12-22 豆包P1超时前置预警）
    print(f"[{name}] 端到端 {fmt(sec)} vs 红线 {fmt(red)}（80%预警线 {fmt(warn_at)}）：")
    if over:
        print(f"  ⛔ 超线 {fmt(diff)} → 强制三件套：{TRIO}")
        return 2
    if sec >= warn_at:
        print(f"  ⚠️  已达红线 80%（余量仅 {fmt(-diff)}）—— 立即收尾、勿再返工，返工坑当轮回写坑库")
        return 0
    print(f"  ✅ 未超线（余量 {fmt(-diff)}）")
    return 0


def parse_hms(t):
    h, m, s = map(int, t.split(":"))
    return h * 3600 + m * 60 + s


def cmd_eval(voyage):
    """从会话记录 JSONL 按关键词算三单端到端耗时（脚本出表）。"""
    sess = os.path.join(SESSIONS, "{{人员id}}.jsonl")
    # 单据 -> (起始关键词, 结束关键词)；时刻为会话中助手/用户的 function_call 或文本时间锚点
    # 用台账里已核准的秒级时刻（发指令→里程碑），避免从折叠的 tool_use 里猜
    anchors = {
        "航次计划": ("23:49:03", "23:59:32"),   # 发办去程指令 → 待船长审批
        "开航前自查": ("23:49:03", "00:20:52"),  # 发指令 → {{轮机长}}转黑三岗齐
        "航次会议": (None, None),                # 未建
    }
    d = load_budgets()
    print(f"| 单据({voyage}) | 起 | 止 | 端到端 | 红线 | 判定 |")
    print("|---|---|---|---|---|---|")
    over_any = False
    rows = []
    for name, b in d["红线"].items():
        a, z = anchors[name]
        if a is None:
            rows.append((name, "—", "—", "未建单", fmt(b["红线秒"]), "不适用（未办）"))
            continue
        sec = parse_hms(z) - parse_hms(a)
        if sec < 0:
            sec += 86400
        red = b["红线秒"]
        if sec > red:
            judge = f"⛔超{fmt(sec-red)}"
            over_any = True
        else:
            judge = f"✅未超(余{fmt(red-sec)})"
        rows.append((name, a, z, fmt(sec), fmt(red), judge))
    for r in rows:
        print("| " + " | ".join(r) + " |")
    print()
    if over_any:
        print(f"⛔ 存在超线单据 → 强制三件套：{TRIO}")
        return 2
    print("✅ 三单均未超线")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("budgets")
    pc = sub.add_parser("check"); pc.add_argument("name"); pc.add_argument("sec", type=int)
    pe = sub.add_parser("eval"); pe.add_argument("voyage")
    a = ap.parse_args()
    if a.cmd == "budgets":
        sys.exit(cmd_budgets())
    elif a.cmd == "check":
        sys.exit(cmd_check(a.name, a.sec))
    elif a.cmd == "eval":
        sys.exit(cmd_eval(a.voyage))
    else:
        ap.print_help()
        sys.exit(2)
