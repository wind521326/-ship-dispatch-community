#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""闸门拦截对象盘点闸（总纲第 50 条「增量有用性·指不出拦截对象的纯工程件不挂办单必经路径」强制执行点）。

病根（2026-12-24 豆包改动评估 ④）：第 50 条刚定「别堆闸门、闸门个数不计成效」，
同期 scripts 却从约 20 个堆到 48 个、复盘收尾闸挂到第⑧段，方向与口径自相矛盾，
且没有任何机器判据核对「每道挂在办单必经路径上的闸，到底拦哪一类办单错误」。

正解：
  ① 每道 *gate* / *guard* 脚本必须在 INVENTORY 登记「拦截哪类办单错误」（对应哪次走样/哪类坑）；
  ② 挂在办单必经路径（PASS_PATHS）上的闸，tier 必须是「必经」；
  ③ 标「备查」的纯工程/工具件不许出现在必经路径的调用里；
  ④ 未登记或拦截对象为空/搪塞词＝红灯，防止再无脑堆闸。

用法：
  python3 gates_inventory_guard.py            # 校验（挂进 sync_rules.sh E 段）
  python3 gates_inventory_guard.py --report   # 输出 Markdown 盘点表（给船长一眼看）
  python3 gates_inventory_guard.py --selftest # 红绿双向自检
