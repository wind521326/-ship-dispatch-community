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
  python3 exec_gate.py init <清单.md> [表单上下文]   # 生成同目录 <基名>.manifest.json
  python3 exec_gate.py check-js <manifest.json> <js文件>
  python3 exec_gate.py check-click <manifest.json> <按钮id> [表单上下文] [按钮文案]
  python3 exec_gate.py check-result <manifest.json> <result.json>
  python3 exec_gate.py check-tabs <tabs.json> [期望账号,逗号分隔]
  python3 exec_gate.py --selftest
退出码：0=放行；1=拦住（打印具体原因与对应坑号）。

★GF-42 上下文化（2026-12-24 230改预离0500 豆包踩坑后立）：
  btn_submit 在参与人确认页(cybzrqr/btn_bzrqr)是「审批」禁点，
  在航次计划编辑页(hcdopage.html?do=edit)是「发起」合法动作。
  原来 DANGEROUS_BTN 当全局常量一刀切，把唯一正确动作拦死 ⇒ 改为按表单上下文判，
  拦下时回显按钮文案；未声明上下文按 unknown 保守禁点并提示如何声明。
★GF-44 三账号标签在册（2026-12-24 豆包连开登录页把{{船长}}顶成 about:blank）：
  check-tabs 核对当前标签列表不得出现 about:blank 顶替、期望账号须在册。
