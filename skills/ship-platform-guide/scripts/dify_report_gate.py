#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Dify 状态必报闸（2026-12-23 船长「你跑开工门，看到 dify 没有？怎么没见你提」后立）
断点：preflight_gate 第⑤步已打出 Dify 三态（READY/NEED_BUILD/NO_DOCKER）并写进留痕，
      但"向船长报一句 Dify 状态"靠自觉 —— 本轮 NO_DOCKER 全程没提，船长反问才发现。
判据：① 取当日最新 preflight 留痕里的 dify 态；
      ② 复盘稿必须出现「Dify 状态：<态>」字样，且态名与留痕一致；
      ③ 留痕缺 Dify 行 → 判"开工门没跑"，同样红。
用法：python3 dify_report_gate.py <复盘稿> [--log <preflight留痕>]
退出码：0 通过 / 1 红 / 2 用法错
"""
import glob
import os
import re
import sys

DRAFT = sys.argv[1] if len(sys.argv) > 1 else ""
if not DRAFT or not os.path.exists(DRAFT):
    print("[用法] python3 dify_report_gate.py <复盘稿.md> [--log <留痕.log>]")
    sys.exit(2)

_HERE = os.path.dirname(os.path.abspath(__file__))
_CANDS = [
    os.path.join(_HERE, "..", "references", "preflight-logs"),
    os.path.join(_HERE, "..", "..", "ship-platform-guide", "references", "preflight-logs"),
    os.path.join(_HERE, "..", "..", "changhui688-platform-guide", "references", "preflight-logs"),
]
LOGDIRS = [d for d in _CANDS if os.path.isdir(d)]
# 守卫式：自测用 DIFY_LOG_DIR 指临时留痕目录（含造好的 dify_ready_gate 态），
# 默认仍按真实 preflight-logs 最新一份判定，行为一字未变。
_ENVLOGDIR = os.environ.get("DIFY_LOG_DIR")
if _ENVLOGDIR and os.path.isdir(_ENVLOGDIR):
    LOGDIRS = [_ENVLOGDIR]
log = None
if "--log" in sys.argv:
    log = sys.argv[sys.argv.index("--log") + 1]
else:
    cands = []
    for d in LOGDIRS:
        cands += glob.glob(os.path.join(d, "*.log"))
    cands = sorted(cands, key=os.path.getmtime, reverse=True)
    log = cands[0] if cands else None

if not log or not os.path.exists(log):
    print("❌ 找不到开工门留痕——这轮没走 preflight_gate，按违规定账")
    sys.exit(1)

txt = open(log, encoding="utf-8", errors="replace").read()
m = re.search(r"dify_ready_gate[:：]\s*([A-Z_]+)", txt)
if not m:
    print("❌ 留痕里没有 dify_ready_gate 态——开工门第⑤步没跑或留痕被截")
    sys.exit(1)
state = m.group(1)

draft = open(DRAFT, encoding="utf-8", errors="replace").read()
md = re.search(r"Dify\s*状态[:：]\s*([A-Z_]+)", draft)
if not md:
    print("❌ 复盘稿缺『Dify 状态：%s』一句——开工门第⑤步的结论必须向船长报明，补一行再发" % state)
    sys.exit(1)
if md.group(1) != state:
    print("❌ 复盘稿写『%s』、留痕是『%s』——两处不一致，按留痕改" % (md.group(1), state))
    sys.exit(1)
print("✅ Dify 状态已报且与留痕一致：%s（留痕 %s）" % (state, os.path.basename(log)))
sys.exit(0)
