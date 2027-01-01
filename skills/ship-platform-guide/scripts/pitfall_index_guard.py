#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""坑库机械闸门（pitfall_index_guard.py）

★为什么要有这个闸门（2026-12-22 用户"共有仓的坑越来越多，你有没有整理归类好？
下次办单前能不能读到相关单子的坑和技能？不要把这些放在共有仓里当摆设。规则有，
就是没执行。老这样是不行的"追问后立）：

坑此前散在 4 处（README 第二节大段条款 + 3 个独立坑文件），**没有按单据归类**，
且**办单开工门一个坑文件都不读** ⇒ 坑再多也只是"当摆设"。整改后建了
`community/pitfalls/` 按单据分篇的坑库，但**新机制必须有强制执行点**，否则重蹈
"规则有、闸门有、没有执行点 ⇒ 照踩"的覆辙。

本闸门守三条线：
  ① **结构线**：坑库目录存在、索引 README 与实际篇目一致、编号唯一、每条含
     「现象/根因/正解」三要素、每个单据都有对应篇目、落点文件真实存在。
  ② **执行线**：`preflight_gate.sh` 里**确实**接了"读坑"这一步（grep 实证），
     且 `read_order_gate.sh` 认 `read:shared:pitfalls/` 这种记录格式——
     防止有人把读坑那步删了，坑库又变摆设。
  ③ **防漂移线**：本船私有坑库（若有）与共有仓坑库篇目名对得上，
     不允许私有侧与共有侧各写各的。

用法：
  python3 pitfall_index_guard.py            # 校验（退出码 0=全绿，1=有红灯）
  python3 pitfall_index_guard.py --selftest  # 自检闸门本身有效（挂进 sync_rules E 段）
