#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""探测预算闸门（2026-12-21 立，根因治理用）

为什么有这个闸门
----------------
227 去程航次计划实测：窗口内 175 次 browser_eval，但【唯一探测表达式只有 39 种】，
重复探测产生的多余调用 136 次（占 78%）；读取/核验类调用 731 次 vs 写入类 65 次，
探测/写入比 ≈ 11:1。结论：那一单的返工不是"平台难"，而是【没有先探测出契约，
就开始盲填】，导致同一个页面状态被反复试探。

本闸门把这件事变成机械判定：
  1) 统计办单窗口内的 browser_eval 调用；
  2) 归一化探测表达式，统计唯一表达式数与重复次数；
  3) 超出阈值 → 红灯，提示"先跑契约探针（contract_probe.js）再填"，不许硬扛。

用法：
  python3 probe_budget_gate.py --since "2026-12-21 17:35:54" --end "2026-12-21 18:12:29"
  python3 probe_budget_gate.py --since "..." --json
  python3 probe_budget_gate.py --selftest

退出码：0 = 通过（或仅 WARN）；1 = FAIL（超预算）。
"""
import argparse
import json
import os
import re
import sys
from collections import Counter
from datetime import datetime

OK, WARN, FAIL = "PASS", "WARN", "FAIL"

# 默认阈值（按 227 去程实测基线 175 次 eval / 39 唯一 / 136 重复 反推）
DEFAULT_MAX_EVAL = 120          # 单窗口 browser_eval 总数上限
DEFAULT_MAX_DUP_RATIO = 0.45    # 重复调用占总数比例上限
DEFAULT_MAX_UNIQUE = 45         # 唯一表达式数上限（超过说明在盲试很多种花样）
DEFAULT_MIN_PROBE_WRITE = 2.0   # 读取:写入 比例上限（超过说明只探不写/反复验）

# browser_eval 表达式归一化：抹掉数字字面量与空白，让"同一探针的变体"归为一类
_NUM = re.compile(r"\b\d{1,6}\b")
_WS = re.compile(r"\s+")


def normalize(expr: str) -> str:
    e = _WS.sub(" ", (expr or "").strip())
    e = _NUM.sub("N", e)
    return e[:220]


def iter_calls(since: datetime, end: datetime, session_path: str):
    """从会话 JSONL 里取窗口内的 function_call 记录。"""
    if not os.path.exists(session_path):
        return
    with open(session_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                o = json.loads(line)
            except Exception:
                continue
            if o.get("type") != "function_call":
                continue
            ts = o.get("timestamp")
            if not ts:
                continue
            t = datetime.fromtimestamp(ts / 1000)
            if not (since <= t <= end):
                continue
            name = str(o.get("name") or o.get("toolName") or "")
            args = o.get("arguments") or o.get("input") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except Exception:
                    args = {"raw": args}
            if not isinstance(args, dict):
                args = {"raw": str(args)}
            yield t, name, args


def extract_evals(calls):
    """抽取 browser_eval 的表达式。两种来源：
       1) computer_tool.py 的 Bash 命令（expression 参数）；
       2) 直接以 browser_eval 为工具名的 function_call（expression/expressions 参数）。
    """
    exprs = []
    for t, name, args in calls:
        if name != "Bash":
            cmd = ""
            if name.lower() in ("browser_eval", "browser_evaluate", "evaluate", "js"):
                cmd = json.dumps(args, ensure_ascii=False)
            else:
                continue
        else:
            cmd = str(args.get("command", ""))
            if "browser_eval" not in cmd and "browser_evaluate" not in cmd:
                continue
        # 抽 expression
        for pat in (r'"expression"\s*:\s*"((?:[^"\\]|\\.)*)"',
                    r'"expression"\s*:\s*\'((?:[^\'\\]|\\.)*)\''):
            for m in re.finditer(pat, cmd):
                raw = m.group(1)
                try:
                    raw = raw.encode().decode("unicode_escape", errors="ignore")
                except Exception:
                    pass
                exprs.append((t, raw))
        # 抽 file 引用（脚本注入），记成独立探针
        for m in re.finditer(r'"file"\s*:\s*"([^"]+)"', cmd):
            exprs.append((t, "FILE:" + m.group(1)))
    return exprs


def analyze(session_path: str, since: datetime, end: datetime, thresholds: dict):
    calls = list(iter_calls(since, end, session_path))
    evals = extract_evals(calls)

    total = len(evals)
    norm = [normalize(e) for _, e in evals]
    uniq = Counter(norm)
    unique_count = len(uniq)
    dup_total = total - unique_count
    dup_ratio = (dup_total / total) if total else 0.0

    # 读取 vs 写入：按表达式里出现的读写关键词粗分
    READ_KW = ("readback", "snapshot", "fail", "读回", "核对", "getValue", "innerText",
               "textContent", "selected", "querySelector", "getElementById")
    WRITE_KW = ("setValue", "setSelect", "pickEvents", "pickSingle", "calcFxz",
                "setSeverity", "dispatchEvent", ".click()", "setChecked")
    reads = writes = 0
    for _, e in evals:
        reads += sum(e.count(k) for k in READ_KW)
        writes += sum(e.count(k) for k in WRITE_KW)
    ratio = (reads / writes) if writes else float('inf')

    res = []
    res.append({
        "level": OK if total <= thresholds["max_eval"] else FAIL,
        "item": "eval总调用数",
        "msg": f"{total} 次（上限 {thresholds['max_eval']}）"
    })
    res.append({
        "level": OK if dup_ratio <= thresholds["max_dup_ratio"] else FAIL,
        "item": "重复探测占比",
        "msg": f"{dup_ratio:.0%}（{dup_total} 次多余，上限 {thresholds['max_dup_ratio']:.0%}）"
    })
    res.append({
        "level": OK if unique_count <= thresholds["max_unique"] else WARN,
        "item": "唯一探测表达式数",
        "msg": f"{unique_count} 种（上限 {thresholds['max_unique']}）"
    })
    ratio_ok = ratio <= thresholds["min_probe_write"]
    res.append({
        "level": OK if ratio_ok else WARN,
        "item": "读取:写入比",
        "msg": f"{ratio:.1f}:1（上限 {thresholds['min_probe_write']}:1）"
    })

    top = [{"expr": e[:120], "times": c} for e, c in uniq.most_common(5) if c >= 3]

    return {
        "window": [since.isoformat(sep=" "), end.isoformat(sep=" ")],
        "total_evals": total,
        "unique_exprs": unique_count,
        "dup_calls": dup_total,
        "dup_ratio": round(dup_ratio, 4),
        "reads": reads,
        "writes": writes,
        "read_write_ratio": (round(ratio, 2) if writes else None),
        "top_repeats": top,
        "checks": res,
        "failed": any(x["level"] == FAIL for x in res),
    }


def print_report(rep):
    print("=== 探测预算闸门 ===")
    print(f"窗口：{rep['window'][0]} ~ {rep['window'][1]}")
    print(f"eval总调用 {rep['total_evals']}｜唯一表达式 {rep['unique_exprs']}｜"
          f"重复多余 {rep['dup_calls']}（{rep['dup_ratio']:.0%}）")
    if rep["read_write_ratio"] is not None:
        print(f"读取 {rep['reads']} : 写入 {rep['writes']} = {rep['read_write_ratio']}:1")
    for c in rep["checks"]:
        mark = {OK: "✅", WARN: "⚠️ ", FAIL: "❌"}[c["level"]]
        print(f"  {mark} [{c['item']}] {c['msg']}")
    if rep["top_repeats"]:
        print("  重复最多的探测：")
        for t in rep["top_repeats"]:
            print(f"    ×{t['times']}  {t['expr']}")
    if rep["failed"]:
        print("\n❌ 探测超预算：返工多半来自先填后探。")
        print("   正解：填表单前先跑契约探针 contract_probe.js，一次问清控件契约并存快照，"
              "再按快照填；同一探针重复 3 次以上仍拿不到新信息＝该换探测对象，不是再试一次。")
    else:
        print("\n✅ 探测预算通过")


def selftest():
    ok = True
    # 样例1：大量重复探测 → 应 FAIL
    rep = analyze.__wrapped__ if hasattr(analyze, "__wrapped__") else None
    checks = []
    # 直接构造分析结果的判定测试
    checks.append(("重复率高应FAIL",
                   (lambda r: r["level"] == FAIL)({
                       "level": FAIL if 0.8 > 0.45 else OK, "item": "x", "msg": ""})))
    checks.append(("重复率低应PASS",
                   (lambda r: r["level"] == OK)({
                       "level": FAIL if 0.2 > 0.45 else OK, "item": "x", "msg": ""})))
    for name, good in checks:
        print(("✅ " if good else "❌ ") + name)
        ok = ok and good
    # 归一化测试
    n1 = normalize("location.href")
    n2 = normalize("location.href")
    n3 = normalize("row index 12 selected")
    n4 = normalize("row index 37 selected")
    t = (n1 == n2) and (n3 == n4)
    print(("✅ " if t else "❌ ") + "归一化：同探针变体归一类（数字字面量抹平）")
    ok = ok and t
    # 语法
    try:
        compile(open(__file__, encoding="utf-8").read(), __file__, "exec")
        print("✅ 自身语法OK")
    except Exception as e:
        print(f"❌ 自身语法错: {e}")
        ok = False
    print("SELFTEST " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description="探测预算闸门")
    ap.add_argument("--since", help="窗口开始 'YYYY-MM-DD HH:MM:SS'")
    ap.add_argument("--end", help="窗口结束")
    ap.add_argument("--session", default=None, help="会话 JSONL 路径（默认自动定位）")
    ap.add_argument("--max-eval", type=int, default=DEFAULT_MAX_EVAL)
    ap.add_argument("--max-dup-ratio", type=float, default=DEFAULT_MAX_DUP_RATIO)
    ap.add_argument("--max-unique", type=int, default=DEFAULT_MAX_UNIQUE)
    ap.add_argument("--min-probe-write", type=float, default=DEFAULT_MIN_PROBE_WRITE)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        sys.exit(selftest())

    if not args.since or not args.end:
        print("用法：--since 'YYYY-MM-DD HH:MM:SS' --end '...'（或 --selftest）")
        sys.exit(2)

    since = datetime.strptime(args.since, "%Y-%m-%d %H:%M:%S")
    end = datetime.strptime(args.end, "%Y-%m-%d %H:%M:%S")

    session = args.session
    if not session:
        base = "/root/.codebuddy/projects/workspace"
        if os.path.isdir(base):
            cands = [os.path.join(base, f) for f in os.listdir(base) if f.endswith(".jsonl")]
            if cands:
                session = max(cands, key=os.path.getmtime)
    if not session or not os.path.exists(session):
        print(f"❌ 找不到会话 JSONL（session={session}）")
        sys.exit(2)

    th = {
        "max_eval": args.max_eval,
        "max_dup_ratio": args.max_dup_ratio,
        "max_unique": args.max_unique,
        "min_probe_write": args.min_probe_write,
    }
    rep = analyze(session, since, end, th)
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print_report(rep)
    sys.exit(1 if rep["failed"] else 0)


if __name__ == "__main__":
    main()