"""
import os
import re
import sys

DIR = os.path.dirname(os.path.abspath(__file__))
# tier=必经：挂在办单必经路径（开工门/复盘收尾闸/红线闸/pre-push）上
# tier=备查：规则维护、生成、同步、取证工具，不挂办单必经路径
# 每项＝(tier, 拦截哪类办单错误 / 备查用途)
INVENTORY = {
    # ---- 办单必经路径 ----
    "preflight_gate.sh": ("必经", "动单前没先拉两仓、先读共有后私有、漏读本单坑、业务范围误把备查当待办"),
    "prework_gate.sh": ("必经", "改共享文件前没真拉两仓就动手（先改后拉覆盖对方条款）"),
    "prepush_gate.sh": ("必经", "推仓前用查落后=0冒充真拉、远端已领先仍硬推"),
    "read_order_gate.sh": ("必经", "开工读文件顺序颠倒（先共有后私有）"),
    "redline_gate.sh": ("必经", "停在红线报请示却没先交四段复盘与必列项（GF-32）"),
    "review_wrapup_gate.sh": ("必经", "复盘草稿没落文件、没过机械闸门就发出（发前强制执行点）"),
    "review_guard.py": ("必经", "四段段名自造/第3段写无/第2段坑被概括/待办清单夹带取证细节/耗时编造"),
    "overtime_guard.py": ("必经", "办单超红线却漏做强制三件套（耗时去向表+台账超时标注+脚本出表）"),
    "pitfall_writeback_guard.py": ("必经", "复盘第2段点了坑却没真落进坑库篇目或坑台账（新坑白踩）"),
    "pitfall_add_gate.py": ("必经", "写坑库没先拉后推、重复写坑、规则打架未点名覆盖"),
    "dify_report_gate.py": ("必经", "复盘漏报 Dify 三态或与开工门留痕不一致"),
    "checklist_gap_gate.py": ("必经", "复盘点了漏点却没补进对应单据必列项清单（只写下次注意）"),
    "dify_ready_gate.sh": ("必经", "开工不报 Dify 核对工具三态（NEED_BUILD/NO_DOCKER 静默漏报）"),
    "dify_checklist_gate.sh": ("必经", "开工门只探活不调用工作流出办单前清单＋坑库命中"),
    "pitfall_index_guard.py": ("必经", "坑库编号撞车/三要素缺/落点空/开工门读坑被删/两仓版本漂移"),
    "pitfall_visit_gate.py": ("必经", "开工门读坑后无回访留痕、坑库写了却答不出本单命中哪几条"),
    "probe_budget_gate.py": ("必经", "控件契约没前置探测就逐控件试探、重复探测占比超线"),
    "time_budget_guard.py": ("必经", "办单超红线仍主观判断快不快、无返工当高效"),
    "wrapup_required_gate.sh": ("必经", "只报状态、压根没写复盘就停手；台账漏记整单/缺整份草稿（按航次·单据名逐单成对）"),
    "actual_time_guard.py": ("必经", "台账实算超红线却靠草稿回避『超时』字样绕过三件套（豆包230 P0-①）"),
    "consistency_guard.py": ("必经", "复盘草稿引用坑库条数/未落地项与真相源已落地事实自相矛盾（豆包230 P0-③）"),
    "draft_dir_guard.py": ("备查", "复盘草稿双目录并存致成对校验只扫一处、漏记难查（豆包230 P2-⑦）"),
    "ledger_guard.sh": ("必经", "时间台账两仓追加黏行、放错位置、字段残缺"),
    "report_gate.sh": ("必经", "复盘第3段把办单流水账当整改、声称已落地却无写回证据"),
    "panorama_gate.sh": ("必经", "开工不报三单全景、收尾缺未完结状态卡"),
    "dispatch_guard.py": ("必经", "办单收尾漏答必答核对项（口述规则进硬规矩等）"),
    "exec_gate.py": ("必经", "开工门清单的机器执行段：JS语法/三引号换行、按钮白名单(按表单上下文判btn_submit，禁同名A空壳)、跨frame结果fail空、三账号标签在册check-tabs（229B五坑+230GF-42/44中段拦截）"),
    "captcha_gate.py": ("必经", "登录验证码地址唯一真相：probe实读ulogin.html img#Verify_codeImag的src、assert-url核路径前缀、verify核非空图（治GP-32重犯三刷空图）"),
    "confirm_text_gate.py": ("必经", "确认意见固定文案闸：开航前自查 tx_czqryj 固定「同意开航。」、航次会议 chj_yj_2 固定「已确认」，多一字即红拦填表（ZK-10/HY-10）"),
    "captcha_stop_gate.py": ("必经", "读码连错 2 次仍自动第 3 次猜、把阈值当额度用（GP-32/GF-118 读码停止闸，check 红即停手转人工）"),
    "fix_guard.py": ("必经", "汇报声称已落地 N 项整改但 fixes.json 无对应 key 真在真相源"),
    "login_count_gate.py": ("必经", "同一标签连登多账号互顶 token、登录往返次数失真"),
    "draft_data_guard.py": ("必经", "航次计划/航次会议正文、模板、风险描述与会议记录出现首/尾吃水具体数值（仅表头四栏除外，RG-NO-DRAFT-DATA）"),
    "shared_guard.py": ("必经", "公共仓路径写死单名、换端改名即断链或推错旧仓"),
    "rule_guard.sh": ("必经", "改规则后旧口径残留、同一规则多处并存"),
    # ---- 备查·纯工程/工具件（不挂办单必经路径） ----
    "gates_inventory_guard.py": ("备查", "本盘点闸：守住第50条，未登记拦截对象/备查件混入必经路径即红"),
    "crosscheck.py": ("备查", "改规则后跨文件口径一致性校验（sync_rules D 段，规则维护路径）"),
    "dual_write_parity.py": ("备查", "私有仓与公开仓对应文件双写一致性（含内容级，规则维护路径）"),
    "history_leak_scan.py": ("备查", "公开前历史实名/token 泄露扫描（发布路径）"),
    "gen_desens.py": ("备查", "从实名包机械生成脱敏包（改规则联动）"),
    "gen_crossplatform.py": ("备查", "一键生成跨平台通用包（改规则联动）"),
    "gen_rules.py": ("备查", "从 rules-source.json 生成现行参数卡"),
    "rules_loader.py": ("备查", "参数规则加载器（单点修改架构）"),
    "ship_config.py": ("必经", "船况配置表联动器：set-draft 快速改重载/空载四栏吃水；check 查未接线/残留硬编码/旧from_draft结构，改船况参数不联动即红（RG-SHIP-CONFIG-SINGLE-SOURCE）"),
    "memory_union.py": ("备查", "启动记忆按条款取并集合并器（防反向抹除）"),
    "lib_path.sh": ("备查", "统一路径解析库（换克隆路径不假红灯）"),
    "handoff_check.sh": ("备查", "新会话接手自检（五层保险＋钩子在位）"),
    "sync_rules.sh": ("备查", "改规则一键联动与全套自检"),
    "publish_assets.sh": ("备查", "纯双仓发布（脱敏包→shared、实名仓→vault）"),
    "auto_push.sh": ("备查", "开工补推未推改动（全绿才推）"),
    "collab_check.sh": ("备查", "第二账号接入核验"),
    "session_timing.py": ("备查", "会话真实耗时与登录次数取证"),
    "local_checklist.py": ("备查", "Dify 不可用时本地兜底出办单前清单"),
    "manual_lookup.py": ("备查", "按页码/章节检索平台操作手册纯文本"),
    "contract_probe.js": ("备查", "表单控件契约前置探针"),
    "doubao_route.sh": ("备查", "豆包专用路线判定（不改他助手 /root 口径）"),
    "prepare_public_repo.sh": ("备查", "共享仓改公开准备干净仓（方案A）"),
    "history_rewrite.sh": ("备查", "共享仓历史去敏重写（发布路径）"),
}

PASS_PATHS = ["preflight_gate.sh", "review_wrapup_gate.sh", "redline_gate.sh", "git-hooks/pre-push"]
GATE_RE = re.compile(r"\b([a-z0-9_]+(?:_gate|_guard))\.(?:sh|py)\b")
EXCUSE = ("无", "备查", "待定", "TBD", "—", "-", "")


def gate_files():
    return sorted(f for f in os.listdir(DIR)
                  if re.match(r"^[a-z0-9_]+_(gate|guard)\.(sh|py)$", f))


def used_in_pass_paths():
    """必经路径里实际引用到的、INVENTORY 中登记的脚本名（含 *_gate/*_guard 与备查工具件）。"""
    used = set()
    for p in PASS_PATHS:
        fp = os.path.join(DIR, p)
        if not os.path.isfile(fp):
            continue
        txt = open(fp, encoding="utf-8", errors="ignore").read()
        for name in INVENTORY:
            # 词边界匹配脚本名，避免 local_checklist.py 命中 local_checklist_gate.sh 之类
            if re.search(r"(?<![a-z0-9_])" + re.escape(name) + r"(?![a-z0-9_])", txt):
                used.add(name)
    return used


def check():
    errs = []
    files = gate_files()
    for f in files:
        if f not in INVENTORY:
            errs.append(f"未登记拦截对象：{f}（按第50条指不出拦截对象的纯工程件不许挂必经路径）")
            continue
        tier, why = INVENTORY[f]
        if tier not in ("必经", "备查"):
            errs.append(f"tier 非法：{f}={tier}")
        if (not why.strip()) or why.strip() in EXCUSE:
            errs.append(f"拦截对象为空/搪塞：{f}")
    used = used_in_pass_paths()
    for name in used:
        tier, why = INVENTORY.get(name, ("?", ""))
        if tier != "必经":
            errs.append(f"备查件混入办单必经路径：{name} 被 {'/'.join(PASS_PATHS)} 调用，须降级或补拦截对象")
    return errs, files, used


def report():
    errs, files, used = check()
    out = ["# 闸门拦截对象盘点（总纲第 50 条）", "",
           "> 机器生成：`python3 gates_inventory_guard.py --report`。必经＝挂办单必经路径；备查＝纯工程/工具件，不挂办单必经路径。", "",
           "| 闸门 | 层级 | 拦截哪类办单错误 / 备查用途 |", "|---|---|---|"]
    for f in files:
        tier, why = INVENTORY[f]
        out.append(f"| `{f}` | {tier} | {why} |")
    for f in sorted(set(INVENTORY) - set(files)):
        tier, why = INVENTORY[f]
        out.append(f"| `{f}` | {tier}（本沙箱无此件） | {why} |")
    out += ["", f"合计 {len(files)} 道闸：必经 {sum(1 for f in files if INVENTORY.get(f, ('',))[0]=='必经')}、"
            f"备查 {sum(1 for f in files if INVENTORY.get(f, ('',))[0]=='备查')}；"
            f"校验 {'通过' if not errs else '失败'}。"]
    return "\n".join(out)


def selftest():
    # 反例1：未登记的新闸 → 红
    fake = os.path.join(DIR, "_tmp_unlisted_guard.py")
    open(fake, "w").write("# tmp\n")
    try:
        e, _, _ = check()
        assert any("未登记拦截对象：_tmp_unlisted_guard.py" in x for x in e), "反例1 未拦住未登记闸"
    finally:
        os.remove(fake)
    # 反例2：备查件被塞进必经路径 → 红
    old = INVENTORY["local_checklist.py"]
    INVENTORY["local_checklist.py"] = ("备查", "本地兜底出表")
    # 临时在 review_wrapup_gate.sh 文案里加引用会被 used_in_pass_paths 捕捉
    rp = os.path.join(DIR, "review_wrapup_gate.sh")
    txt = open(rp, encoding="utf-8").read()
    open(rp, "w", encoding="utf-8").write(txt + "\n# local_checklist.py\n")
    try:
        e, _, _ = check()
        assert any("备查件混入办单必经路径：local_checklist.py" in x for x in e), "反例2 未拦住备查混入"
    finally:
        open(rp, "w", encoding="utf-8").write(txt)
        INVENTORY["local_checklist.py"] = old
    # 正例：恢复后全绿
    e, _, _ = check()
    assert not e, f"正例未全绿：{e}"
    print("SELFTEST PASS")
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    if "--selftest" in a:
        sys.exit(selftest())
    if "--report" in a:
        print(report())
        sys.exit(0)
    errs, files, used = check()
    print(f"=== 闸门拦截对象盘点（第50条）：本沙箱 {len(files)} 道闸 ===")
    if errs:
        for e in errs:
            print("  ❌ " + e)
        sys.exit(1)
    print(f"  ✅ 全部 {len(files)} 道闸已登记拦截对象；必经路径 {len(used)} 道闸均为「必经」级，无备查件混入")
    sys.exit(0)