"""
import json
import os
import re
import subprocess
import sys

# 按表单上下文区分危险按钮（同一 id 语义随表单变，禁一刀切）
DANGEROUS_BTN = {"btn_submit", "btn_approve", "btn_sp"}
CONTEXT_DANGEROUS = {
    "plan_edit": {"btn_approve", "btn_sp"},            # hcdopage.html?do=edit：btn_submit=发起，合法
    "participant_confirm": {"btn_submit", "btn_approve", "btn_sp"},  # cybzrqr：btn_submit=审批，禁点
    # ★2026-12-28 补（GF-121 治本）：航次指令编辑页 dopage.html?do=edit
    #   btn_submit 文案「发起」（{{大副}}侧）/「接收」（{{船长}}侧）均属非红线必需动作，
    #   与计划页同 id 不同语义，一刀切会把它反锁（231B 实测三条上下文全红）。
    "hczl_edit": {"btn_approve", "btn_sp"},
    "unknown": set(DANGEROUS_BTN),                     # 未声明上下文：保守禁点
}
WINDOW_TOP_MARK = "Illegal invocation"


def dangerous_for(ctx):
    return CONTEXT_DANGEROUS.get(ctx or "unknown", CONTEXT_DANGEROUS["unknown"])


def fail(msg):
    print("🔴 执行中段门禁拦住：" + msg)
    return 1


def ok(msg):
    print("✅ 执行中段门禁放行：" + msg)
    return 0


def init_manifest(list_path, form_context=None):
    if not os.path.isfile(list_path):
        return fail("清单文件不存在：" + list_path)
    txt = open(list_path, encoding="utf-8", errors="replace").read()
    base = re.sub(r"\.checklist\.md$|\.md$", "", list_path)
    out = base + ".manifest.json"
    must = re.findall(r"^\s*-\s*\[([^\]]+)\]", txt, re.M)
    buttons = sorted(set(re.findall(r"\bbtn_[a-z0-9_]+\b", txt)))
    declared = None
    for ln in txt.splitlines():
        if ln.strip().startswith("FORM_CONTEXT="):
            declared = ln.strip().split("=", 1)[1].strip()
    ctx = form_context or declared or "unknown"
    if ctx not in CONTEXT_DANGEROUS:
        return fail("未知表单上下文 %s（须为 %s）" % (ctx, "/".join(sorted(CONTEXT_DANGEROUS))))
    danger = dangerous_for(ctx)
    # 按上下文收白名单：plan_edit 下 btn_submit=发起可入白名单；其他上下文仍禁
    allow = [b for b in buttons if b not in danger]
    lines = [l.strip() for l in txt.splitlines() if l.strip().startswith("- [")]
    data = {
        "generator": "exec_gate.py",
        "source": os.path.basename(list_path),
        "form_context": ctx,
        "form_contexts": {k: sorted(v) for k, v in CONTEXT_DANGEROUS.items()},
        "must": must,
        "allowed_buttons": allow,
        "forbidden_buttons": sorted(danger),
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


def _string_literal_has_newline(src):
    """★GF-48 根治（2026-12-24 助手落地）：按 JS 词法切字符串字面量，只在**字面量内部**查裸换行。

    原判据 `['"][^'"]*\\n[^'"]*['"]` 不分"引号内换行"与"引号外两段引号跨行相邻"，
    正常格式化的多行 JS（字面量本身都在单行内、换行只出现在语句之间与对象字面量内）
    会被误判成"字符串内真换行"，逼人手写成 895 字符单行（豆包 230 轮实测踩中）。

    新判据：手工扫一遍源码，逐字符跟踪引号状态：
      - 单引号 `'…'`：遇 `\\` 跳过下一字符；遇行尾且未闭合 ⇒ 字面量未闭合（真错）
      - 双引号 `"…"`：同上，另处理行尾续行（反斜杠结尾）合法
      - 反引号模板串 `` `…` ``：允许换行（模板串本就支持多行），但 `\\`` 转义要跳
    只在"字面量确实跨行且该行引号未闭合"时报红。
    """
    i, n = 0, len(src)
    while i < n:
        ch = src[i]
        if ch == "/" and i + 1 < n and src[i + 1] == "/":
            while i < n and src[i] != "\n":
                i += 1
            continue
        if ch == "/" and i + 1 < n and src[i + 1] == "*":
            j = src.find("*/", i + 2)
            i = (n if j < 0 else j + 2)
            continue
        if ch in "'\"":
            quote = ch
            i += 1
            closed = False
            while i < n:
                c = src[i]
                if c == "\\":
                    # 反斜杠转义：跳下一字符（若正好在行尾，是行续行，合法）
                    i += 2
                    continue
                if c == quote:
                    closed = True
                    i += 1
                    break
                if c == "\n":
                    # 换行出现在字面量内部且未闭合 ⇒ 真的裸换行
                    return True
                i += 1
            if not closed:
                # 引号未闭合（跨行或到文件尾）——真错
                return True
            continue
        if ch == "`":
            # 模板字符串：允许换行，仅处理反斜杠转义与 ${} 内嵌套（嵌套按普通字符跳过）
            i += 1
            while i < n:
                c = src[i]
                if c == "\\":
                    i += 2
                    continue
                if c == "`":
                    i += 1
                    break
                i += 1
            continue
        i += 1
    return False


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
    if _string_literal_has_newline(code_only):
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
    # 白名单检查：JS 里直接点危险按钮即拦（GF-42 按表单上下文判，不再一刀切）
    ctx = m.get("form_context", "unknown")
    forbid = dangerous_for(ctx)
    for bad in sorted(forbid):
        if re.search(r"getElementById\(['\"]" + re.escape(bad) + r"['\"]\)\.click\s*\(", src):
            return fail("坑②/VP-15：表单上下文=%s 下禁直接点 %s（审批/提交类按钮越权；若当前是计划编辑页发起键，须以 plan_edit 上下文生成 manifest）" % (ctx, bad))
    return ok("JS 语法＋按钮白名单＋iframe 定位预检通过（%s）" % os.path.basename(js_path))


def check_click(manifest_path, button_id, button_label=None, form_context=None):
    try:
        m = load_manifest(manifest_path)
    except Exception as e:
        return fail(str(e))
    ctx = form_context or m.get("form_context", "unknown")
    if ctx not in CONTEXT_DANGEROUS:
        return fail("未知表单上下文 %s（须为 %s）" % (ctx, "/".join(sorted(CONTEXT_DANGEROUS))))
    allow = set(m.get("allowed_buttons", []))
    forbid = dangerous_for(ctx)
    label_txt = ("文案=「%s」" % button_label) if button_label else "文案未提供（须先读 innerText）"
    if button_id in forbid:
        hint = "；若当前是航次计划编辑页的「发起」键，请传上下文 plan_edit 并附文案「发起」" \
            if button_id == "btn_submit" and ctx != "plan_edit" else ""
        return fail("坑②/VP-15：表单=%s、%s，%s 是禁点按钮（误点会跳过两侧确认或越红线）%s" %
                    (ctx, label_txt, button_id, hint))
    if button_id in allow:
        return ok("表单=%s、%s，按钮 %s 在本单白名单内" % (ctx, label_txt, button_id))
    if ctx == "plan_edit" and button_id == "btn_submit" and (button_label is None or "发起" in button_label):
        return ok("表单=%s、%s，按钮 %s 为计划编辑页「发起」键，放行（GF-42）" % (ctx, label_txt, button_id))
    if ctx == "hczl_edit" and button_id == "btn_submit":
        if button_label is None:
            return fail("表单=hczl_edit，btn_submit 文案未提供：先读 innerText，是「发起/接收」才放行，是「审批」必须拦（GF-121）")
        if "审批" in button_label:
            return fail("表单=hczl_edit、%s，btn_submit 在指令页是红线「审批」键，禁点（越红线）" % label_txt)
        if ("发起" in button_label) or ("接收" in button_label):
            return ok("表单=%s、%s，按钮 %s 为航次指令「发起/接收」键，放行（GF-121）" % (ctx, label_txt, button_id))
        return fail("表单=hczl_edit、%s，btn_submit 文案既非「发起」也非「接收」，先核清再点" % label_txt)
    return fail("坑②：表单=%s、%s，按钮 %s 不在本单白名单（%s）；同名 A 空壳点了无效，先读按钮文案再核 id" %
                (ctx, label_txt, button_id, ",".join(sorted(allow)) or "空"))


