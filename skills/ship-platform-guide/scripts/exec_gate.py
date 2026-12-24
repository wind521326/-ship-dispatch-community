#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""执行中段门禁（exec_gate）：把「给人看的办单前清单」变成「挡住动作的执行门禁」。

为什么有这个文件（2026-12-24 船长「规则、坑、闸门都有，豆包还是屡次犯规，229B 就是豆包做的」）：
    取证 229B 开工留痕 20261223-205936-229B返程航次计划.log：
      pull:vault / pull:shared / 读总纲+技能+README+坑库 / dify_checklist:LOCAL:航次计划:命中19条
    ——开工门全绿、19 条清单全出，复盘仍踩 5 坑（三引号 \\n 字面量、同名 A 空壳、
    xm-select 清人、结果对象跨 frame 丢失、漏复盘）。
    根因不是「没读规则」，是「28 道闸全在开工前与提交/发言后，中间执行段零拦截」：
    清单只是给人看的 Markdown，不锁 JS 语法、不锁按钮 id、不锁结果回读。

定位（总纲第 50 条：增量有用性、现成件优先、成效看返工率）：
    本件只拦 229B 已实测的 4 类执行中段错误，不新增第 29 道平行闸：
      check-js      → 拦坑①（JS 语法/三引号 \\n 字面量）、坑②（同名 A 空壳，非 btn_ id 点击）
      check-click   → 拦坑②（按 VP-15 只许白名单按钮 id，禁误点 btn_submit）
      check-result  → 拦坑④（跨 frame 结果回读，fail 必须为空、matched>0）
      init          → 开工门出清单时同步生成机器可读 manifest，清单不再只是一页文本

用法：
  python3 exec_gate.py init <清单.md>            # 生成同目录 <基名>.manifest.json
  python3 exec_gate.py check-js <manifest.json> <js文件>
  python3 exec_gate.py check-click <manifest.json> <按钮id>
  python3 exec_gate.py check-result <manifest.json> <result.json>
  python3 exec_gate.py --selftest