"""
import os
import re
import sys
import json

# ── 坑库定位（不写死船名／仓名，自动探测）────────────────────────────
# ★跨平台（2027-01-01 Windows/Git Bash 补）：Windows 没有 Linux 的 /workspace，
#   在 /workspace 之外再按「脚本位置上溯 6 层」找两仓同放的父目录（如 D:\昌汇688）。
def _cand_bases():
    bases = ["/workspace", os.path.expanduser("~")]
    try:
        p = os.path.dirname(os.path.abspath(__file__))
        for _ in range(6):
            p = os.path.dirname(p)
            if not p or p in bases:
                continue
            bases.append(p)
    except Exception:
        pass
    return bases


def _find_community():
    for env in ("PFG_COMMUNITY",):
        v = os.environ.get(env)
        if v and os.path.isdir(os.path.join(v, "community", "pitfalls")):
            return v
    for base in _cand_bases():
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base)):
            d = os.path.join(base, name)
            if os.path.isdir(os.path.join(d, "community", "pitfalls")):
                return d
    return None


def _find_vault():
    v = os.environ.get("PFG_VAULT")
    if v and os.path.isdir(v):
        return v
    for base in _cand_bases():
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base)):
            d = os.path.join(base, name)
            if not os.path.isdir(os.path.join(d, ".git")):
                continue
            for sub in sorted(os.listdir(d)):
                if os.path.isfile(os.path.join(d, sub, "00-规则总纲.md")):
                    return d
    return None


# 每个单据必须有一篇坑。key＝技能名片段，value＝坑库篇目名
REQUIRED_TOPICS = [
    ("voyage-plan", "航次计划.md", "VP"),
    ("pre-voyage-meeting", "航次会议.md", "HY"),
    ("pre-departure-selfcheck", "开航前自查.md", "ZK"),
    ("monthly-maintenance", "月度维护.md", "YP"),
    ("emergency-drill", "应急演习.md", "YJ"),
    ("port-report", "进出港报告.md", "KB"),
]
# 通用篇（任何单据都必读）＋专题篇（不属单据但必须有）
ALWAYS_TOPICS = [
    ("通用-平台机制坑.md", "GP"),
    ("规则与复盘坑.md", "GF"),
    ("脱敏与还原.md", "TM"),
    ("飞轮与备份.md", "FL"),
]

ENTRY_RE = re.compile(r"^###\s+([A-Z]{2})-(\d{2,4})\s+(.+?)\s*$")
FIELD_RE = {
    "现象": re.compile(r"^\s*[-*]\s*\*\*现象\*\*\s*[:：]\s*(.+)$"),
    "根因": re.compile(r"^\s*[-*]\s*\*\*根因\*\*\s*[:：]\s*(.+)$"),
    "正解": re.compile(r"^\s*[-*]\s*\*\*正解\*\*\s*[:：]\s*(.+)$"),
    "落点": re.compile(r"^\s*[-*]\s*\*\*落点\*\*\s*[:：]\s*(.+)$"),
}


class Report(object):
    def __init__(self):
        self.errors = []
        self.checks = 0

    def ok(self, msg):
        self.checks += 1
        print("  ✅ " + msg)

    def bad(self, msg):
        self.checks += 1
        self.errors.append(msg)
        print("  ❌ " + msg)

    def note(self, msg):
        print("  · " + msg)


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        return "<<读取失败:%s>>" % e


def parse_entries(text, topic_file, rep):
    """解析一篇坑文件的条目，返回 [(编号, 标题, 字段dict, 行号)]，并就地校验三要素。"""
    entries = []
    cur = None
    lines = text.splitlines()
    for i, ln in enumerate(lines, 1):
        m = ENTRY_RE.match(ln)
        if m:
            if cur:
                entries.append(cur)
            cur = {"no": "%s-%s" % (m.group(1), m.group(2)),
                   "title": m.group(3),
                   "prefix": m.group(1),
                   "fields": {},
                   "line": i,
                   "file": topic_file}
            continue
        if cur is None:
            continue
        for key, rx in FIELD_RE.items():
            fm = rx.match(ln)
            if fm:
                cur["fields"][key] = fm.group(1).strip()
                break
    if cur:
        entries.append(cur)
    return entries


def check_structure(rep):
    comm = _find_community()
    if not comm:
        rep.bad("找不到坑库目录（community/pitfalls）—— 坑库缺失＝踩过的坑没沉淀，下次照踩")
        return None
    pdir = os.path.join(comm, "community", "pitfalls")
    rep.ok("坑库目录就位：%s" % pdir)

    # 索引 README 必须存在
    idx = os.path.join(pdir, "README.md")
    if not os.path.isfile(idx):
        rep.bad("坑库缺索引 README.md（没有索引＝没人知道该读哪篇）")
    else:
        rep.ok("索引 README.md 存在")

    all_nos = {}
    total = 0
    per_topic = {}

    # ① 必备篇目齐全
    topics = [(f, p) for _, f, p in REQUIRED_TOPICS] + [(f, p) for f, p in ALWAYS_TOPICS]
    for fname, prefix in topics:
        path = os.path.join(pdir, fname)
        if not os.path.isfile(path):
            rep.bad("必备坑篇缺失：%s（%s 类）" % (fname, prefix))
            continue
        text = _read(path)
        entries = parse_entries(text, fname, rep)
        per_topic[fname] = entries
        total += len(entries)
        if not entries:
            rep.bad("坑篇 %s 无有效条目（编号形如 %s-01）" % (fname, prefix))
            continue
        # 编号前缀正确
        badpf = [e["no"] for e in entries if e["prefix"] != prefix]
        if badpf:
            rep.bad("坑篇 %s 编号前缀不符（应为 %s）：%s" % (fname, prefix, ", ".join(badpf[:5])))
        else:
            rep.ok("坑篇 %s：%d 条，编号前缀 %s 正确" % (fname, len(entries), prefix))
        # 编号唯一
        for e in entries:
            if e["no"] in all_nos:
                rep.bad("坑编号重复：%s（%s 与 %s 同号）" % (e["no"], all_nos[e["no"]], e["file"]))
            else:
                all_nos[e["no"]] = e["file"]
        # 三要素齐全（现象/根因/正解）——只有现象没有正解＝没沉淀
        for e in entries:
            missing = [k for k in ("现象", "根因", "正解") if not e["fields"].get(k)]
            if missing:
                rep.bad("%s（%s 第%d行）缺三要素：%s" % (e["no"], e["file"], e["line"], "、".join(missing)))
        # 落点字段
        for e in entries:
            if not e["fields"].get("落点"):
                rep.bad("%s（%s）缺「落点」字段（坑的正解必须固化在某个文件里）" % (e["no"], e["file"]))

    # ② 索引 README 与实际篇目一致
    if os.path.isfile(idx):
        itext = _read(idx)
        for fname, entries in per_topic.items():
            if fname not in itext:
                rep.bad("索引 README.md 未提及坑篇 %s" % fname)
            else:
                # 索引里写的条数应与实际一致（行尾最后一个数字格＝条数；
                # 2026-12-22 起索引多了一列「来源场景」，故不能写死取第3格）
                row = None
                for ln in itext.split("\n"):
                    if fname in ln and ln.lstrip().startswith("|"):
                        row = ln
                        break
                if row:
                    cells = [c.strip() for c in row.strip().strip("|").split("|")]
                    nums = [c for c in cells if re.fullmatch(r"\d+", c)]
                    if not nums:
                        rep.bad("索引 README.md 里 %s 所在行找不到条数数字列" % fname)
                    else:
                        claimed = int(nums[-1])
                        if claimed != len(entries):
                            rep.bad("索引 README.md 里 %s 标注 %d 条，实际 %d 条（条数对不上）"
                                    % (fname, claimed, len(entries)))
                        else:
                            rep.ok("索引条数一致：%s = %d 条" % (fname, len(entries)))
                else:
                    rep.bad("索引 README.md 里 %s 所在表格行找不到（无法核对条数）" % fname)
        # 索引应声明总数（★GF-30 2026-12-23：原正则只认 `**共 N 条**`，
        # 而真索引写的是 `**共 N 条。**`（句号在粗体内）⇒ 匹配失败且无 else 红灯＝静默放行，
        # 总数写 97、实际 106 也报全绿。现放宽标点并补 else 红灯，禁"匹配不上就当没事"。）
        m = re.search(r"\*\*共\s*(\d+)\s*条[。.、]?\s*\*\*", itext)
        if not m:
            rep.bad("索引 README.md 找不到「**共 N 条。**」总数声明行（无法核对总数，禁止静默放行）")
        elif int(m.group(1)) != total:
            rep.bad("索引 README.md 声明总数 %s，实际 %d 条" % (m.group(1), total))
        else:
            rep.ok("索引声明总数 %d 条，与实际一致" % total)

    # ③ 技能文件须有坑库入口指针（否则助手不知道去哪儿读坑）
    comm_skills = os.path.join(comm, "skills")
    if os.path.isdir(comm_skills):
        for frag, fname, _ in REQUIRED_TOPICS:
            hit = False
            for sk in sorted(os.listdir(comm_skills)):
                skmd = os.path.join(comm_skills, sk, "SKILL.md")
                if not os.path.isfile(skmd):
                    continue
                if frag in sk and ("pitfalls/" + fname) in _read(skmd):
                    hit = True
                    break
            if not hit:
                rep.bad("技能 %s 的 SKILL.md 里没有坑库入口指针（pitfalls/%s）" % (frag, fname))

        # ③b 平台指南（跨全部单据的通用机制坑正主）必须有通用篇入口指针
        #     ——2026-12-22 用户「私有仓的坑归类整理了吗」核查时查出：
        #     platform-guide 内联 28 处四要素坑却没有指针 ⇒ 通用坑读不到，坑库等于摆设。
        pg_hit = False
        for sk in sorted(os.listdir(comm_skills)):
            if "platform-guide" not in sk:
                continue
            skmd = os.path.join(comm_skills, sk, "SKILL.md")
            if os.path.isfile(skmd) and ("pitfalls/通用-平台机制坑.md") in _read(skmd):
                pg_hit = True
                break
        if not pg_hit:
            rep.bad("技能 platform-guide 的 SKILL.md 里没有通用篇入口指针"
                    "（pitfalls/通用-平台机制坑.md）——跨单据通用坑读不到，坑库等于摆设")

        # ③c 正文内联坑必须带坑库编号标注（正文与坑库双向可查，防两处漂移）
        #     ——判定：正文里出现「坑库 `XX-NN`」标注，且该编号在坑库中真实存在。
        known_nos = set(all_nos)
        for sk in sorted(os.listdir(comm_skills)):
            skmd = os.path.join(comm_skills, sk, "SKILL.md")
            if not os.path.isfile(skmd):
                continue
            stext = _read(skmd)
            for ref in re.findall(r"坑库\s*`([A-Z]{2}-\d{2,4})`", stext):
                if ref not in known_nos:
                    rep.bad("技能 %s 的 SKILL.md 里引用了不存在的坑编号 %s（坑库中查无此条）"
                            % (sk, ref))

    # ④ 来源场景线（2026-12-22 用户「这个是我让助手改代码时，产生的坑。它是在手机上办另外业务的。
    #    不是我们在网站平台办单的」口述后立，总纲 §7.5 第39条第③款）：
    #    每个坑篇必须写清来源场景三要素（系统／登录态、终端、谁办）——来源不明＝下次误读风险。
    for fname, entries in per_topic.items():
        path = os.path.join(pdir, fname)
        if not os.path.isfile(path):
            continue
        text = _read(path)
        if "来源场景" not in text:
            rep.bad("坑篇 %s 未写「来源场景」三要素（系统／登录态＋终端＋谁办）——"
                    "来源不明的坑会被误读成别的系统的坑（总纲第39条）" % fname)
        else:
            rep.ok("坑篇 %s 已写来源场景三要素" % fname)

    # ⑤ 索引必须带「来源场景」列（否则读者无法判断某篇能不能套用本平台）
    if os.path.isfile(idx):
        itext = _read(idx)
        if "来源场景" not in itext.split("\n")[0] + itext:
            rep.bad("索引 README.md 缺「来源场景」列（读者无法判断哪篇坑能套用本平台）")
        else:
            rep.ok("索引 README.md 已带「来源场景」列")

    # ⑥ 索引 README 的格式示例不许用真坑编号（2026-12-22 用户
    #    「为什么要下一轮处理？不处理会怎么样？」追问后立）
    #    ——现象：索引里那段 ```markdown 格式示例写的是 `### GP-01 标题（一句话说清坑是什么）`，
    #    而 GP-01 在坑库里**已经是一条真坑**。后果有两条：① 人工/脚本统计条数时把示例
    #    当成一条真坑（本轮实测回读 62、实际 61）；② 读者以为索引里多一条坑、与真 GP-01
    #    编号撞车。**根因＝示例与实体同处一个"### XX-NN"标题形态，而闸门只查坑篇不查索引**。
    #    正解：格式示例一律用占位符 `XX-NN`；本校验线扫索引 README 里的 `### XX-NN` 行，
    #    命中**真编号**即红灯（占位符 XX-NN 不命中，因为它的编号段不是数字）。
    if os.path.isfile(idx):
        itext = _read(idx)
        bad_example = []
        for ln in itext.split("\n"):
            m = re.match(r"^###\s+([A-Z]{2})-(\d{2,4})\s", ln.strip())
            if m:
                no = "%s-%s" % (m.group(1), m.group(2))
                if no in all_nos:
                    bad_example.append(no)
        if bad_example:
            rep.bad("索引 README.md 的格式示例用了真坑编号（%s）——示例必须写占位符 XX-NN，"
                    "否则统计条数会把示例当一条坑、且与真坑编号撞车"
                    % ", ".join(sorted(set(bad_example))))
        else:
            rep.ok("索引 README.md 格式示例未撞真坑编号（示例用占位符）")

    return {"comm": comm, "pdir": pdir, "total": total, "per_topic": per_topic, "all_nos": all_nos}


def check_execution(rep, info):
    """执行线：开工门必须真的接了读坑这一步。"""
    comm = info["comm"] if info else None
    vault = _find_vault()
    scripts = []
    for root in (vault, comm):
        if not root:
            continue
        for dp, dns, fns in os.walk(root):
            dns[:] = [d for d in dns if d not in (".git", "__pycache__", "node_modules")]
            for fn in fns:
                if fn == "preflight_gate.sh":
                    scripts.append(os.path.join(dp, fn))
    if not scripts:
        rep.bad("找不到 preflight_gate.sh —— 办单开工门缺失，读坑无强制执行点")
        return
    hit = False
    for s in scripts:
        t = _read(s)
        if "community/pitfalls" in t and ("read:shared:pitfalls/" in t) and ("通用-平台机制坑.md" in t):
            hit = True
            break
    if hit:
        rep.ok("开工门已接读坑步骤（community/pitfalls + read:shared:pitfalls/ 记录）")
    else:
        rep.bad("开工门里查不到读坑步骤（community/pitfalls / read:shared:pitfalls/）——"
                "读坑一旦没接进开门流程，坑库又变摆设")

    # read_order_gate 必须认 read:shared:pitfalls/ 记录格式
    rog_hit = False
    for root in (vault, comm):
        if not root:
            continue
        for dp, dns, fns in os.walk(root):
            dns[:] = [d for d in dns if d not in (".git", "__pycache__")]
            for fn in fns:
                if fn == "read_order_gate.sh":
                    if "read:shared:" in _read(os.path.join(dp, fn)):
                        rog_hit = True
    if rog_hit:
        rep.ok("read_order_gate 认 read:shared:* 记录格式（坑库读取可入顺序判定）")
    else:
        rep.bad("read_order_gate.sh 不认 read:shared:* 记录格式 —— 坑库读取无法进顺序判定")


def check_mirror(rep, info):
    """防漂移线：私有侧坑库**脱敏后**须与共有侧坑库逐字一致，不许各写各的。
    私有侧是实名真相源、共有侧是脱敏产物，故比对前按 gen_desens 口径脱敏私有侧；
    无 gen_desens 的仓（如纯公开仓侧）跳过，由私有仓侧执行本校验。"""
    vault = _find_vault()
    if not vault:
        return
    # 动态载入脱敏口径（与本仓发布链路同源，不写死任何实名）
    desensitize = None
    try:
        _here = os.path.dirname(os.path.abspath(__file__))
        if os.path.isfile(os.path.join(_here, "gen_desens.py")):
            sys.path.insert(0, _here)
            import gen_desens as _gd
            desensitize = _gd.desensitize
    except Exception:
        desensitize = None
    if desensitize is None:
        rep.ok("镜像比对跳过：本侧无 gen_desens.py（由私有仓侧执行脱敏后比对）")
        return
    mirrors = []
    for dp, dns, fns in os.walk(vault):
        dns[:] = [d for d in dns if d not in (".git", "__pycache__", "node_modules")]
        if os.path.basename(dp) == "pitfalls":
            mirrors.append(dp)
    if not mirrors:
        rep.bad("私有仓无坑库镜像（references/pitfalls/）—— 坑只有共有侧一份，"
                "fix_guard 核不到、真相源侧看不到，下次接手读不到")
        return
    comm_pdir = info["pdir"] if info else None
    for m in mirrors:
        comm_names = set(os.listdir(comm_pdir)) if comm_pdir and os.path.isdir(comm_pdir) else set()
        for fn in sorted(os.listdir(m)):
            if fn.startswith("."):
                continue
            if comm_names and fn not in comm_names:
                rep.bad("私有侧坑篇 %s 在共有侧没有同名篇（两侧各写各的＝必漂移）" % fn)
                continue
            if not comm_pdir or fn not in comm_names:
                continue
            a = desensitize(_read(os.path.join(m, fn)))
            b = _read(os.path.join(comm_pdir, fn))
            if a == b:
                rep.ok("镜像一致：%s（私有侧脱敏后＝共有侧，逐字相同）" % fn)
            else:
                rep.bad("镜像内容不一致：%s（私有侧脱敏后 %d 字节 ≠ 共有侧 %d 字节）——"
                        "两侧各改各的＝坑库必然漂移，核验哪份都说不清"
                        % (fn, len(a), len(b)))


# 防漂移线④：闸门脚本自身在两仓必须是同一版本（2026-12-22 用户
# 「为什么要下一轮处理？不处理会怎么样？」追问时实测查出）：
#   私有仓的闸门加了校验线③b③c与来源场景线，**共有仓那份却还是旧版**——
#   旧版的索引条数核对正则只认三列，而索引早已多出「来源场景」列，
#   结果 10 篇的条数核对**全部静默跳过**（旧代码 `if m:` 无 else 红灯），
#   却照样报"25 项全绿"。**这正是本项目的老病：规则有、闸门有、没有强制执行点。**
#   本校验线把"闸门脚本版本"本身纳入机器核验：私有仓改了不共有 ⇒ 红灯。
GUARD_FILES = ["pitfall_index_guard.py", "preflight_gate.sh"]


def _find_vault_scripts():
    """定位私有仓的平台指南脚本目录（自动探测，不写死船名／技能名）。"""
    vault = _find_vault()
    if not vault:
        return None
    # 私有仓真身在船名子目录里（如 <vault>/<船名>/skills/<船名前缀>-platform-guide/scripts）
    for sub in sorted(os.listdir(vault)):
        sd = os.path.join(vault, sub)
        if not os.path.isdir(sd):
            continue
        skills = os.path.join(sd, "skills")
        if not os.path.isdir(skills):
            continue
        for sk in sorted(os.listdir(skills)):
            if "platform-guide" in sk:
                d = os.path.join(skills, sk, "scripts")
                if os.path.isdir(d):
                    return d
    # 兜底：直接在仓根下找
    for sk in sorted(os.listdir(vault)):
        if "platform-guide" in sk:
            d = os.path.join(vault, sk, "scripts")
            if os.path.isdir(d):
                return d
    return None


def _normalize(text):
    """归一化命名后再比（私有 <船名前缀>-* ↔ 共有 ship-*，私有船名子目录 ↔ 共有无子目录）。
    见 GF-12：按路径直接比全是假差异，必须先归一化。"""
    t = text.replace("changhui688", "ship")
    t = re.sub(r"[\u4e00-\u9fa5A-Za-z0-9]*船名[\u4e00-\u9fa5A-Za-z0-9]*", "ship", t)
    t = re.sub(r"\{\{[^\}]*\}\}", "ship", t)
    return t


def check_guard_version(rep):
    """防漂移线④：私有仓与共有仓的闸门/开工门脚本必须同版本。"""
    vault = _find_vault()
    comm = _find_community()
    if not vault or not comm:
        return
    vdir = _find_vault_scripts()
    cdir = os.path.join(comm, "skills", "ship-platform-guide", "scripts")
    if not vdir or not os.path.isdir(cdir):
        return
    for fn in GUARD_FILES:
        vp = os.path.join(vdir, fn)
        cp = os.path.join(cdir, fn)
        if not os.path.isfile(vp) or not os.path.isfile(cp):
            rep.bad("闸门脚本 %s 缺失（私有侧存在=%s 共有侧存在=%s）——"
                    "版本无从核对，闸门自己可能已经是旧版" % (fn, os.path.isfile(vp), os.path.isfile(cp)))
            continue
        a = _normalize(_read(vp))
        b = _normalize(_read(cp))
        if a == b:
            rep.ok("闸门脚本两仓同版：%s（私有归一化后＝共有，逐字相同）" % fn)
        else:
            rep.bad("闸门脚本两仓版本不一致：%s（私有 %d 字节 ≠ 共有 %d 字节）——"
                    "私有改了没同步共有，**共有那份的校验线是旧的**"
                    "（旧版会静默跳过索引条数核对却报全绿）。正解：改完私有仓立刻同步共有仓"
                    % (fn, len(a), len(b)))


def run_verify():
    print("=== 坑库机械闸门（pitfall_index_guard）===")
    rep = Report()
    info = check_structure(rep)
    check_execution(rep, info)
    if info:
        check_mirror(rep, info)
    check_guard_version(rep)
    print("==============================")
    if rep.errors:
        print("🔴 坑库闸门未通过（%d 项红灯）：" % len(rep.errors))
        for e in rep.errors:
            print("   - " + e)
        return 1
    print("🟢 坑库闸门通过（%d 项检查全绿，共 %d 条坑）" % (rep.checks, info["total"] if info else 0))
    return 0


def run_selftest():
    """自检闸门本身有效：造坏样本必须红、造好样本必须绿。"""
    print("=== pitfall_index_guard selftest ===")
    T = "/tmp/_pig_selftest"
    os.system("rm -rf " + T)
    os.makedirs(T + "/community/pitfalls", exist_ok=True)
    os.makedirs(T + "/skills/ship-voyage-plan", exist_ok=True)

    def w(p, s):
        with open(p, "w", encoding="utf-8") as f:
            f.write(s)

    def good_entry(no, title):
        return ("### %s %s\n\n- **现象**：x\n- **根因**：y\n- **正解**：z\n- **落点**：a\n"
                % (no, title))

    # 好样本的篇首必须带「来源场景」三要素（2026-12-22 新增校验线，见总纲第39条）
    SRC_SCENE = ("> **来源场景（三要素）**：① **系统／登录态**＝测试系统；② **终端**＝PC；③ **谁办**＝助手办。\n")

    # ① 好样本：各必备篇齐全、编号唯一、三要素齐、落点有
    names = [f for _, f, _ in REQUIRED_TOPICS] + [f for f, _ in ALWAYS_TOPICS]
    prefixes = {}
    for _, f, p in REQUIRED_TOPICS:
        prefixes[f] = p
    for f, p in ALWAYS_TOPICS:
        prefixes[f] = p
    for f in names:
        w(T + "/community/pitfalls/" + f,
          "# 标题\n" + SRC_SCENE + good_entry(prefixes[f] + "-01", "测试坑"))
    w(T + "/community/pitfalls/README.md",
      "# 索引\n| 编号前缀 | 文件 | 适用单据 | 来源场景 | 条数 |\n|---|---|---|---|---|\n"
      + "".join("| %s | [%s](%s) | 全部 | 测试系统 | 1 |\n" % (prefixes[f], f, f) for f in names)
      + "\n**共 %d 条**\n" % len(names)
      # 好样本：索引里的格式示例必须用占位符 XX-NN（校验线 ⑥ 的正例）
      + "\n```markdown\n### XX-NN 标题（一句话说清坑是什么）\n```\n")
    for frag, f, _ in REQUIRED_TOPICS:
        # 自检仓里技能目录用 ship- 前缀（与共有仓一致），本仓探针用 frag 子串匹配，两者都能命中
        os.makedirs(T + "/skills/ship-" + frag, exist_ok=True)
        w(T + "/skills/ship-" + frag + "/SKILL.md", "见 pitfalls/" + f)
    env = dict(os.environ)
    env["PFG_COMMUNITY"] = T
    env["PFG_VAULT"] = T
    # 让 check_execution 能在自检环境里找到开工门：造一个含读坑步骤的脚本
    os.makedirs(T + "/skills/ship-platform-guide/scripts", exist_ok=True)
    w(T + "/skills/ship-platform-guide/scripts/preflight_gate.sh",
      '#!/bin/bash\n# community/pitfalls  read:shared:pitfalls/  通用-平台机制坑.md\n')
    w(T + "/skills/ship-platform-guide/scripts/read_order_gate.sh",
      '#!/bin/bash\n# read:shared:\n')
    # 好样本：platform-guide 必须有通用篇入口指针（校验线 ③b）
    w(T + "/skills/ship-platform-guide/SKILL.md",
      "# 技能\n坑库入口 pitfalls/通用-平台机制坑.md\n")
    r = subprocess_run(env)
    if r != 0:
        print("❌ selftest 场景1（好样本）应绿，实际红")
        return 1
    print("  ✅ selftest 场景1 好样本绿")

    # ② 坏样本：删掉必备篇 → 必须红
    os.rename(T + "/community/pitfalls/开航前自查.md", T + "/community/pitfalls/_x.md")
    r = subprocess_run(env)
    if r == 0:
        print("❌ selftest 场景2（缺必备坑篇）应红，实际绿")
        return 1
    print("  ✅ selftest 场景2 缺必备坑篇红")
    os.rename(T + "/community/pitfalls/_x.md", T + "/community/pitfalls/开航前自查.md")

    # ③ 坏样本：某条缺「正解」→ 必须红
    w(T + "/community/pitfalls/开航前自查.md",
      "# 标题\n### ZK-01 缺正解\n\n- **现象**：x\n- **根因**：y\n- **落点**：a\n")
    r = subprocess_run(env)
    if r == 0:
        print("❌ selftest 场景3（三要素缺失）应红，实际绿")
        return 1
    print("  ✅ selftest 场景3 三要素缺失红")

    # ④ 坏样本：编号重复 → 必须红
    w(T + "/community/pitfalls/开航前自查.md",
      "# 标题\n" + good_entry("ZK-01", "a") + good_entry("ZK-01", "b"))
    r = subprocess_run(env)
    if r == 0:
        print("❌ selftest 场景4（编号重复）应红，实际绿")
        return 1
    print("  ✅ selftest 场景4 编号重复红")

    # ⑤ 坏样本：开工门删掉读坑步骤 → 必须红（防"坑库又变摆设"）
    w(T + "/community/pitfalls/开航前自查.md", "# 标题\n" + SRC_SCENE + good_entry("ZK-01", "a"))
    w(T + "/skills/ship-platform-guide/scripts/preflight_gate.sh", '#!/bin/bash\n# 无关内容\n')
    r = subprocess_run(env)
    if r == 0:
        print("❌ selftest 场景5（开工门去掉读坑）应红，实际绿")
        return 1
    print("  ✅ selftest 场景5 开工门去掉读坑红")

    # ⑥ 坏样本：某篇删掉「来源场景」标注 → 必须红（2026-12-22 新增校验线的反例）
    w(T + "/skills/ship-platform-guide/scripts/preflight_gate.sh",
      '#!/bin/bash\n# community/pitfalls  read:shared:pitfalls/  通用-平台机制坑.md\n')
    w(T + "/community/pitfalls/开航前自查.md", "# 标题\n" + good_entry("ZK-01", "a"))
    r = subprocess_run(env)
    if r == 0:
        print("❌ selftest 场景6（缺来源场景标注）应红，实际绿")
        return 1
    print("  ✅ selftest 场景6 缺来源场景标注红")
    w(T + "/community/pitfalls/开航前自查.md", "# 标题\n" + SRC_SCENE + good_entry("ZK-01", "a"))

    # ⑦ 坏样本：索引删掉「来源场景」列 → 必须红
    w(T + "/community/pitfalls/README.md",
      "# 索引\\n| 编号前缀 | 文件 | 适用单据 | 条数 |\\n|---|---|---|---|\\n"
      + "".join("| %s | [%s](%s) | 全部 | 1 |\\n" % (prefixes[f], f, f) for f in names)
      + "\\n**共 %d 条**\\n" % len(names))
    r = subprocess_run(env)
    if r == 0:
        print("❌ selftest 场景7（索引缺来源场景列）应红，实际绿")
        return 1
    print("  ✅ selftest 场景7 索引缺来源场景列红")

    # ⑧ 坏样本：platform-guide 去掉通用篇入口指针 → 必须红
    #     （2026-12-22 用户「私有仓的坑归类整理了吗」核查时新增校验线 ③b 的反例）
    w(T + "/community/pitfalls/README.md",
      "# 索引\n| 编号前缀 | 文件 | 适用单据 | 来源场景 | 条数 |\n|---|---|---|---|---|\n"
      + "".join("| %s | [%s](%s) | 全部 | 测试系统 | 1 |\n" % (prefixes[f], f, f) for f in names)
      + "\n**共 %d 条**\n" % len(names))
    for f in names:
        w(T + "/community/pitfalls/" + f,
          "# 标题\n" + SRC_SCENE + good_entry(prefixes[f] + "-01", "测试坑"))
    # 好样本：所有单据技能指针齐全（含 platform-guide 的通用篇指针）
    for frag, f, _ in REQUIRED_TOPICS:
        os.makedirs(T + "/skills/ship-" + frag, exist_ok=True)
        w(T + "/skills/ship-" + frag + "/SKILL.md",
          "# 技能\n坑库入口 pitfalls/%s\n" % f)
    os.makedirs(T + "/skills/ship-platform-guide", exist_ok=True)
    w(T + "/skills/ship-platform-guide/SKILL.md",
      "# 技能\n坑库入口 pitfalls/通用-平台机制坑.md\n")
    r = subprocess_run(env)
    if r != 0:
        print("❌ selftest 场景8（好样本：指针齐全）应绿，实际红")
        return 1
    print("  ✅ selftest 场景8 指针齐全绿")
    # 坏样本：platform-guide 指针去掉 → 必须红
    w(T + "/skills/ship-platform-guide/SKILL.md", "# 技能\n无坑库入口\n")
    r = subprocess_run(env)
    if r == 0:
        print("❌ selftest 场景9（platform-guide 缺通用篇指针）应红，实际绿")
        return 1
    print("  ✅ selftest 场景9 platform-guide 缺通用篇指针红")

    # ⑩ 坏样本：技能正文引用了坑库不存在的编号 → 必须红（校验线 ③c 反例）
    w(T + "/skills/ship-platform-guide/SKILL.md",
      "# 技能\n坑库入口 pitfalls/通用-平台机制坑.md\n正文引用 坑库 `GP-99`\n")
    r = subprocess_run(env)
    if r == 0:
        print("❌ selftest 场景10（引用不存在的坑编号）应红，实际绿")
        return 1
    print("  ✅ selftest 场景10 引用不存在的坑编号红")

    # ⑪ 坏样本：索引 README 的格式示例用了真坑编号 → 必须红（校验线 ⑥ 反例）
    #     现象：索引里 ```markdown 格式示例写 `### GP-01 标题…`，而 GP-01 是真坑，
    #     统计条数时示例被当成一条（回读 62、实际 61），读者也以为多一条坑。
    w(T + "/skills/ship-platform-guide/SKILL.md",
      "# 技能\n坑库入口 pitfalls/通用-平台机制坑.md\n")
    idx_path = T + "/community/pitfalls/README.md"
    good_idx = open(idx_path, encoding="utf-8").read()
    w(idx_path, good_idx + "\n```markdown\n### GP-01 标题（一句话说清坑是什么）\n```\n")
    r = subprocess_run(env)
    if r == 0:
        print("❌ selftest 场景11（索引格式示例撞真坑编号）应红，实际绿")
        return 1
    print("  ✅ selftest 场景11 索引格式示例撞真坑编号红")

    # ⑫ 好样本：索引格式示例用占位符 XX-NN → 必须绿（校验线 ⑥ 正例）
    w(idx_path, good_idx + "\n```markdown\n### XX-NN 标题（一句话说清坑是什么）\n```\n")
    r = subprocess_run(env)
    if r != 0:
        print("❌ selftest 场景12（索引格式示例用占位符）应绿，实际红")
        return 1
    print("  ✅ selftest 场景12 索引格式示例用占位符绿")

    # ⑬ 坏样本：私有仓与共有仓的闸门脚本版本不一致 → 必须红（防漂移线④ 反例）
    #     现象（2026-12-22 实测）：私有仓闸门加了校验线③b③c与来源场景线，
    #     共有仓那份还是旧版——旧版索引条数核对正则只认三列，索引早已多出
    #     「来源场景」列 ⇒ 10 篇条数核对**全部静默跳过**，却照样报"25 项全绿"。
    #     即：私有改了没同步共有 ⇒ 公共仓那侧的校验线是旧的 ⇒ 红灯。
    #     构造：自检仓 T 里已有 community/pitfalls（共有侧）；另建 {{船名}}/ 作私有侧，
    #     并补上 _find_vault 认仓所需的 .git 与 00-规则总纲.md，
    #     否则私有侧会被跳过 → 校验线不执行 → 场景变"假红/假绿"。
    # 私有侧用占位船名子目录（脱敏后仍成立，禁写死真船名）
    os.makedirs(T + "/{{船名}}/.git", exist_ok=True)
    w(T + "/{{船名}}/00-规则总纲.md", "# 总纲\n")
    vdir = T + "/{{船名}}/skills/changhui688-platform-guide/scripts"
    cdir = T + "/skills/ship-platform-guide/scripts"
    os.makedirs(vdir, exist_ok=True)
    os.makedirs(cdir, exist_ok=True)
    # ⚠️ 开工门内容必须保留 selftest 原版的"含读坑步骤"三要素，
    #    否则会把「开工门没接读坑」那条红线引进本场景 ⇒ 场景14 假红（自测污染）。
    pf_orig = open(T + "/skills/ship-platform-guide/scripts/preflight_gate.sh",
                    encoding="utf-8").read()
    w(vdir + "/pitfall_index_guard.py", "# 私有版闸门（新版，含校验线③b③c⑥）\n")
    w(cdir + "/pitfall_index_guard.py", "# 共有版闸门（旧版，缺校验线）\n")
    w(vdir + "/preflight_gate.sh", pf_orig)
    w(cdir + "/preflight_gate.sh", pf_orig)
    env2 = dict(env)
    env2["PFG_VAULT"] = T          # 私有侧＝T（含 {{船名}}/skills/... 结构）
    env2["PFG_COMMUNITY"] = T      # 共有侧＝T（含 skills/ship-... 结构）
    r, out = subprocess_run_out(env2)
    if r == 0 or "两仓版本不一致" not in out:
        print("❌ selftest 场景13（两仓闸门版本不一致）应红且命中版本校验线，实际未命中")
        return 1
    print("  ✅ selftest 场景13 两仓闸门版本不一致红")
    # 还原成一致 → 必须绿（防漂移线④ 正例）
    w(cdir + "/pitfall_index_guard.py", "# 私有版闸门（新版，含校验线③b③c⑥）\n")
    w(cdir + "/preflight_gate.sh", pf_orig)
    r, out = subprocess_run_out(env2)
    if r != 0:
        print("❌ selftest 场景14（两仓闸门版本一致）应绿，实际红")
        return 1
    print("  ✅ selftest 场景14 两仓闸门版本一致绿")

    os.system("rm -rf " + T)
    print("PITFALL_INDEX_GUARD SELFTEST PASS")
    return 0


def subprocess_run(env):
    """在给定环境变量下跑一次本校验，返回退出码。"""
    return subprocess_run_out(env)[0]


def subprocess_run_out(env):
    """跑一次本校验，返回 (退出码, 合并输出文本)。"""
    import subprocess
    p = subprocess.run([sys.executable, os.path.abspath(__file__)],
                       env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        txt = p.stdout.decode("utf-8", "replace")
    except Exception:
        txt = ""
    return p.returncode, txt


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(run_selftest())
    sys.exit(run_verify())