def check_tabs(tabs_path, expected=None):
    """GF-44：核对标签在册，禁连开登录页把旧账号顶成 about:blank。"""
    if not os.path.isfile(tabs_path):
        return fail("GF-44：未找到标签清单文件（须回读 list_tabs() 落盘再核）")
    try:
        d = json.load(open(tabs_path, encoding="utf-8"))
    except Exception as e:
        return fail("GF-44：标签清单不可解析 —— " + str(e))
    tabs = d.get("tabs", d) if isinstance(d, dict) else d
    if not isinstance(tabs, list) or not tabs:
        return fail("GF-44：标签清单为空，无法确认账号在册")
    blank = [t.get("id", "?") for t in tabs if isinstance(t, dict) and
             ("about:blank" in str(t.get("url", "")) or not str(t.get("account", "")).strip())]
    if blank:
        return fail("GF-44：%s 号标签被顶成 about:blank／无账号（连开登录页顶掉旧标签），回读全部标签核对在册" % ",".join(blank))
    accounts = {str(t.get("account", "")).strip() for t in tabs if isinstance(t, dict)}
    if expected:
        need = [x.strip() for x in expected.split(",") if x.strip()]
        lack = [x for x in need if x not in accounts]
        if lack:
            return fail("GF-44：期望账号 %s 不在册（当前 %s）；禁只按'新开标签'动作推进" %
                        (",".join(lack), ",".join(sorted(accounts)) or "空"))
    return ok("GF-44：标签在册核对通过（%s）" % ",".join(sorted(accounts)))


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




APPROVE_BTNS = {"btn_approve", "btn_sp"}


def _is_approve_action(ctx, button_id, label):
    if button_id in APPROVE_BTNS:
        return True
    if ctx == "plan_edit" and button_id == "btn_submit":
        return True
    return bool(label and "审批" in label)


def verify_redline(lic):
    """★2026-12-29 审批放行唯一凭据：当轮红线许可证 RL-YYYYMMDD-HHMM。
    必须同时满足：格式合法、在 preflight-logs 的某份 .redline-ok 里真实存在、许可证日期＝今天。"""
    import time as _t
    m = re.search(r"RL-\d{8}-\d{4}", lic or "")
    if not m:
        return False, "未带当轮红线许可证（须 --redline RL-YYYYMMDD-HHMM）——审批类动作一律红"
    tok = m.group(0)
    if tok[3:11] != _t.strftime("%Y%m%d"):
        return False, "许可证 %s 不是今天的（过期许可证不给放审批）" % tok
    base = os.environ.get("REDLINE_DIR") or \
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "ship-platform-guide", "references", "preflight-logs")
    hits = []
    if os.path.isdir(base):
        for fn in os.listdir(base):
            if fn.endswith(".redline-ok"):
                try:
                    txt = open(os.path.join(base, fn), encoding="utf-8").read()
                except Exception:
                    continue
                if tok in txt:
                    hits.append(fn)
    if not hits:
        return False, "许可证 %s 不在任何 .redline-ok 留痕里（伪造或已清理），禁放审批" % tok
    return True, "红线许可证 %s 有效（留痕 %s）" % (tok, hits[0])


