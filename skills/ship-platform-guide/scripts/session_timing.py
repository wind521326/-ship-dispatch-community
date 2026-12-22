#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会话真实耗时与登录次数取证脚本（2026-12-21 立）

用途（解决复盘耗时失真、登录次数漏报）：
  1. 耗时一律以会话 jsonl 的原始 timestamp 为准，覆盖压缩前后全部时段；
  2. 登录往返次数、失败重刷次数、每账号各登几次，逐次列时刻与验证码算式。

用法：
  python3 session_timing.py --since "2026-12-21 17:35:54" [--json]
  python3 session_timing.py --since "2026-12-21 17:35:54" --end "2026-12-21 18:20:00"

说明：
  * --since 支持 "YYYY-MM-DD HH:MM:SS" 或 "HH:MM:SS"（当天）。
  * 压缩点由 conversation_history_summary 用户消息标记，会在输出里单独标出，
    避免只报压缩后片段（227 去程复盘就栽在这）。
"""
import argparse
import datetime
import json
import os
import re
import sys

DEFAULT_JOURNAL = "/root/.codebuddy/projects/workspace/{{人员id}}.jsonl"


def parse_when(text, today):
    if not text:
        return None
    text = text.strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%H:%M:%S", "%m-%d %H:%M:%S"):
        try:
            dt = datetime.datetime.strptime(text, fmt)
            if fmt == "%H:%M:%S":
                dt = dt.replace(year=today.year, month=today.month, day=today.day)
            elif fmt == "%m-%d %H:%M:%S":
                dt = dt.replace(year=today.year)
            return dt.timestamp() * 1000
        except ValueError:
            continue
    return None


def user_text(obj):
    content = obj.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(x.get("text", "") for x in content if isinstance(x, dict))
    return ""


def assistant_text(obj):
    content = obj.get("content")
    if isinstance(content, list):
        return " ".join(
            x.get("text", "")
            for x in content
            if isinstance(x, dict) and x.get("type") == "output_text"
        )
    if isinstance(content, str):
        return content
    return ""


def load_records(journal):
    records = []
    if not os.path.exists(journal):
        return records
    with open(journal, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return records


def analyze(records, since, end):
    logins = []
    compactions = []
    milestones = []
    in_range = lambda t: since <= t and (end is None or t <= end)

    for obj in records:
        ts = obj.get("timestamp")
        if not isinstance(ts, int):
            continue
        if obj.get("type") == "message" and obj.get("role") == "user":
            text = user_text(obj)
            if "conversation_history_summary" in text:
                compactions.append(ts)
            continue
        if not in_range(ts):
            continue
        if obj.get("type") == "message" and obj.get("role") == "assistant":
            text = assistant_text(obj).strip()
            if not text:
                continue
            flat = text.replace("\n", " ")
            # 只认明确的"读验证码算式"行：以"验证码"开头且带算式，或以"读 "开头
            is_read = False
            calc = ""
            hit = re.search(r"([0-9]{1,2})\s*\+\s*([0-9]{1,2})", flat)
            if hit:
                calc = hit.group(1) + "+" + hit.group(2)
                if re.match(r"^验证码", flat) or "读验证码" in flat or re.search(r"验证码\s*\*\*", flat):
                    is_read = True
            if "登录成功" in flat:
                account = ""
                head = flat[:120]
                # 逐个找名字后紧跟 token，取"名字出现位置最靠后且其后有 token"者；
                # "三账号登录成功：甲 X、 Y、丙 Z"这类汇总句按出现顺序配对。
                pairs = []
                for name in ("{{船长}}", "{{大副}}", "{{轮机长}}"):
                    for m in re.finditer(name, head):
                        pairs.append((m.start(), name))
                pairs.sort()
                tokens = list(re.finditer(r"([0-9a-f]{8})", head))
                if pairs:
                    account = pairs[0][1]
                    if len(pairs) > 1 and len(tokens) >= len(pairs):
                        # 汇总句：按出现顺序与 token 一一配对，取该行对应的账号
                        idx = min(len(pairs) - 1, len(tokens) - 1)
                        account = pairs[idx][1]
                token = re.search(r"token\s*`?([0-9a-f]{8})", flat)
                logins.append(
                    {
                        "ts": ts,
                        "kind": "success",
                        "account": account,
                        "token": token.group(1) if token else "",
                    }
                )
            elif "登录失败" in flat or "验证码错" in flat or "验证码已过期" in flat:
                logins.append({"ts": ts, "kind": "fail", "account": "", "token": ""})
            elif is_read:
                logins.append({"ts": ts, "kind": "read", "account": "", "token": "", "calc": calc})
            if not flat.startswith("MSG:"):
                milestones.append({"ts": ts, "text": flat[:120]})
            continue
        if obj.get("type") == "function_call":
            args = obj.get("arguments") or ""
            if not isinstance(args, str):
                args = json.dumps(args, ensure_ascii=False)
            for key in (
                "read_weather.py",
                "make_cfg.py",
                "make_hczl.py",
                "run_oneshot.py",
                "oneshot_hczl",
                "run_selfcheck",
                "make_scfg",
                "rotate_meeting",
                "timeline.py",
                "points.py",
            ):
                if key in args:
                    milestones.append({"ts": ts, "text": "CALL " + key})
                    break

    return logins, compactions, milestones


def fmt(ms):
    return datetime.datetime.fromtimestamp(ms / 1000).strftime("%H:%M:%S")


def main():
    parser = argparse.ArgumentParser(description="会话真实耗时与登录次数取证")
    parser.add_argument("--since", required=True, help="起始时刻，如 '2026-12-21 17:35:54'")
    parser.add_argument("--end", default=None, help="结束时刻，缺省为现在")
    parser.add_argument("--journal", default=DEFAULT_JOURNAL, help="会话 jsonl 路径")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args()

    now = datetime.datetime.now()
    since = parse_when(args.since, now)
    end = parse_when(args.end, now) if args.end else None
    if since is None:
        print("无法解析 --since：%s" % args.since, file=sys.stderr)
        return 2

    records = load_records(args.journal)
    logins, compactions, milestones = analyze(records, since, end)

    success = [x for x in logins if x["kind"] == "success"]
    fails = [x for x in logins if x["kind"] == "fail"]
    reads = [x for x in logins if x["kind"] == "read"]
    per_account = {}
    for item in success:
        per_account[item["account"]] = per_account.get(item["account"], 0) + 1
    round_trips = len(reads)  # 每次读验证码＝一次登录往返

    last_ts = since
    for item in logins + milestones:
        if item["ts"] > last_ts:
            last_ts = item["ts"]
    if end is None and records:
        last_ts = max(last_ts, max((r.get("timestamp", 0) for r in records if isinstance(r.get("timestamp"), int)), default=last_ts))

    elapsed = int((last_ts - since) / 1000)
    hhmmss = "%02d:%02d:%02d" % (elapsed // 3600, (elapsed % 3600) // 60, elapsed % 60)
    comp_in = [c for c in compactions if since <= c <= (end or last_ts)]

    payload = {
        "since": fmt(since),
        "end": fmt(last_ts),
        "elapsed": hhmmss,
        "elapsed_seconds": elapsed,
        "login_round_trips": round_trips,
        "login_failures": len(fails),
        "per_account": per_account,
        "compactions_in_range": [fmt(c) for c in comp_in],
        "logins": [
            {
                "time": fmt(x["ts"]),
                "kind": x["kind"],
                "account": x.get("account", ""),
                "token": x.get("token", ""),
                "calc": x.get("calc", ""),
            }
            for x in logins
        ],
    }

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=1))
        return 0

    print("起点 %s → 终点 %s   实算 %s" % (payload["since"], payload["end"], payload["elapsed"]))
    if comp_in:
        print("压缩点（本段内发生，复盘必须覆盖其前后）：%s" % "、".join(payload["compactions_in_range"]))
    print("登录往返 %d 次（其中失败 %d 次）；分账号：%s"
          % (round_trips, len(fails), "、".join("%s×%d" % (k, v) for k, v in sorted(per_account.items()))))
    print("--- 逐次登录明细 ---")
    for item in payload["logins"]:
        extra = []
        if item["account"]:
            extra.append(item["account"])
        if item["token"]:
            extra.append("token " + item["token"])
        if item["calc"]:
            extra.append("算式 " + item["calc"])
        print("%s  %-7s %s" % (item["time"], item["kind"], " ".join(extra)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
