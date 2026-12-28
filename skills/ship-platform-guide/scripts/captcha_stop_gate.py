#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""读码停止闸门（2026-12-28 立，GF-112 整改件）

背景：GP-32 明文规定"连错 2 次立即转人工、不做第 3 次猜"，但这条硬阈值只在
      `ship-login/SKILL.md` 与必列项里以文字存在，**无浏览器 HTTP 直连
      路径上没有任何机器闸门在"第 3 次猜之前"强制执行**——`login_count_gate.py`
      只对会话日志做事后计数，拦不住当场第 3 次自动猜。2026-12-27 {{船长}}登录轮
      实测：识别一次提交一次、失败再取图再识别，把"连错 2 次"当成可用额度反复用，
      正是 GP-32 点名的循环。本闸门把该阈值变成当场硬闸。

判据（GP-32 硬阈值的机械化）：
  * 读码失败累计达 2 次 → 立即红灯，**禁止第 3 次自动猜**，须转人工接管。
  * 读码失败累计 < 2 → 绿灯，允许再读一次（每次仍须走"原色放大"首选动作）。
  * 登录成功 → 自动归零，下一轮重计。
  * 用户明确接管后可 `reset` 归零，但 reset 须留痕（记录接管）。

用法（无浏览器 HTTP 直连路径，配合 qw_login_http.py 使用）：
  python3 captcha_stop_gate.py check                 # 读码前查：绿=可读，红=须转人工
  python3 captcha_stop_gate.py record fail           # 一次读码失败后登记
  python3 captcha_stop_gate.py record ok             # 登录成功后登记，自动归零
  python3 captcha_stop_gate.py reset <原因>           # 用户接管后归零，留痕
  python3 captcha_stop_gate.py --selftest
  python3 captcha_stop_gate.py --state /path/state.json   # 指定状态文件

退出码：0 绿灯可继续 / 1 红灯须转人工 / 2 参数或状态错误
"""
import argparse
import json
import os
import sys
import time

DEFAULT_STATE = os.environ.get("CAPTCHA_STOP_STATE", "/tmp/captcha_stop_state.json")
# 硬阈值：连错 2 次即转人工（GP-32），不允许第 3 次自动猜
MAX_FAILS = 2


def load(path):
    if not os.path.exists(path):
        return {"fails": 0, "reset_log": []}
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, dict):
            return {"fails": 0, "reset_log": []}
        d.setdefault("fails", 0)
        d.setdefault("reset_log", [])
        return d
    except (ValueError, OSError):
        return {"fails": 0, "reset_log": []}


def save(path, d):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def cmd_check(path):
    d = load(path)
    fails = d.get("fails", 0)
    if fails >= MAX_FAILS:
        print("🔴 读码失败累计 %d 次 ≥ %d，禁止第 %d 次自动猜，立即转人工接管"
              % (fails, MAX_FAILS, fails + 1))
        print("   处置：账号密码已代填、光标置 #txtCode、原色放大图贴左上，交用户读算式")
        return 1
    print("🟢 读码失败累计 %d 次（< %d），可再读一次；仍须走『原色放大』首选动作"
          % (fails, MAX_FAILS))
    return 0


def cmd_record(path, kind):
    d = load(path)
    if kind == "fail":
        d["fails"] = d.get("fails", 0) + 1
        save(path, d)
        n = d["fails"]
        print("已登记读码失败，累计 %d 次（阈值 %d）" % (n, MAX_FAILS))
        if n >= MAX_FAILS:
            print("🔴 已达阈值：下一步禁止自动猜，转人工接管")
            return 1
        return 0
    if kind == "ok":
        before = d.get("fails", 0)
        d["fails"] = 0
        d.setdefault("reset_log", []).append({"ts": int(time.time()), "kind": "ok",
                                              "note": "登录成功，读码计数归零"})
        save(path, d)
        print("已登记登录成功，读码失败累计 %d → 归零" % before)
        return 0
    print("record 只认 fail / ok，收到：%r" % kind, file=sys.stderr)
    return 2


def cmd_reset(path, reason):
    d = load(path)
    before = d.get("fails", 0)
    d["fails"] = 0
    d.setdefault("reset_log", []).append({"ts": int(time.time()), "kind": "reset",
                                          "note": reason or "用户接管归零"})
    save(path, d)
    print("已 reset 归零（原累计 %d 次），接管留痕：%s" % (before, reason or "用户接管归零"))
    return 0


def selftest():
    """内置样例：绿灯放行、达阈值红灯、成功归零、reset 留痕。"""
    import tempfile
    cases = []
    tmp = tempfile.mkdtemp(prefix="captcha_stop_selftest_")
    sp = os.path.join(tmp, "st.json")

    # 1. 初始 check 绿
    save(sp, {"fails": 0, "reset_log": []})
    r0 = cmd_check(sp)
    cases.append(("初始0次→绿", r0, 0))

    # 2. 一次失败后仍绿
    cmd_record(sp, "fail")
    r1 = cmd_check(sp)
    cases.append(("1次失败→仍绿", r1, 0))

    # 3. 二次失败后红
    cmd_record(sp, "fail")
    r2 = cmd_check(sp)
    cases.append(("2次失败→红须转人工", r2, 1))

    # 4. 登录成功归零后绿
    cmd_record(sp, "ok")
    r3 = cmd_check(sp)
    cases.append(("登录成功归零→绿", r3, 0))

    # 5. 再次累积到2红
    cmd_record(sp, "fail")
    cmd_record(sp, "fail")
    r4 = cmd_check(sp)
    cases.append(("再累积2次→红", r4, 1))

    # 6. reset 留痕归零
    cmd_reset(sp, "用户接管读算式")
    d = load(sp)
    cases.append(("reset归零且留痕", 0 if d["fails"] == 0 and len(d["reset_log"]) >= 1 else 1, 0))

    ok = True
    for name, got, expect in cases:
        flag = "🟢" if got == expect else "🔴"
        if got != expect:
            ok = False
        print("%s %s → %d（期望 %d）" % (flag, name, got, expect))
    print("SELFTEST %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def main():
    p = argparse.ArgumentParser(description="读码停止闸门（GP-32 连错2次即转人工）")
    p.add_argument("cmd", nargs="?", default="check",
                   choices=["check", "record", "reset", "--selftest"])
    p.add_argument("--state", default=DEFAULT_STATE, help="状态文件路径")
    p.add_argument("kind", nargs="?", default="", help="record 的 fail/ok")
    p.add_argument("reason", nargs="?", default="", help="reset 原因")
    p.add_argument("--selftest", action="store_true", help="跑内置样例自检")
    args = p.parse_args()

    if args.selftest:
        return selftest()

    cmd = args.cmd
    if cmd == "check":
        return cmd_check(args.state)
    if cmd == "record":
        if args.kind not in ("fail", "ok"):
            print("record 须带 fail 或 ok", file=sys.stderr)
            return 2
        return cmd_record(args.state, args.kind)
    if cmd == "reset":
        return cmd_reset(args.state, args.reason)
    print("未知命令：%r" % cmd, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