def cmd_click(argv):
    """★2026-12-29 硬阻断入口：判红不下发点击（退出码 2）。
    ★审批类动作唯一放行凭据：--redline RL-YYYYMMDD-HHMM（当轮红线许可证，须留痕可查、日期＝今天）。
    用法：exec_gate.py click <manifest> <按钮id> <上下文> <文案> <js文件> [--redline RL-...]"""
    lic = None
    rest = []
    i = 0
    while i < len(argv):
        if argv[i] == "--redline" and i + 1 < len(argv):
            lic = argv[i + 1]; i += 2; continue
        if argv[i].startswith("--redline="):
            lic = argv[i].split("=", 1)[1]; i += 1; continue
        rest.append(argv[i]); i += 1
    if len(rest) < 6:
        return fail("click 用法：exec_gate.py click <manifest> <按钮id> <上下文> <文案> <js文件> [--redline RL-...]")
    manifest_path, button_id, ctx, label, js_path = rest[1], rest[2], rest[3], rest[4], rest[5]
    if _is_approve_action(ctx or "", button_id, label):
        good, msg = verify_redline(lic)
        if not good:
            print("🔴 审批类动作拦下：" + msg)
            print("⛔ 已硬阻断：判定红，未下发任何点击")
            return 2
        print("✅ 审批类动作凭许可证放行：" + msg)
    else:
        rc = check_click(manifest_path, button_id, label or None, ctx or None)
        if rc != 0:
            print("⛔ 已硬阻断：判定红，未下发任何点击（点击动作直接丢弃，不是只打日志）")
            return 2
    if not os.path.isfile(js_path):
        return fail("click：找不到待执行点击脚本 " + js_path)
    js = open(js_path, encoding="utf-8").read()
    r = subprocess.run(["agent-browser", "eval", js], capture_output=True, text=True, timeout=120)
    tail = ((r.stdout or "").strip().splitlines() or [""])[-1]
    if r.returncode != 0:
        return fail("click：点击脚本执行失败 —— " + (r.stderr or tail)[:200])
    print("✅ 点击已下发（判绿后执行）：" + tail[:200])
    return 0


