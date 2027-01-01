#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Dify 状态必报闸（2026-12-23 船长「你跑开工门，看到 dify 没有？怎么没见你提」后立）

断点：preflight_gate 第⑤步已打出 Dify 三态（READY/NEED_BUILD/NO_DOCKER）并写进留痕，
      但"向船长报一句 Dify 状态"靠自觉 —— 本轮 NO_DOCKER 全程没提，船长反问才发现。
判据：① 取**本轮**开工留痕里的 dify 态；
      ② 复盘稿必须出现「Dify 状态：<态>」字样，且态名与留痕一致；
      ③ 留痕缺 Dify 行 → 判"开工门没跑"，同样红。

★GF-49 同族修（2026-12-24 12:25–12:45 助手实测落地）：
  ① 原按 `os.path.getmtime` 倒序取"最新"留痕 —— clone 后所有文件 mtime 相同，
     排序退化为文件系统任意序 ⇒ 实测取到别的轮次留痕（本机 `20261224-113951---selftest.log`
     的 NEED_BUILD），拿"别轮留痕"判"别沙箱的稿"＝**假红**。改为按**文件名**倒序
     （留痕文件名自带 `YYYYMMDD-HHMMSS`），与 `review_wrapup_gate.sh`／`pre-push` 口径一致。
  ② 补**跨沙箱判定**：留痕与稿不同期（留痕早于稿，或出自别的沙箱）时，
     **只判"稿内是否报了 Dify 状态"，不判状态一致性**——一致性由本机跑开工门那轮自证。

用法：python3 dify_report_gate.py <复盘稿.md> [--log <留痕.log>]
      python3 dify_report_gate.py --selftest
