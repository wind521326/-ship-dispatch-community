#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""办单前清单 · 本地兜底出表（豆包出品，2026-12-23 船长「做」定；通用路线，任何 AI 助手可走）
用途：Dify 不可用（NO_DOCKER／无 Key／调用失败）时，不让开工门第⑤之二空转——
      直接读本船坑库对应篇＋通用机制坑，按本轮任务动作词筛出该核的条目，出成一页清单。
边界：只在 dify_checklist_gate.sh 的「非 READY」分支被调用，READY 时仍走 Dify 工作流，
      不改 Dify 默认行为（守卫式分支，见经验 shared-script-guarded-route）。
用法：python3 local_checklist.py <doc_type> <任务名> <坑库目录> <SKILL.md> <落盘目录> <stamp>
输出：stdout 一行 "OK<TAB>命中数<TAB>清单路径"；失败 "FAIL<TAB>原因"
"""
import os
import re
import sys

# 单据类型 → 坑库篇目（与 dify_checklist_gate.sh 的 DOC_TYPES 同口径）
# 其他单据名：本轮单据不是它，条目里却主谈它 → 降权（防"航次计划篇里混着自查/指令的坑"拉进噪音）
OTHER_DOCS = ["开航前自查", "航次指令", "航次会议", "应急演习", "应急训练", "月度维护", "进出港报告"]

DOC2MUST = {
    "航次会议": "航次会议.md",
    "航次计划": "航次计划.md",
    "船舶开航前自查": "开航前自查.md",
    "应急训练与演习": "应急演习.md",
    "月度维护保养": "月度维护.md",
    "其他非常规任务": "其他.md",
}

DOC2PIT = {
    "航次会议": ["航次会议.md"],
    "航次计划": ["航次计划.md"],
    "船舶开航前自查": ["开航前自查.md"],
    "应急训练与演习": ["应急演习.md"],
    "月度维护保养": ["月度维护.md"],
    "其他非常规任务": ["规则与复盘坑.md"],
}
# 动作词库：任务名命中哪些词，就认为本轮涉及哪些动作
ACTIONS = ["登录", "验证码", "填表", "填写", "保存", "发起", "提交", "确认", "审批", "作废",
           "上传", "巡查", "代点", "回读", "读单", "开会", "会议", "自查", "维护", "演习",
           "报告", "导出", "下载"]


# 动作同义词：任务名说"代点"，坑里写的是"船长确认/参与人确认"，不同词就漏命中
SYN = {
    "代点": ["船长确认", "参与人确认", "编制人确认", "审批"],
    "巡查": ["列表", "首页", "巡检"],
    "登录": ["验证码", "token", "重登"],
    "发起": ["提交审核", "编制人确认"],
    "提交": ["提交审核", "保存"],
    "作废": ["申请作废", "txtzfly"],
    "自查": ["不适用", "检查项"],
    "会议": ["航前会议", "签到"],
}


def pick_actions(task):
    """返回 (强词, 强词+同义词展开)"""
    hit = [w for w in ACTIONS if w in task] or ["确认", "提交"]
    exp = list(hit)
    for w in hit:
        exp += SYN.get(w, [])
    return hit, list(dict.fromkeys(exp))


# 通用登录段：任何单据、任何账号都要过登录这道关，无条件并入必列项
# （GP-32／GP-31 联动：动态筛靠任务名关键词，任务名叫"229B开航前自查"就永远命不中登录坑）
GLOBAL_MUST = ["_通用登录.md"]


def load_must(dt, pitdir):
    """必列项（复盘中补的漏点，永久置顶，不受关键词筛选影响）
    顺序：通用登录段在前（每单必看），单据必列项在后"""
    base = os.path.join(pitdir, "..", "checklists", "必列项")
    out = []
    for fn in GLOBAL_MUST + [DOC2MUST.get(dt, "其他.md")]:
        try:
            for line in open(os.path.join(base, fn), encoding="utf-8", errors="replace"):
                t = line.strip()
                if t.startswith("- ["):
                    out.append(t.lstrip("- ").strip())
        except Exception:
            pass
    return list(dict.fromkeys(out))


def parse_pitfalls(path):
    """按 '### ' 切条：返回 [(编号, 标题, 正文)]"""
    try:
        txt = open(path, encoding="utf-8", errors="replace").read()
    except Exception:
        return []
    out = []
    for blk in re.split(r"\n(?=###\s)", txt):
        m = re.match(r"###\s+(.+?)\s*$", blk.strip().split("\n")[0])
        if not m:
            continue
        head = m.group(1)
        mid = re.match(r"([A-Z]{2}-\d+|[A-Z]{1,3}\d{2,3})\s*[：:、]?\s*(.*)", head)
        code = mid.group(1) if mid else head[:8]
        title = (mid.group(2) if mid and mid.group(2) else head).strip()
        out.append((code, title, blk))
    return out


def one_line(blk, prefer=("正解", "对策", "现象", "后果")):
    """从条目正文里取一句最有用的话"""
    for key in prefer:
        m = re.search(r"\*\*" + key + r"\*\*[：:]\s*(.+)", blk)
        if m:
            s = m.group(1).strip()
            return re.sub(r"\s+", " ", s)[:110]
    for line in blk.split("\n")[1:]:
        s = line.strip("- *")
        if len(s) > 12:
            return re.sub(r"\s+", " ", s)[:110]
    return ""


def score(blk, title, wide, self_doc=""):
    """标题命中强词=3，正文命中强词=2，标题命中其他动作词=1；入选门槛 3（防"确认层"这类正文偶现词误拉）"""
    s = 0
    for a in wide:
        if a in title:
            s += 3
        elif blk.count(a) >= 2:
            s += 2
    others = [w for w in ACTIONS if w not in wide]
    for a in others:
        if a in title:
            s += 1
    for od in OTHER_DOCS:
        if od in title and od not in self_doc:
            s -= 3
        elif od in blk and od not in self_doc and od not in title:
            s -= 1
    return s


# ★覆盖关系过滤与编号去重（豆包230评估 P1-⑥，2026-12-24）：
#   230 清单「本单红线」段把被覆盖的旧句与新句并列（如"凡涉及文字…"旧句与已被
#   "覆盖本条下半句/旧句含审批已废止"取代的新句同时输出），且 [:110] 硬截半句、
#   一个读码编号复用于三条规则。根因＝清单生成器未按覆盖关系过滤旧句、编号未去重、
#   按字符硬截断。以下三函数即强制执行点。
COVER_MARK = ("覆盖", "更正", "废止", "已废止", "旧口径", "旧句", "不再")


def _topic_sig(t):
    """主题签名：去括号说明/日期/粗体/引号，取前 16 字（同主题新旧句签名相同）。"""
    s = re.sub(r"（[^）]*）|\([^)]*\)", "", t)
    s = re.sub(r"\*\*|`|\"|“|”|'|" + r"\d{4}-\d{2}-\d{2}", "", s)
    return re.sub(r"\s+", "", s)[:16]


def _last_date(t):
    ds = re.findall(r"(20\d{2})-(\d{2})-(\d{2})", t)
    return max(ds) if ds else ("0000", "00", "00")


def _trim_sentence(t, limit=150):
    """按句读截断，禁 [:110] 硬切半句或留悬挂引号。"""
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) <= limit:
        return t
    cut = -1
    for end in ("。", "；", "！", "?", "？"):
        p = t.find(end, 60)
        if 0 < p <= limit:
            cut = p + 1
    return (t[:cut] if cut > 0 else t[:limit]).rstrip("“（(：:，,")


def filter_redlines(raw_lines):
    """按覆盖关系过滤旧句、同主题去重、编号去重。返回过滤后的红线行列表。"""
    cleaned = []
    for line in raw_lines:
        t = _trim_sentence(line)
        if t and t not in cleaned:
            cleaned.append(t)
    # 同主题分组：保留「含覆盖/更正声明」或「日期最新」的一条，剔除被覆盖旧句
    groups = {}
    for t in cleaned:
        groups.setdefault(_topic_sig(t), []).append(t)
    kept = []
    for sig, items in groups.items():
        if len(items) == 1:
            kept.append(items[0]); continue
        # 优先含覆盖/更正声明者，其次日期最新者
        def rank(x):
            return (int(any(m in x for m in COVER_MARK)), _last_date(x))
        kept.append(max(items, key=rank))
    # 编号去重：同一读码编号（如 GF-32 / GP-17）只保留一条
    seen_codes, dedup = set(), []
    for t in kept:
        codes = re.findall(r"\b[A-Z]{1,3}-\d+\b", t)
        if codes and codes[0] in seen_codes:
            continue
        if codes:
            seen_codes.add(codes[0])
        dedup.append(t)
    return dedup


def selftest():
    """红绿双向：验证被覆盖旧句剔除、编号去重、禁硬截半句。"""
    raw = [
        "航次计划内容不再先发用户核对（2026-11-29 用户定，覆盖本条下半句）**：文字一律由脚本直接填，不要先成稿发给用户看、不要等“可以”再填。",
        "凡涉及文字（航次指令内容、审批意见），一律先发给用户看；用户明确说“提交/发起/可以”才点。（旧句含“审批”已废止：船长审批自 2026-12-16 起按报航次号办理）",
        "口令口径（2026-12-07 用户更正，覆盖此前旧口径）**：用户回 0 或 7 = 继续往下走。",
        "凡涉及文字（航次指令内容、审批意见），一律先发给用户看；用户明确说“提交/发起/可以”才点“发起”“接收”“确认”“审批”。**",
        "未经用户明确指令不得提交任何单据；出错要返工时先问清用“回退”还是“作废”。",
        "口令口径（旧句）：用户回 0 仅知情、不算放行。",
    ]
    got = filter_redlines(raw)
    ok = True
    dup_old = [x for x in got if "才点“发起”“接收”“确认”“审批”" in x]
    if dup_old:
        print("❌ selftest 失败：被覆盖的『凡涉及文字』旧句未剔除"); ok = False
    else:
        print("✅ 反例1（被覆盖旧句）→ 剔除")
    if sum(1 for x in got if x.startswith("凡涉及文字")) != 1:
        print("❌ selftest 失败：同主题未去重"); ok = False
    else:
        print("✅ 正例1（同主题新旧句）→ 只留含覆盖/废止声明的新句")
    if any(x.endswith("“") or x.endswith("（") for x in got):
        print("❌ selftest 失败：硬截断留悬挂符号"); ok = False
    else:
        print("✅ 正例2（按句读截断）→ 无悬挂引号/半句")
    codes = [c for x in got for c in re.findall(r"\b[A-Z]{1,3}-\d+\b", x)]
    if len(codes) != len(set(codes)):
        print("❌ selftest 失败：编号未去重"); ok = False
    else:
        print("✅ 正例3（编号去重）→ 无重复编号")
    print("SELFTEST %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def main():
    if len(sys.argv) >= 2 and sys.argv[1] == "--selftest":
        sys.exit(selftest())
    if len(sys.argv) < 7:
        print("FAIL\t用法错")
        return
    dt, task, pitdir, skillmd, outdir, stamp = sys.argv[1:7]
    acts, wide = pick_actions(task)
    files = DOC2PIT.get(dt, ["规则与复盘坑.md"]) + ["通用-平台机制坑.md"]
    items, total, scanned = [], 0, []
    for fn in files:
        p = os.path.join(pitdir, fn)
        rows = parse_pitfalls(p)
        if rows:
            scanned.append("%s(%d条)" % (fn.replace(".md", ""), len(rows)))
        total += len(rows)
        for code, title, blk in rows:
            s = score(blk, title, wide, dt)
            if s >= 3:
                items.append((s, code, title, one_line(blk)))
    # 必列项里已置顶的编号，不再在"坑库命中"里重复出现
    must_list = load_must(dt, pitdir)
    must_codes = set(re.findall(r"\[([A-Z]{2}-\d+)", " ".join(must_list)))
    items = [it for it in items if it[1] not in must_codes]
    items.sort(key=lambda x: -x[0])
    items = items[:6]

    redlines = []
    try:
        st = open(skillmd, encoding="utf-8", errors="replace").read()
        # 取「确认点与纪律」「红线」这类纪律段的条目，比正文 ★ 说明条更贴办单
        seg = ""
        for m in re.finditer(r"\n##\s*([^\n]+)\n", st):
            if re.search(r"纪律|红线|停手|禁止|确认点", m.group(1)):
                start = m.end()
                nxt = re.search(r"\n##\s", st[start:])
                seg = st[start:start + (nxt.start() if nxt else 3000)]
                break
        body = seg or st
        raw_red = []
        for line in body.split("\n"):
            t = line.strip()
            if t.startswith(("- ", "* ", "1.", "2.", "3.", "4.", "5.")) and len(t) > 10:
                t = t.lstrip("-*0123456789. ").strip()
                if "坑库入口" in t or "两个视图" in t:
                    continue
                raw_red.append(t)
        # P1-⑥：按覆盖关系过滤旧句、同主题/编号去重、禁硬截半句
        redlines = filter_redlines(raw_red)[:6]
    except Exception:
        pass

    L = []
    L.append("# 办单前清单（本地兜底 · 豆包出品）")
    L.append("")
    L.append("- 任务：%s" % task)
    L.append("- 单据类型：%s" % dt)
    L.append("- 生成：%s｜来源：本地坑库筛选（Dify 不可用，按守卫式分支兜底；豆包出品，任何助手可复用）" % stamp)
    L.append("- 动作词：%s（含同义词展开）" % "、".join(wide))
    L.append("- 命中：必列 %d 条＋动态 %d 条／扫描 %d 条（%s）" % (len(must_list), len(items), total, "，".join(scanned) or "无"))
    L.append("")
    must = must_list
    L.append("## 必列项（复盘中补的漏点 · 永久置顶 · 维护：豆包）")
    if must:
        for m in must:
            L.append("- %s" % m)
    else:
        L.append("- 暂无（本轮起按复盘补入）")
    L.append("")
    L.append("## 坑库命中")
    if items:
        for s, code, title, tip in items:
            L.append("- **%s** %s" % (code, title[:70]))
            if tip:
                L.append("  - 要点：%s" % tip)
    else:
        L.append("- 坑库暂无命中（本篇与通用机制坑均未匹配本轮动作词）")
    L.append("")
    L.append("## 本单红线（SKILL.md ★条款）")
    if redlines:
        for r in redlines:
            L.append("- %s" % r)
    else:
        L.append("- SKILL.md 未取到 ★条款，按总纲 §3 写作红线通用核对")
    L.append("")

    path = ""
    try:
        if outdir:
            os.makedirs(outdir, exist_ok=True)
            stamp = stamp.lstrip("/") or "stamp"
            safe = "".join(c for c in task if c.isalnum() or c in "-_")[:40] or "task"
            path = os.path.join(outdir, "%s-%s.checklist.md" % (stamp, safe))
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(L) + "\n")
    except Exception:
        path = ""
    print("OK\t%d\t%s" % (len(must_list) + len(items), path))


if __name__ == "__main__":
    main()