def cmd_envcheck(argv):
    """★2026-12-29 办单中段环境哨兵：沙箱清空会静默丢两仓/软链/tabs，动单前缺一项即红。"""
    need = ["/home/user/{{船名}}规则包/.runtime/tabs.json",
            "/workspace/ship-dispatch-community/community/pitfalls",
            "/workspace/{{船名}}规则包"]
    lack = [x for x in need if not os.path.exists(x)]
    if lack:
        return fail("办单中段环境缺失：%s —— 先跑 env_selfcheck.sh 自动重建两仓/软链/.runtime 再动单" % ",".join(lack))
    return ok("办单中段环境在位（.runtime/tabs.json＋共有仓坑库＋软链）")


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
    # ★GF-48 红绿双向（2026-12-24 助手落地）：正常多行 JS 必须放行、真裸换行必须拦住
    js_multi = os.path.join(t, "multi.js")
    open(js_multi, "w", encoding="utf-8").write(
        "(function(){\n"
        "  var d = document.getElementById('MainFrame').contentDocument;\n"
        "  var out = [];\n"
        "  Array.from(d.querySelectorAll('a')).forEach(function(a){\n"
        "    var t = (a.innerText || '').trim();\n"
        "    if (t === '查询') { out.push(t); }\n"
        "  });\n"
        "  return JSON.stringify({count: out.length});\n"
        "})()\n")
    js_tpl = os.path.join(t, "tpl.js")
    open(js_tpl, "w", encoding="utf-8").write("var t = `multi\nline`;\n")
    js_unclosed = os.path.join(t, "unclosed.js")
    open(js_unclosed, "w", encoding="utf-8").write("var s = 'line\nnext';\n")
    cases.append(("GF-48 正常多行JS放行（原判据误判点）", check_js(m, js_multi) == 0))
    cases.append(("GF-48 模板字符串多行放行", check_js(m, js_tpl) == 0))
    cases.append(("GF-48 引号未闭合跨行拦住", check_js(m, js_unclosed) == 1))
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
    # GF-42 红绿双向：plan_edit 下 btn_submit=发起放行；participant_confirm 下 btn_submit=审批拦住
    lst_edit = os.path.join(t, "230改预离0500.checklist.md")
    open(lst_edit, "w", encoding="utf-8").write("FORM_CONTEXT=plan_edit\n- [发起] 底部 btn_submit 发起\n")
    m_edit = lst_edit.replace(".checklist.md", ".manifest.json")
    cases.append(("GF-42 plan_edit 生成manifest含btn_submit白名单",
                  init_manifest(lst_edit) == 0 and "btn_submit" in json.load(open(m_edit, encoding="utf-8"))["allowed_buttons"]))
    cases.append(("GF-42 plan_edit 点btn_submit「发起」放行",
                  check_click(m_edit, "btn_submit", "发起", "plan_edit") == 0))
    cases.append(("GF-42 plan_edit check-js放行发起",
                  check_js(m_edit, js_sub) == 0))
    cases.append(("GF-42 participant_confirm 点btn_submit「审批」拦住",
                  check_click(m_edit, "btn_submit", "审批", "participant_confirm") == 1))
    m_pc = os.path.join(t, "participant_confirm.manifest.json")
    json.dump({"form_context": "participant_confirm", "allowed_buttons": ["btn_bzrqr"],
               "forbidden_buttons": sorted(CONTEXT_DANGEROUS["participant_confirm"])},
              open(m_pc, "w", encoding="utf-8"))
    cases.append(("GF-42 participant_confirm check-js拦住", check_js(m_pc, js_sub) == 1))
    # GF-44 标签在册：about:blank 顶替／缺账号红灯，三号齐备绿灯
    tabs_ok = os.path.join(t, "tabs_ok.json")
    open(tabs_ok, "w", encoding="utf-8").write(json.dumps([
        {"id": "t1", "account": "{{船长}}", "url": "mainpage.aspx?token=a"},
        {"id": "t2", "account": "{{大副}}", "url": "mainpage.aspx?token=b"},
        {"id": "t3", "account": "{{轮机长}}", "url": "mainpage.aspx?token=c"}], ensure_ascii=False))
    tabs_bad = os.path.join(t, "tabs_bad.json")
    open(tabs_bad, "w", encoding="utf-8").write(json.dumps([
        {"id": "t1", "account": "", "url": "about:blank"},
        {"id": "t2", "account": "{{大副}}", "url": "mainpage.aspx?token=b"}], ensure_ascii=False))
    cases.append(("GF-44 三号在册放行", check_tabs(tabs_ok, "{{船长}},{{大副}},{{轮机长}}") == 0))
    cases.append(("GF-44 about:blank顶替拦住", check_tabs(tabs_bad) == 1))
    cases.append(("GF-44 期望账号缺席拦住", check_tabs(tabs_bad, "{{船长}}") == 1))
    import time as _t
    rd = tempfile.mkdtemp(prefix="redline_selftest_")
    open(os.path.join(rd, "x.redline-ok"), "w", encoding="utf-8").write(
        "STAMP 红线许可 RL-" + _t.strftime("%Y%m%d") + "-0300 航次232 三闸PASS")
    os.environ["REDLINE_DIR"] = rd
    cases.append(("审批无许可证→拦住", verify_redline(None)[0] is False))
    cases.append(("审批伪造许可证→拦住", verify_redline("RL-20260101-0101")[0] is False))
    cases.append(("审批当轮许可证→放行", verify_redline("RL-" + _t.strftime("%Y%m%d") + "-0300")[0] is True))
    del os.environ["REDLINE_DIR"]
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
        sys.exit(init_manifest(a[1], a[2] if len(a) >= 3 else None))
    if cmd == "check-js" and len(a) >= 3:
        sys.exit(check_js(a[1], a[2]))
    if cmd == "check-click" and len(a) >= 3:
        sys.exit(check_click(a[1], a[2], a[4] if len(a) >= 5 else None, a[3] if len(a) >= 4 else None))
    if cmd == "check-result" and len(a) >= 3:
        sys.exit(check_result(a[1], a[2]))
    if cmd == "click":
        sys.exit(cmd_click(a))
    if cmd == "envcheck":
        sys.exit(cmd_envcheck(a))
    if cmd == "check-tabs" and len(a) >= 2:
        sys.exit(check_tabs(a[1], a[2] if len(a) >= 3 else None))
    print("用法: exec_gate.py init <清单.md> [上下文] | check-js <manifest> <js> | check-click <manifest> <按钮id> [上下文] [文案] | check-result <manifest> <result.json> | check-tabs <tabs.json> [期望账号] | click <manifest> <按钮id> <上下文> <文案> <js文件> | envcheck | --selftest")
    sys.exit(2)