退出码：0 通过 / 1 红 / 2 用法错
"""
import glob
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_CANDS = [
    os.path.join(_HERE, "..", "references", "preflight-logs"),
    os.path.join(_HERE, "..", "..", "ship-platform-guide", "references", "preflight-logs"),
    os.path.join(_HERE, "..", "..", "changhui688-platform-guide", "references", "preflight-logs"),
]


def _logdirs():
    """守卫式：自测用 DIFY_LOG_DIR 指临时留痕目录；默认仍按真实 preflight-logs 判定。"""
    env = os.environ.get("DIFY_LOG_DIR")
    if env and os.path.isdir(env):
        return [env]
    return [d for d in _CANDS if os.path.isdir(d)]


def _pick_log(explicit=None):
    if explicit:
        return explicit
    cands = []
    for d in _logdirs():
        cands += glob.glob(os.path.join(d, "*.log"))
    # ★2027-01-01 修：CH_GATE_SKIP 逃生留痕 skipped-gate.log 不是开工门留痕，
    #   但文件名 's' 排在 '2xxx…' 之后被当"最新"→ 反报"留痕里没有 dify_ready_gate 态"。
    cands = [c for c in cands if not os.path.basename(c).startswith("skipped-gate")]
    # ★GF-49：按**文件名**倒序（留痕名自带 YYYYMMDD-HHMMSS），不用 mtime——
    #   clone 后 mtime 全同，mtime 排序退化成任意序会取到别的轮次留痕。
    cands = sorted(cands, key=lambda p: os.path.basename(p), reverse=True)
    return cands[0] if cands else None


def _stamp(name):
    """从文件名取可比时间戳，返回 (日期8位, 时分秒6位或None, 完整串)。

    稿名与留痕名的日期写法可能不同（留痕 `20261224-113951-x.log`／
    稿 `复盘草稿-xxx-20261224.md`），两种都要认——否则同轮判定会静默失效
    （GF-49 自检反例3 实测踩到）。

    ★时分秒为 None 表示"只有日期、不知时刻"（稿名常态）。此时**不能**拿它
    与留痕的时刻直接比早晚，否则"同一天的另一轮"会被误判成跨轮次。
    口径：稿只知日期 ⇒ 同日期即视为同轮（留痕日期 ≤ 稿日期）；
          留痕日期 > 稿日期 ⇒ 留痕更晚、属别的轮次 ⇒ 跨沙箱放行。
    """
    m = re.search(r"(20\d{2})(\d{2})(\d{2})[-_]?(\d{2})?(\d{2})?(\d{2})?", name)
    if not m:
        return None, None, None
    d = m.group(1) + m.group(2) + m.group(3)
    if m.group(4):
        t = m.group(4) + (m.group(5) or "00") + (m.group(6) or "00")
    else:
        t = None
    return d, t, (d + (t or "000000"))


def _judge(draft_path, log=None):
    """跑一遍判据，返回 (退出码, 打印文本)。"""
    if not draft_path or not os.path.exists(draft_path):
        return 2, ["[用法] python3 dify_report_gate.py <复盘稿.md> [--log <留痕.log>]"]
    log = log or _pick_log()
    if not log or not os.path.exists(log):
        return 1, ["❌ 找不到开工门留痕——这轮没走 preflight_gate，按违规定账"]
    txt = open(log, encoding="utf-8", errors="replace").read()
    m = re.search(r"dify_ready_gate[:：]\s*([A-Z_]+)", txt)
    if not m:
        return 1, ["❌ 留痕里没有 dify_ready_gate 态——开工门第⑤步没跑或留痕被截"]
    state = m.group(1)

    draft = open(draft_path, encoding="utf-8", errors="replace").read()
    md = re.search(r"Dify\s*状态[:：]\s*([A-Z_]+)", draft)
    if not md:
        return 1, ["❌ 复盘稿缺『Dify 状态：%s』一句——开工门第⑤步的结论必须向船长报明，补一行再发" % state]

    # ★GF-49 跨沙箱判定：留痕与稿不同期 ⇒ 留痕不属于本轮，只判"是否报了状态"。
    _dd, _dt, _ = _stamp(os.path.basename(draft_path))
    _ld, _lt, _ = _stamp(os.path.basename(log))
    _same_round = False
    if _dd and _ld:
        if _dt and _lt:
            # 稿与留痕都有时刻：留痕不晚于稿即同轮
            _same_round = _lt <= _dt
        else:
            # 稿只有日期（常态）：留痕日期**必须与稿同一天**才算出本轮；
            # 早一天＝上一轮留痕、晚一天＝别的轮次 ⇒ 都按跨沙箱口径只判"是否报了状态"。
            _same_round = (_ld == _dd)
    if not _same_round:
        return 0, ["✅ Dify 状态已报（%s）——留痕 %s 属其他轮次/其他沙箱，跨沙箱稿只判'是否报了状态'，"
                   "一致性由本机那轮自证" % (md.group(1), os.path.basename(log))]
    if md.group(1) != state:
        return 1, ["❌ 复盘稿写『%s』、留痕是『%s』——两处不一致，按留痕改" % (md.group(1), state)]
    return 0, ["✅ Dify 状态已报且与留痕一致：%s（留痕 %s）" % (state, os.path.basename(log))]


def _selftest():
    """★GF-49 自检：改了判据的闸必须自带红绿双向自检，否则下轮无从发现判据被改坏。"""
    import tempfile
    t = tempfile.mkdtemp(prefix="dify_report_selftest_")
    ld = os.path.join(t, "logs")
    os.makedirs(ld)
    cases = []

    def _mklog(name, state):
        p = os.path.join(ld, name)
        open(p, "w", encoding="utf-8").write("dify_ready_gate: %s\n" % state)
        return p

    def _mkdraft(name, body):
        p = os.path.join(t, name)
        open(p, "w", encoding="utf-8").write(body)
        return p

    os.environ["DIFY_LOG_DIR"] = ld
    # 反例1：稿没报 Dify 状态 → 红
    log = _mklog("20261224-100000-x.log", "READY")
    dr = _mkdraft("d1-20261224.md", "【复盘行动】\n1. 本次耗时：x\n")
    rc, _ = _judge(dr, log)
    cases.append(("反例1 稿缺 Dify 状态应判红", rc == 1))
    # 反例2：稿报了、留痕同轮同态 → 绿
    dr = _mkdraft("d2-20261224.md", "Dify 状态：READY\n")
    rc, _ = _judge(dr, log)
    cases.append(("反例2 同轮同态放行", rc == 0))
    # 反例3：同轮但态不一致 → 红
    dr = _mkdraft("d3-20261224.md", "Dify 状态：NO_DOCKER\n")
    rc, _ = _judge(dr, log)
    cases.append(("反例3 同轮状态不一致应判红", rc == 1))
    # 反例4：跨沙箱（留痕早于稿）状态不同 → 只判是否报状态 ⇒ 绿（GF-49 修复点）
    log_old = _mklog("20261223-090000-old.log", "NEED_BUILD")
    dr = _mkdraft("d4-20261224.md", "Dify 状态：NO_DOCKER\n")
    rc, _ = _judge(dr, log_old)
    cases.append(("反例4 跨沙箱稿状态不同只判是否报状态应放行", rc == 0))
    # 反例5：留痕缺 dify 行 → 红
    p = os.path.join(ld, "20261224-110000-nodify.log")
    open(p, "w", encoding="utf-8").write("pull:vault\n")
    dr = _mkdraft("d5-20261224.md", "Dify 状态：READY\n")
    rc, _ = _judge(dr, p)
    cases.append(("反例5 留痕缺 Dify 行应判红", rc == 1))
    # 反例6：取留痕按文件名倒序（不按 mtime）——造 mtime 相同但文件名不同的两份
    a = _mklog("20261224-090000-a.log", "NO_DOCKER")
    b = _mklog("20261224-235959-b.log", "READY")
    os.utime(a, (1700000000, 1700000000))
    os.utime(b, (1700000000, 1700000000))
    picked = os.path.basename(_pick_log())
    cases.append(("反例6 取留痕按文件名倒序（mtime 相同仍取最新名）", picked == "20261224-235959-b.log"))
    ok = True
    for name, good in cases:
        print("%s %s" % ("✅" if good else "❌", name))
        if not good:
            ok = False
    passed = sum(1 for _, g in cases if g)
    print("DIFY_REPORT_GATE SELFTEST %s（%d/%d）" % ("PASS" if ok else "FAIL", passed, len(cases)))
    sys.exit(0 if ok else 1)


def _main():
    if "--selftest" in sys.argv:
        return _selftest()
    draft = ""
    log = None
    if "--log" in sys.argv:
        log = sys.argv[sys.argv.index("--log") + 1]
    args = [a for a in sys.argv[1:] if not a.startswith("--") and a != log]
    draft = args[0] if args else ""
    rc, out = _judge(draft, log)
    for line in out:
        print(line)
    return rc


if __name__ == "__main__":
    sys.exit(_main())