退出码：0=放行；1=拦住（打印具体原因与对应坑号）。
"""
import json
import os
import re
import subprocess
import sys

# 允许出现的按钮白名单只从 manifest 里读；这几个是 VP-15 明确要求禁点的提交类按钮
DANGEROUS_BTN = {"btn_submit", "btn_approve", "btn_sp"}
WINDOW_TOP_MARK = "Illegal invocation"


def fail(msg):
    print("🔴 执行中段门禁拦住：" + msg)
    return 1


def ok(msg):
    print("✅ 执行中段门禁放行：" + msg)
    return 0


def init_manifest(list_path):
    if not os.path.isfile(list_path):
        return fail("清单文件不存在：" + list_path)
    txt = open(list_path, encoding="utf-8", errors="replace").read()
    base = re.sub(r"\.checklist\.md$|\.md$", "", list_path)
    out = base + ".manifest.json"
    must = re.findall(r"^\s*-\s*\[([^\]]+)\]", txt, re.M)
    buttons = sorted(set(re.findall(r"\bbtn_[a-z0-9_]+\b", txt)))
    # 红线白名单只收非危险按钮；btn_submit 等提交类永不自动入白名单
    allow = [b for b in buttons if b not in DANGEROUS_BTN]
    lines = [l.strip() for l in txt.splitlines() if l.strip().startswith("- [")]
    data = {
        "generator": "exec_gate.py",
        "source": os.path.basename(list_path),
        "must": must,
        "allowed_buttons": allow,
        "forbidden_buttons": sorted(DANGEROUS_BTN),
        "must_items": lines,
        "rules": {
            "no_python_triple_quote_newline_literal": True,
            "no_anonymous_a_text_click": True,
            "require_cross_frame_result_persist": True,
            "require_contract_probe_before_write": True,
        },
    }
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return ok("清单已转机器门禁 %s（必列 %d 条、按钮白名单 %s）" % (os.path.basename(out), len(must), ",".join(allow) or "无"))


def load_manifest(path):
    if not os.path.isfile(path):
        raise FileNotFoundError("未找到执行门禁 manifest：%s（先跑开工门生成清单）" % path)
    return json.load(open(path, encoding="utf-8"))


def check_js(manifest_path, js_path):
    try:
        m = load_manifest(manifest_path)
    except Exception as e:
        return fail(str(e))
    if not os.path.isfile(js_path):
        return fail("JS 文件不存在：" + js_path)
    src = open(js_path, encoding="utf-8", errors="replace").read()
    # 坑①：Python 三引号里写 \n 字面量被转成真换行，JS 字符串字面量跨行 → Invalid or unexpected token
    code_only = re.sub(r"/\*.*?\*/|//[^\n]*", "", src, flags=re.S)
    if re.search(r"""['"][^'"]*\n[^'"]*['"]""", code_only):
        return fail("坑①：JS 字符串字面量内出现真换行（Python 三引号把 \\n 转成真换行致 script_failed），改用 join 或 String.fromCharCode(10)")
    # 坑②：按文案取同名 <a> 空壳点击，未锁定 btn_ id
    if re.search(r"querySelectorAll\([^)]*\)\.filter\([^)]*/\s*(确认|提交|登录)\s*/", src) and not re.search(r"btn_bzrqr|btn_[a-z0-9_]+\b", src):
        return fail("坑②：按文案模糊取按钮点击（易命中同名 <a> 空壳），必须锁定 manifest 白名单 btn_ id")
    # 顶层 window 找表单元素（总纲平台交互三闸门①）
    if re.search(r"window\.document\.querySelector.*(tx_|selcy|btn_)", src) and "contentDocument" not in src:
        return fail("总纲闸①：顶层 window 找表单元素会报 Illegal invocation，先递归定位 iframe.contentDocument")
    # 语法预检：node --check 可用则真检
    node = None
    for cand in ("/root/.nvm/versions/node/v22.22.3/bin/node", "node"):
        try:
            r = subprocess.run([cand, "--version"], capture_output=True, timeout=5)
            if r.returncode == 0:
                node = cand
                break
        except Exception:
            continue
    if node:
        r = subprocess.run([node, "--check", js_path], capture_output=True, text=True, timeout=10)
        if r.returncode != 0:
            return fail("坑①：JS 语法预检失败 —— " + (r.stderr or "").strip().splitlines()[0][:200])
    # 白名单检查：JS 里直接点危险按钮即拦
    for bad in m.get("forbidden_buttons", []):
        if re.search(r"getElementById\(['\"]" + re.escape(bad) + r"['\"]\)\.click\s*\(", src):
            return fail("坑②/VP-15：禁直接点 " + bad + "（审批/提交类按钮越权）")
    return ok("JS 语法＋按钮白名单＋iframe 定位预检通过（%s）" % os.path.basename(js_path))


def check_click(manifest_path, button_id):
    try:
        m = load_manifest(manifest_path)
    except Exception as e:
        return fail(str(e))
    allow = set(m.get("allowed_buttons", []))
    forbid = set(m.get("forbidden_buttons", []))
    if button_id in forbid:
        return fail("坑②/VP-15：%s 是禁点按钮（误点会跳过两侧确认或越红线）" % button_id)
    if button_id in allow:
        return ok("按钮 %s 在本单白名单内" % button_id)
    return fail("坑②：按钮 %s 不在本单白名单（%s）；同名 A 空壳点了无效，先读按钮文案再核 id" %
                (button_id, ",".join(sorted(allow)) or "空"))


def check_result(manifest_path, result_path):
    try:
        m = load_manifest(manifest_path)
    except Exception as e:
        return fail(str(e))
    if not os.path.isfile(result_path):
        return fail("坑④：未找到结果回读文件（表单 frame 销毁后结果对象会丢，须用 persist/readResult 跨 frame 持久化）")
    try:
        d = json.load(open(result_path, encoding="utf-8"))
    except Exception as e:
        return fail("坑④：结果 JSON 不可解析 —— " + str(e))
    if isinstance(d, list):
        fails = [x for x in d if isinstance(x, dict) and x.get("fail")]
        matched = sum(1 for x in d if isinstance(x, dict) and x.get("matched"))
        if fails or matched == 0:
            return fail("坑④：matched=%d、fail 非空 %d 条，禁提交" % (matched, len(fails)))
        return ok("结果回读 matched=%d、fail 空" % matched)
    if d.get("fail"):
        return fail("坑④：fail 非空 —— " + str(d["fail"])[:200])
    if "matched" in d and not d["matched"]:
        return fail("坑④：matched=0，禁提交")
    return ok("结果回读 fail 空、matched 有效")


def selftest():
    import tempfile
    t = tempfile.mkdtemp(prefix="exec_gate_selftest_")
    lst = os.path.join(t, "20261224-229B返程航次计划.checklist.md")
    open(lst, "w", encoding="utf-8").write(
        "# 办单前清单\n- [VP-15] 只点 btn_bzrqr，禁点 btn_submit\n- [GP-32] 原色 6 倍放大读码\n")
    m = lst.replace(".checklist.md", ".manifest.json")
    cases = []
    cases.append(("init 生成白名单", init_manifest(lst) == 0 and "btn_bzrqr" in json.load(open(m, encoding="utf-8"))["allowed_buttons"] and "btn_submit" in json.load(open(m, encoding="utf-8"))["forbidden_buttons"]))
    js_ok = os.path.join(t, "ok.js")
    open(js_ok, "w", encoding="utf-8").write("document.getElementById('btn_bzrqr').click();\n")
    js_bad = os.path.join(t, "bad.js")
    open(js_bad, "w", encoding="utf-8").write("var s = 'line\nnext'; document.getElementById('btn_bzrqr').click();\n")
    js_sub = os.path.join(t, "sub.js")
    open(js_sub, "w", encoding="utf-8").write("document.getElementById('btn_submit').click();\n")
    cases.append(("check-js 正例放行", check_js(m, js_ok) == 0))
    cases.append(("check-js 反例三引号\\n拦住", check_js(m, js_bad) == 1))
    cases.append(("check-js 反例误点btn_submit拦住", check_js(m, js_sub) == 1))
    cases.append(("check-click 白名单放行", check_click(m, "btn_bzrqr") == 0))
    cases.append(("check-click 危险按钮拦住", check_click(m, "btn_submit") == 1))
    cases.append(("check-click 空壳/未知id拦住", check_click(m, "btn_unknown") == 1))
    r_ok = os.path.join(t, "r_ok.json")
    open(r_ok, "w", encoding="utf-8").write('{"fail": "", "matched": 3}')
    r_bad = os.path.join(t, "r_bad.json")
    open(r_bad, "w", encoding="utf-8").write('{"fail": "tx_zgms", "matched": 0}')
    cases.append(("check-result 正例放行", check_result(m, r_ok) == 0))
    cases.append(("check-result 反例fail非空拦住", check_result(m, r_bad) == 1))
    cases.append(("check-result 反例缺结果拦住", check_result(m, os.path.join(t, "missing.json")) == 1))
    for name, good in cases:
        print(("  ✅ " if good else "  ❌ ") + name)
    bad = [n for n, g in cases if not g]
    print("SELFTEST %s（%d/%d）" % ("PASS" if not bad else "FAIL", len(cases) - len(bad), len(cases)))
    return 1 if bad else 0


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] == "--selftest":
        sys.exit(selftest())
    cmd = a[0]
    if cmd == "init" and len(a) >= 2:
        sys.exit(init_manifest(a[1]))
    if cmd == "check-js" and len(a) >= 3:
        sys.exit(check_js(a[1], a[2]))
    if cmd == "check-click" and len(a) >= 3:
        sys.exit(check_click(a[1], a[2]))
    if cmd == "check-result" and len(a) >= 3:
        sys.exit(check_result(a[1], a[2]))
    print("用法: exec_gate.py init <清单.md> | check-js <manifest> <js> | check-click <manifest> <按钮id> | check-result <manifest> <result.json> | --selftest")
    sys.exit(2)
