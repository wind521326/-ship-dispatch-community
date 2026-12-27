#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
复盘闸门（review_guard）：把"回核"从软动作变成机器硬校验。

背景（2026-12-15 用户问"为什么老是执行走样"后立）：
  四段防呆、回核闸门写在规则里，但一直是"助手自己写、自己核、自己以为核了"——
  运动员兼裁判，必然有盲区；规则只说"要怎样"，没有"怎样算违规的可判定标准"，
  写完不会真逐条回核。结论：靠记忆/自觉的软约束必然衰减，靠脚本机械判定才稳。
  本脚本把总纲§7.5 + 复盘规范的关键规则代码化，红灯就不许发出。

用法：
  python3 review_guard.py <复盘报告文件>        # 校验一份复盘，绿灯 exit 0 / 红灯 exit 1
  cat 复盘.md | python3 review_guard.py         # 从 stdin 读
  python3 review_guard.py --selftest            # 正反样例自检（验证闸门确实拦得住违规、放得过合规）

判定项（机械、可复核，不做语义理解）：
  1. 四段段名必须是规范原名且齐全：1.本次耗时 / 2.复盘发现 / 3.已落地整改与提速 / 4.未落地项及理由
  2. 第1段耗时：必须出现 HH:MM:SS；禁估时（约X分/大约/几分钟/7′/X分X秒）
  3. 第3段：正文不得含"办单成果词"或"铺陈词"（肯定语境）；否定语境（描述规则边界，含 禁/不得/一律/不是/不列/归第 等）豁免
  4. 第3段：无实质内容且非"本次无新增" → 红灯
  5. 第4段必须存在且非空

局限（如实记）：基于关键词+否定语境启发式，不做真语义理解；故意用引号引用违规词而
无否定标记时可能误报——此时按"描述规则"补一个否定词或走 rule_guard 人工确认。
"""
import os, re, sys, time

SEG_NAMES = [
    "本次耗时", "复盘发现", "已落地整改与提速", "未落地项及理由",
]
# 第1段估时黑名单（正则）
ESTIMATE_PATTERNS = [
    (re.compile(r'约\s*\d'), "约X估时"),
    (re.compile(r'大约'), "大约"),
    (re.compile(r'几分钟'), "几分钟"),
    (re.compile(r'\d+\s*[\'′]'), "X′分估时"),
    (re.compile(r'\d+\s*分\s*\d+\s*秒?'), "X分X秒估时"),
]
TIME_PAT = re.compile(r'\b\d{2}:\d{2}:\d{2}\b')

# 第3段违规词：办单成果词 + 铺陈词。命中且该行无否定标记 → 红灯。
# 强特征词：单独出现即违规（几乎只用于汇报办单成果）
FACT_STRONG = [
    "办了", "办完", "补办", "办到", "闭环", "三单", "27项",
    "进行中", "待确认", "待审批", "待船长", "已完结", "待提交", "未提交", "待岸基",
    "红线未点", "等放行", "等口令", "停在", "列表状态", "变已完成", "变待确认",
]
# 弱动词：既可能是办单成果、也可能是普通措辞（描述机制/规则时合法）——需与办单语境词共现才违规
FACT_WEAK = [
    "发起", "提交", "审批", "确认", "巡检", "核对", "撤销", "重登",
    "代填", "登录", "建单", "填表", "放行", "翻页",
]
# 办单语境词：弱动词与这些词同现，才判定为"在汇报办单成果"
ORDER_CONTEXT = [
    "航次", "自查", "会议", "计划", "223", "222", "221", "220",
    "账号", "列表", "状态", "船长", "大副", "轮机长", "指令", "弹窗", "表单",
]
PAVE_WORDS = [
    "写回", "两包同步", "两包", "三套包", "同步", "自检", "diff",
    "rule_guard", "handoff", "8过", "覆盖", "打包", "zip", "落库", "资料库",
    "同名", "节点",
]
# 否定语境标记：命中即视为"在描述规则边界"而非"汇报办单成果/铺陈动作"，豁免该行
NEG_MARKERS = [
    "禁", "不得", "不算", "一律", "不是", "禁止", "不写", "不进", "归第",
    "非措施", "不列", "不铺陈", "不属于", "只列", "一律不是",
]
# 工具描述语境：整行在描述闸门/脚本/机制本身，不汇报办单动作，整行豁免
TOOL_CONTEXT = ["闸门", "自查闸", "脚本", "机制", "必答项", "校验", "清单", "selftest", "阶段", "按单据输出"]

# 第2段"认错"词：承认执行走样/违规/返工（肯定语境，无否定标记才算认错）
ADMIT_WORDS = [
    "走样", "没照办", "未照办", "不照办", "没执行", "未执行", "没做到", "未做到",
    "违规", "越界", "漏办", "漏核", "漏勾", "漏合办", "返工", "执行不到位", "疏漏",
    "写错", "点错", "建重",
]

# 第3段"立规"特征词与"当轮真跑"留痕词（2026-12-16 用户"知道规矩为什么不补上"后补）：
# 第3段立了要求当场执行的新规矩/收紧规矩，全文却无真跑留痕 → 红灯（禁把写回当完成）。
RULE_NEW_WORDS = [
    "新硬规矩", "新增硬规矩", "立规矩", "立一条", "新立", "新收紧", "收紧为硬规矩",
    "焊进总纲", "写进总纲", "写成硬规矩", "改成硬规矩", "变成硬规矩", "新写成硬规矩",
]
EXEC_TRACE_WORDS = [
    "真跑", "已跑", "实测", "selftest", "当场执行", "已执行", "已按新规", "当场照做",
    "已真做", "已重做", "已真读", "已打开三列表", "已读三列表", "验证闸门", "闸门实测",
]

# 办单坑强制双写留痕（2026-12-18 用户"我是造飞轮的主力"定）：
# 复盘第2段若点出办单坑（三单/账号/token/iframe/按钮/红线等特征词 + 坑类词），
# 第3段必须出现双写留痕词，否则红灯。纯答疑/改规则无办单坑的复盘不触发。
PIT_TRIGGER = ["坑", "踩坑", "走样", "漏", "返工", "违规", "没照", "未照", "卡住", "失败"]
ORDER_PIT_CTX = ["航次", "自查", "会议", "账号", "token", "iframe", "按钮", "红线", "表单", "提交", "待确认", "三单"]
# 非办单坑语境（2026-12-21 用户"查出流程违规却不整改"追问后补）：git/push/pull/同步/仓库类
# 流程走样也是坑，发现后同样必须当场写回双写，不许写"无"、不许推给用户拍板。
FLOW_PIT_CTX = ["git", "push", "pull", "仓库", "仓", "同步", "先拉后推", "force", "remote", "commit", "拉取", "推送"]
DOUBLE_WRITE_WORDS = ["community", "共建区", "双写", "脱敏公共", "公共规则", "公共仓"]

# ★第2段"逐坑列明"闸门（2026-12-21 用户"你办航次计划遇到的坑，复盘里没有体现"定，硬规矩）：
# 上一版复盘把 227 去程实际踩的 18 个坑压缩成"风险行控件返工约 6 分钟、三项假阴性排查"
# 一句话——坑明明踩了、复盘里看不见，等于复盘失真。
# 机械判据：第2段点了坑（PIT_TRIGGER + 办单/流程语境）时，
#   该段必须出现【逐坑行】——即含"坑"字且带独立编号/序号标记（坑1/坑①/①/1.）的行，
#   且逐坑行数 >= 该段识别到的坑种数下限（至少 3 行才算"逐坑列明"）。
# 概括式写法（"若干坑""其中 N 项""风险行返工约 X 分钟"）无编号行 → 红灯。
PIT_DETAIL_MARKERS = ["坑1", "坑2", "坑3", "坑①", "坑②", "坑③", "①", "②", "③",
                       "④", "⑤", "⑥", "⑦", "⑧", "⑨", "⑩",
                       "（1）", "（2）", "（3）", "（4）", "（5）",
                       "1.", "2.", "3.", "4.", "5.",
                       "第一坑", "第二坑", "第三坑", "第四坑", "第五坑"]
# 概括式措辞：出现即说明在压缩坑，不算逐坑列明
PIT_SUMMARY_WORDS = ["若干坑", "若干个坑", "其中三项", "其中三项假阴性", "几项假阴性",
                     "多坑", "各类坑", "等等坑", "风险行返工约", "三项是假阴性排查",
                     "坑不少", "坑比较多", "多轮返工"]

# ★办单业务坑 vs 机制坑（豆包230评估 P1-⑤，2026-12-24 定）：
#   230 实际办了单（登录2次、整表注入、发起至待审批），但复盘第2段三条全是
#   「复盘迟发/先拉未报/同病复发」机制坑，控件契约、填表、风险值、参与人确认等
#   办单真实性核对只字未提——复盘只盯汇报动作、未区分业务坑与机制坑。
#   判据：办单轮第2段逐坑行不得全为机制坑（至少一条命中办单业务坑词表）。
BIZ_PIT_WORDS = ["控件", "iframe", "frame", "xm-select", "select", "option", "dom", "DOM",
                 "风险值", "可能性", "参与人确认", "船长确认", "验证码", "登录", "token",
                 "表单", "字段", "弹层", "按钮", "回读", "保存", "发起", "提交", "列表状态",
                 "缓存", "刷新", "读码", "浏览器", "页面", "整表注入", "渲染", "异步",
                 "下拉", "radio", "勾选", "日期", "港口", "吃水", "风力", "风向", "接口",
                 "Promise", "回调", "元素", "编码", "载荷", "弹窗", "页签", "标签页"]
DISPATCH_POS = ["整表注入", "填表发起", "发起至", "提交成功", "弹层确定", "三岗",
                "43项", "43 项", "待船长审批", "账号认证", "验证码", "发起", "填表",
                "回读", "登录"]
DISPATCH_NEG = ["未登录", "非实读", "账号认证0次", "账号认证 0 次", "评估轮", "规则维护",
                "改规则", "本轮评估", "未登录平台", "登录无", "认证无", "验证码无"]
# 第3段"整改搪塞词"（2026-12-21 补）：命中且无否定语境 → 认错不改。上一轮写
# "无新增整改项/无 fixes 台账条目/未改规则/待您定"绕过原 no_new 精确匹配、蒙混过闸。
NO_FIX_EXCUSE = ["无新增整改", "无新增", "无 fixes", "未改规则", "未改文件", "未落地整改",
                 "待您定", "请您定", "待用户拍板", "待您拍板", "请用户定", "请您拍板"]

# 第3段措施按"共有仓/私有仓"分类报告（2026-12-21 用户定，通用格式硬规矩）：
# 第3段必须同时出现两组标题——"已推到共有仓"与"已推到私有仓"，缺任一 → 红灯。
CLASSIFY_SHARED = ["已推到共有仓", "推到共有仓"]
CLASSIFY_PRIVATE = ["已推到私有仓", "推到私有仓"]

# 分类栏"名实相符"闸门（2026-12-21 用户"复盘标签名不副实/为过闸凑格式"后定）：
# "已推到共有仓/已推到私有仓"栏下列的必须是真推仓措施；拿本地回退/核验/改配置等
# 非推仓动作充数＝标签名不副实、为过闸凑格式（用户贴出的翻车复盘：私有仓栏列的是
# "git checkout 撤销/改定时任务/核验工作区干净"，没有一条真 push）。确实没推仓就
# 写"本次无推仓动作"，不许拿回退动作充数。
REAL_PUSH_WORDS = ["push", "推送", "推到", "推至", "已推", "提交到仓", "提交并推",
                   "推共享", "推私有", "推共有", "双写到仓", "推到 shared", "推到 vault"]
NON_PUSH_ACTIONS = ["回退", "撤销", "还原", "checkout", "核验", "核对", "改回",
                    "工作区", "HEAD", "在位", "清零", "定时任务", "回版本"]
# ★2026-12-24 GF-52 修：删掉「无需新增」——它太模糊，反例9那栏写「无新推内容——
#   本次为回退到已推的版本A，版本A口径此前已在共有仓，无需新增」就能蒙过：
#   那句"此前已在共有仓"是真推仓的**过去式**，本轮其实没推。
#   保留的是**明确声明"本栏没有推仓动作"**的词。
NO_PUSH_DECL = ["无推仓", "无推送", "无新增推仓", "本次无推仓", "本轮无推仓", "未推仓",
                "本次无推", "本轮无推", "无新增推送"]

# ★自定义段名检测（2026-12-21 用户"复盘不符合，重做"追问后定）：
# 上一轮复盘写成"## 四段式复盘"大标题 + 自造段名"已落地的写回落点""闸门与推送"，
# 段名正则切段失败 → 检出=[] → 后面所有判据（禁无/禁成果词/分类/逐坑/待办清单）全部静默失效，
# 闸门形同虚设。本组检测让"段名被改"从静默失效变成明确红灯。
CUSTOM_SEG_HEADS = [
    "已落地的写回落点", "闸门与推送", "写回落点", "落地整改", "整改与提速",
    "已落地整改", "复盘与整改", "本次整改", "整改措施",
]
# 合法的四段段名（用于判定"第3/4段被换名"）
LEGAL_SEG3 = "已落地整改与提速"
LEGAL_SEG4 = "未落地项及理由"



def strip_quotes_and_bold(s):
    """去掉加粗星号与引号内容，避免引用违规词被误判（否定词判定在原文上做，不受此影响）。

    2026-12-17 修：原实现是"遇引号即进入引号态、遇下一个引号即退出"，但中文正文里
    直引号(")常成对出现且数量不定，一旦数量为奇数就会把**后文整段**当成引号内容剥掉，
    导致真跑痕迹/段名等关键词被吞、闸门误判（本次整合复盘即踩到）。
    改为：仅当引号能**就近配对**时才剥该对内容，剩余未配对的引号按普通字符保留。
    """
    s = s.replace("**", "")
    QUOTES = "「『“‘\""
    CLOSES = "」』”’\""
    out = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch in QUOTES:
            # 就近找配对闭合引号（最多 200 字符内），找到才整段剥掉
            close = CLOSES[QUOTES.index(ch)]
            j = i + 1
            found = -1
            while j < n and j - i <= 200:
                if s[j] == close:
                    found = j
                    break
                j += 1
            if found > 0:
                i = found + 1          # 整段引号内容跳过
                continue
            out.append(ch)            # 未配对，按普通字符保留
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def find_segments(text):
    """返回 {段序号: 段正文}。段头形如 '1. **本次耗时**' 或 '3. 已落地整改与提速'。"""
    lines = text.splitlines()
    heads = []
    pat = re.compile(r'^\s*(\d)\s*[.．、]\s*\**\s*(' + "|".join(SEG_NAMES) + r')\s*\**(.*)$')
    for i, ln in enumerate(lines):
        m = pat.match(ln)
        if m:
            # 段头行冒号后的内容也算该段正文（如"1. 本次耗时：12:00:00–…"）
            heads.append((i, int(m.group(1)), m.group(2), m.group(3).strip(" ：:")))
    segs = {}
    for idx, (start, num, _name, inline) in enumerate(heads):
        end = heads[idx + 1][0] if idx + 1 < len(heads) else len(lines)
        parts = ([inline] if inline else []) + lines[start + 1:end]
        segs[num] = "\n".join(parts).strip()
    return segs, [(h[0], h[1], h[2]) for h in heads]


def classify_measures(seg3):
    """抽取第3段两个分类标题各自名下的措施行。

    返回 (shared_lines, private_lines)，每项是 (原始行, 是否编号条目) 的列表。
    标题行本身不算措施；"已写进硬规矩"落点块之后不算措施。
    """
    lines = seg3.splitlines()
    shared, private = [], []
    cur = None
    for ln in lines:
        s = ln.strip()
        if "已写进硬规矩" in s:
            break
        if any(w in s for w in CLASSIFY_SHARED):
            cur = shared
            # ★2026-12-24 GF-52 修：栏标题行本身也要计入判定——推仓留痕常写在
            #   标题里（「已推到私有仓措施（提交 abc123 已 push）」），原先整行 continue
            #   跳过 ⇒ 真留痕被吞、明明推了仓却报「名实不符」。
            if len(s) > len("已推到共有仓"):
                cur.append(s)
            continue
        if any(w in s for w in CLASSIFY_PRIVATE):
            cur = private
            if len(s) > len("已推到私有仓"):
                cur.append(s)
            continue
        if cur is None or not s:
            continue
        # 编号条目：①②③ / 1./2. / 一、二、 / - 开头，或标题后第一行描述
        cur.append(s)
    return shared, private


_FILE_EXT = (".md", ".py", ".sh", ".json", ".js", ".txt", ".log", ".yaml", ".yml", ".zip")


def _is_filename_ctx(text, word):
    """判断 word 是否出现在文件名上下文里（如 `脱敏与还原.md`、`pitfalls/应急演习.md`）。

    判据：word 之后紧跟路径分隔符或已知扩展名 ⇒ 属文件名而非动作。
    """
    start = 0
    while True:
        i = text.find(word, start)
        if i < 0:
            return False
        after = text[i + len(word):]
        if after.startswith(_FILE_EXT) or after.startswith("/"):
            return True
        # 词紧跟在路径中（如 pitfalls/还原.md）
        before = text[max(0, i - 12):i]
        if "/" in before and not before.rstrip().endswith(("。", "，", "、")):
            tail = before.rsplit("/", 1)[-1]
            if tail:
                return True
        start = i + 1


def classify_genuineness_errors(seg3):
    """分类栏"名实相符"判定：栏里列了东西却全是本地回退/核验/改配置等非推仓动作、
    且无任何真推仓留痕 → 红灯。若该栏如实声明"无推仓"则放过；空栏不在此判
    （由 [第3段未分类] 负责）。"""
    errs = []
    shared, private = classify_measures(seg3)
    for col_name, lines in (("共有仓", shared), ("私有仓", private)):
        if not lines:
            continue
        body = "\n".join(lines)
        plain = strip_quotes_and_bold(body)
        # ★2026-12-24 GF-52 修：栏名里的「已推到X仓」是**栏名本身**、不是推仓留痕。
        #   标题行纳入判定后，栏名会把固定文案「推到」算成证据 ⇒ 整栏无真推仓也判绿。
        #   正确口径：留痕必须是**动作+对象**（如「提交 abc123 已 push 至 origin/master」），
        #   单独一个「已推到共有仓」只是分类标签。
        # 只剥离**完整短语**形式的栏名（"已推到共有仓/已推到私有仓"），
        # 裸词"推到/推至"若出现在别的语境（如「推至 origin/master」）仍是真留痕。
        for _label in ("本次整改措施·已推到共有仓", "已推到共有仓措施", "已推到私有仓措施",
                       "已推到共有仓", "已推到私有仓"):
            plain = plain.replace(_label, "〔栏名〕")
        # ★2026-12-24 GF-52 修：非推仓动作词要**排除文件名上下文**——
        #   坑库文件名「脱敏与还原.md」里的"还原"是文件名、不是动作，
        #   原实现按子串匹配 ⇒ 私有仓栏只要提到这个坑库文件就被判"拿回退动作充数"。
        #   规则：词后面紧跟扩展名/路径分隔符 ⇒ 属文件名，不算动作命中。
        bad = [w for w in NON_PUSH_ACTIONS if w in plain and not _is_filename_ctx(plain, w)]
        # ★2026-12-24 GF-52 修：声明豁免的优先级——
        #   原实现「声明无推仓」直接放过，于是反例9那栏写着「无需新增」+「本次为回退到
        #   已推的版本A」也能蒙过（那句"版本A此前已在共有仓"是真推仓的**过去式**，
        #   本轮其实没推）。正确口径：**先看有没有拿非推仓动作充数**，有则必红；
        #   没有非推仓动作词时，「如实声明本栏无推仓」才合法放过。
        # 明确声明"本栏无推仓动作" → 合法放过（此时栏里出现回退/核验等词是应该的，
        #   因为这栏讲的正是本地动作）；非明确声明才走下面的 bad 判定。
        if any(w in plain for w in NO_PUSH_DECL):
            continue
        if bad:
            errs.append(
                f"[分类栏名实不符] 「已推到{col_name}措施」栏列的是本地回退/核验/改配置"
                f"等非推仓动作（命中：{'/'.join(bad)}），没有一条真推仓留痕"
                f"（push/推送/推到/提交到仓）——标签名不副实、为过闸凑格式。"
                f"确实没推仓就写「本次无推仓动作（本轮为回退/核验，无新增推仓）」，"
                f"禁止拿回退动作充数（2026-12-21 用户定）"
            )
            continue
        # 有真推仓留痕 → 合法
        if any(w in plain for w in REAL_PUSH_WORDS):
            continue
        # 剩下的：列了措施、无真推仓留痕、又没声明无推仓 → 报红。
        # ★2026-12-24 GF-52 修：原实现只有命中 NON_PUSH_ACTIONS（回退/核验/…）才红，
        #   而「立坑/写规则/补必列项」这类**本身就不是推仓动作**的内容完全逃逸——
        #   实测两栏一条 push 词都没有也判「无错」，等于该判据形同虚设。
        #   正确口径：**栏名是「已推到X仓措施」，就必须是推仓动作**；不是推仓动作
        #   就该归到「本地自检、不推仓」或如实声明「本次无推仓动作」。
        errs.append(
            f"[分类栏名实不符] 「已推到{col_name}措施」栏没有一条真推仓留痕"
            f"（真推仓留痕须含 push/推送/推到/推至/提交到仓/推共享/推私有…）"
            f"——标签名不副实、为过闸凑格式。"
            f"确实没推仓就写「本次无推仓动作（本轮为回退/核验，无新增推仓）」；"
            f"本地自检留痕须标「本地自检、不推仓」，禁混列冒充已推"
            f"（2026-12-21 用户定；2026-12-24 GF-52 修判据覆盖面）"
        )
    return errs


def check(text):
    errors = []
    segs, heads = find_segments(text)
    got_nums = sorted(segs.keys())
    if got_nums != [1, 2, 3, 4]:
        errors.append(f"[段名] 四段不齐或序号错，检出={got_nums}，应为[1,2,3,4]（规范原名：{SEG_NAMES}）")

    # ★自定义段名检测：段名被改写 → 闸门静默失效，必须显红
    # 情形1：用了"## 四段式复盘"之类的大标题代替规范段头
    if re.search(r'^\s*#{1,6}\s*四段式复盘', text, re.M):
        errors.append(
            "[段名被改] 出现『四段式复盘』大标题代替规范段头——段头必须一字不改用 "
            "『1.本次耗时 / 2.复盘发现 / 3.已落地整改与提速 / 4.未落地项及理由』，"
            "大标题写法会让段名正则切段失败、全部判据静默失效（2026-12-21 用户"
            "『复盘不符合，重做』定）")
    # 情形2：段头位置出现自造段名（如"3. 已落地的写回落点"）
    # 只判【段头行】，不扫全文——合规复盘第3段正文里本就会出现"落地整改""整改与提速"
    # 这类词（那是段名的字面），全文扫会把合规样例误判（2026-12-21 selftest 实测踩到）。
    hit_custom = []
    for ln in text.splitlines():
        st = ln.strip().lstrip('#').strip()
        st = re.sub(r'^\*+', '', st).lstrip()
        m = re.match(r'^(\d)\s*[.．、]\s*\*+\s*(.{0,20}?)\s*\*+', st)
        if not m:
            continue
        name = m.group(2)
        if int(m.group(1)) in (3, 4) and name not in (LEGAL_SEG3, LEGAL_SEG4):
            hit_custom.append(name)
    if hit_custom:
        errors.append(
            f"[段名被改] 段头自造段名 {hit_custom}——四段段名必须用规范原名，"
            f"第3段须为『{LEGAL_SEG3}』、第4段须为『{LEGAL_SEG4}』，"
            "改写段名等于关掉机械闸门（2026-12-21 用户『复盘不符合，重做』定）")
    # 情形3：第3/4段段头存在但名字被换（能切出段但名字不对）——按段头行原文判
    for h in heads:
        if h[1] == 3 and h[2] != LEGAL_SEG3:
            errors.append(f"[段名被改] 第3段段名『{h[2]}』非规范原名『{LEGAL_SEG3}』")
        if h[1] == 4 and h[2] != LEGAL_SEG4:
            errors.append(f"[段名被改] 第4段段名『{h[2]}』非规范原名『{LEGAL_SEG4}』")

    # 第1段耗时
    if 1 in segs:
        seg1 = segs[1]
        if not TIME_PAT.search(seg1):
            errors.append("[耗时] 第1段未检出 HH:MM:SS 起止时刻")
        for pat, label in ESTIMATE_PATTERNS:
            if pat.search(seg1):
                errors.append(f"[耗时] 第1段含估时写法：{label}")
        # ★耗时真实性（2026-12-22 用户「你现在执行三件套了吗」追问后立）：
        # ①起止时刻成对出现时，终点不得晚于当前墙钟（禁把未来时刻当终点）；
        # ②起止不得颠倒；③标注的总时长须与起止差值自洽（容差 2 秒）。
        # 根因＝闸门此前只查「有没有 HH:MM:SS」＋禁估时措辞，不校验终点是不是未来时刻，
        # 于是「06:43:45–07:12:00」这种编造耗时照样绿灯放行。
        m_span = re.search(
            r"(\d{2}:\d{2}:\d{2})\s*[–\-—~至]\s*(\d{2}:\d{2}:\d{2})", seg1)
        if m_span:
            try:
                def _p(t):
                    h, mi, s = [int(x) for x in t.split(":")]
                    return h * 3600 + mi * 60 + s
                t_start = _p(m_span.group(1))
                t_end = _p(m_span.group(2))
                now_s = time.localtime()
                now_sec = now_s.tm_hour * 3600 + now_s.tm_min * 60 + now_s.tm_sec
                if t_end > now_sec:
                    errors.append(
                        "[耗时·终点未来] 第1段终点 %s 晚于当前墙钟 %s——耗时终点必须取"
                        "『最后一条助手消息的实际发出时刻』，禁拿台账/打包动作时刻冒充，"
                        "更禁写未来时刻（编造耗时＝执行违规，总纲 §7.5 第31条）"
                        % (m_span.group(2), time.strftime("%H:%M:%S", now_s))
                    )
                if t_end < t_start:
                    errors.append(
                        "[耗时·起止颠倒] 第1段起止时刻 %s→%s 终点早于起点——耗时区间须正序"
                        % (m_span.group(1), m_span.group(2))
                    )
                # 标注总时长自洽性：形如 "…，00:28:15"（在起止区间之后的第一个 HH:MM:SS）
                tail_txt = seg1[m_span.end():]
                m_dur = re.search(r"(\d{2}:\d{2}:\d{2})", tail_txt)
                if m_dur:
                    dh, dm, ds = [int(x) for x in m_dur.group(1).split(":")]
                    claimed = dh * 3600 + dm * 60 + ds
                    real = t_end - t_start
                    if abs(claimed - real) > 2:
                        errors.append(
                            "[耗时·时长不自洽] 第1段标注总时长 %s 与起止差值 %02d:%02d 不符"
                            "（差 %d 秒）——总时长必须由起止时刻相减得出，禁另填"
                            % (m_dur.group(1), real // 3600, (real % 3600) // 60,
                               abs(claimed - real))
                        )
            except Exception:
                pass

    # 第3段
    if 3 in segs:
        seg3 = segs[3]
        body = "\n".join(
            ln for ln in seg3.splitlines()
            if ln.strip() and not ln.strip().startswith("->")
        )
        # 认错不改判定（2026-12-16 用户质疑"既然知道执行走样为什么整改写无"后补）：
        # 第2段承认了执行走样/违规/返工，第3段却写"本次无新增/无" → 红灯。
        # 发现坑就必须写回整改，认错不改＝二次走样（总纲§7.5第5条/规范第10条）。
        admit = False
        if 2 in segs:
            for ln in segs[2].splitlines():
                if not ln.strip():
                    continue
                neg = any(nk in ln for nk in NEG_MARKERS)
                tool_ctx = any(tk in ln for tk in TOOL_CONTEXT)
                if neg or tool_ctx:
                    continue
                plain = strip_quotes_and_bold(ln)
                if any(w in plain for w in ADMIT_WORDS):
                    admit = True
                    break
        def _bare(s):
            return re.sub(r'[\s：:，,。.、；;*\-—「」""\'\']', '', s.replace("**", ""))
        no_new = (_bare(body) in ("", "无") or
                  ("本次无新增" in body and _bare(body.replace("本次无新增", "")) == ""))
        # 2026-12-21 补：搪塞变体（"无新增整改项/无 fixes 台账条目/未改规则/待您定"）
        # 绕过原精确匹配蒙混过闸。逐行判、否定语境与落点块豁免。
        excuse_hit = ""
        if not no_new:
            verify_seen = False
            for ln in body.splitlines():
                if not ln.strip():
                    continue
                if "已写进硬规矩" in ln:
                    verify_seen = True
                    break
                if verify_seen:
                    break
                # 搪塞词判定只认否定语境豁免，不认 TOOL_CONTEXT——否则"待您定"那行
                # 含"闸门"二字就被工具语境放过（2026-12-21 selftest 实测抓到）。
                if any(nk in ln for nk in NEG_MARKERS):
                    continue
                # ★2026-12-25 GF-56 修：分类栏闸门明确要求没推仓时写
                # "本次无推仓动作（本轮为回退/核验，无新增推仓）"，而这句含"无新增"
                # 必被 NO_FIX_EXCUSE 命中 ⇒ 同一脚本自相矛盾，按闸门要求如实声明反而判红。
                # 声明无推仓的行是本闸门指定的法定写法，必须豁免搪塞词判定。
                if any(nd in ln for nd in NO_PUSH_DECL):
                    continue
                plain = strip_quotes_and_bold(ln)
                for w in NO_FIX_EXCUSE:
                    if w in plain:
                        excuse_hit = w
                        break
                if excuse_hit:
                    break
        if no_new or excuse_hit:
            # 2026-12-16 用户纠正："我禁止的是'无'，没有整改措施的无，包括确实没有
            # 改正措施的无"——闸门禁的对象就是第3段的"无"本身，不再仅限第2段认错场景。
            # 2026-12-21 补：搪塞变体同样致命——认错不改＝二次走样。
            who = "且第2段已认错＝认错不改＝二次走样" if admit else "（确实无整改措施时同样不许写无）"
            tag = f"[第3段写无·搪塞词「{excuse_hit}」]" if excuse_hit else "[第3段写无]"
            errors.append(f"{tag} 第3段禁止写'无/本次无新增/无新增整改项/无fixes/待您定'——禁的对象就是'无'，{who}；查出违规必须当场写回，不许用无或待定搪塞")

        # 立规未真跑判定（2026-12-16 用户"知道规矩为什么不补上"后补）：
        # 第3段出现"立规矩/收紧"特征词（说明本轮立了要求当场执行的规矩），
        # 但全文无"真跑/实测/selftest"留痕 → 红灯。禁把写回文件当成完成。
        plain3 = strip_quotes_and_bold(body)
        if any(w in plain3 for w in RULE_NEW_WORDS):
            full_plain = strip_quotes_and_bold(text)
            if not any(w in full_plain for w in EXEC_TRACE_WORDS):
                errors.append("[立规未真跑] 第3段立了/收紧了要求当场执行的规矩，但全文无当轮真跑留痕(真跑/实测/selftest/已执行)——立规矩当轮就要真跑一次，禁把写回当完成")

        # 办单坑强制双写留痕判定（2026-12-18 用户"我是造飞轮的主力"定）：
        # 第2段点了办单坑（办单语境词 + 坑类词同段共现），第3段须出现双写留痕词
        # （community/共建区/双写/脱敏公共），否则红灯。纯答疑/改规则无办单坑不触发。
        # 否定语境/工具语境行豁免（描述规则边界或闸门本身，不是在报办单坑）。
        if 2 in segs:
            pit_hit = False
            for ln in segs[2].splitlines():
                if not ln.strip():
                    continue
                neg = any(nk in ln for nk in NEG_MARKERS)
                tool_ctx = any(tk in ln for tk in TOOL_CONTEXT)
                if neg or tool_ctx:
                    continue
                plain = strip_quotes_and_bold(ln)
                order_hit = any(c in plain for c in ORDER_PIT_CTX) and any(p in plain for p in PIT_TRIGGER)
                flow_hit = any(c in plain for c in FLOW_PIT_CTX) and any(p in plain for p in PIT_TRIGGER)
                if order_hit or flow_hit:
                    pit_hit = True
                    break
            if pit_hit and not any(w in text for w in DOUBLE_WRITE_WORDS):
                errors.append("[坑未双写] 第2段点了坑（办单坑或git/流程坑），但全文无双写留痕词(community/共建区/双写/脱敏公共)——发现坑整改须实名+脱敏双写，只写一处=整改未完成（2026-12-21 扩流程坑）")

        # ★第2段"逐坑列明"判定（2026-12-21 用户"办航次计划遇到的坑复盘里没体现"定）：
        # 点坑了却把多个坑压缩成一句话＝复盘失真。机械判据：该段必须出现带编号标记的
        # 逐坑行，且不少于 3 行；同时命中概括式措辞（"若干坑""风险行返工约 X 分钟"）直接红灯。
        if 2 in segs and pit_hit:
            seg2_lines = [ln for ln in segs[2].splitlines() if ln.strip()]
            detail_lines = []
            for ln in seg2_lines:
                plain = strip_quotes_and_bold(ln)
                if any(mk in plain for mk in PIT_DETAIL_MARKERS) and any(p in plain for p in PIT_TRIGGER):
                    detail_lines.append(ln)
            summary_hit = [w for w in PIT_SUMMARY_WORDS if w in strip_quotes_and_bold(segs[2])]
            if len(detail_lines) < 3:
                errors.append(
                    f"[第2段坑未逐条列明] 第2段点了坑但只有 {len(detail_lines)} 行带编号的逐坑行（<3）"
                    "——踩了几个坑就要在复盘里列几条（每条一行、带编号），不许压缩成"
                    "『若干坑』『风险行返工约 X 分钟』这种概括句（2026-12-21 用户"
                    "『你办航次计划遇到的坑，复盘里没有体现』定）")
            if summary_hit:
                errors.append(
                    f"[第2段坑被概括] 第2段出现概括式措辞 {summary_hit}——坑要逐条列，"
                    "概括句等于没体现（2026-12-21 用户定）")
            # ★重犯标注（2026-12-24 P1）：引用了坑库编号的已知坑，同行须标【重犯·编号】；
            #   未标"重犯"视为已知坑未被识别，列入红灯。新坑行不带编号、标【新坑】。
            relapse_re = re.compile(r"\b(GF|GP|VP|ZK)-\d+")
            unmarked = []
            for ln in detail_lines:
                plain = strip_quotes_and_bold(ln)
                if relapse_re.search(plain) and "重犯" not in plain:
                    unmarked.append(plain[:24])
            if unmarked:
                errors.append(
                    f"[重犯未标注] 下列坑行引用了坑库编号却未标【重犯·编号】：{unmarked}"
                    "——已知坑重犯须单列标注，便于盯'已知坑有没有被避免'（2026-12-24 定）")

        # ★办单轮业务坑不得缺席（豆包230评估 P1-⑤，2026-12-24 定）：
        #   第1段有真实办单动作（登录/填表/发起/认证等）且非「非实读/评估/规则维护」轮，
        #   则第2段逐坑行至少一条须命中办单业务坑词表，禁全用「复盘迟发/先拉未报/
        #   同病复发」这类机制坑占满逐坑行。独立判定，不依赖 pit_hit（纯机制坑往往
        #   连 ORDER/FLOW 语境词都不命中，若挂在 pit_hit 下恰会漏掉本病）。
        if 2 in segs:
            seg1 = segs.get(1, "")
            is_dispatch = (any(w in seg1 for w in DISPATCH_POS)
                           and not any(w in text for w in DISPATCH_NEG))
            if is_dispatch:
                own_detail = [ln for ln in segs[2].splitlines()
                              if ln.strip() and any(mk in strip_quotes_and_bold(ln) for mk in PIT_DETAIL_MARKERS)
                              and any(p in strip_quotes_and_bold(ln) for p in PIT_TRIGGER)]
                if own_detail:
                    biz_hits = [ln for ln in own_detail
                                if any(w in strip_quotes_and_bold(ln) for w in BIZ_PIT_WORDS)]
                    if not biz_hits:
                        errors.append(
                            "[第2段全为机制坑] 本轮为办单轮（第1段有登录/填表/发起等真实办单动作），"
                            "但第2段逐坑行全是复盘迟发/先拉未报/同病复发等机制坑，无一条办单业务坑"
                            "（控件契约/填表/风险值/参与人确认/验证码/列表状态等）——复盘须区分业务坑与机制坑，"
                            "机制坑不得占满逐坑行（2026-12-24 豆包230评估 P1-⑤）")

        if body.replace("**", "").strip() in ("",):
            errors.append("[第3段] 无实质内容")
        else:
            # 落点块豁免（2026-12-16 用户"把已写进硬规矩可核实放在第3段内容下面"定）：
            # 从"已写进硬规矩"/"可核实"标记行起至第3段末，是用户明确要求放在第3段的
            # 可核实落点声明块，含文件名/行号/三包同步/打包/落库等铺陈字样，整块豁免
            # 成果词与铺陈词判定；标记之前的措施行仍照常严判。
            VERIFY_MARK = "已写进硬规矩"
            for ln in seg3.splitlines():
                if not ln.strip():
                    continue
                if VERIFY_MARK in ln:
                    break  # 进入落点块，后面整块不再按成果词/铺陈词判
                neg = any(nk in ln for nk in NEG_MARKERS)
                tool_ctx = any(tk in ln for tk in TOOL_CONTEXT)
                if neg or tool_ctx:
                    continue  # 否定语境=描述规则边界；工具语境=描述闸门/脚本本身，均豁免
                plain = strip_quotes_and_bold(ln)
                has_order_ctx = any(c in plain for c in ORDER_CONTEXT)
                for w in FACT_STRONG:
                    if w in plain:
                        errors.append(f'[第3段] 混入办单成果词「{w}」：{ln.strip()[:60]}')
                if has_order_ctx:
                    for w in FACT_WEAK:
                        if w in plain:
                            errors.append(f'[第3段] 混入办单成果动词「{w}」：{ln.strip()[:60]}')
                for w in PAVE_WORDS:
                    if w in plain:
                        errors.append(f'[第3段] 混入铺陈词「{w}」：{ln.strip()[:60]}')

            # 第3段措施按"共有仓/私有仓"分类报告（2026-12-21 用户定，通用格式硬规矩）：
            # 在措施区（落点块标记之前）必须同时出现两组分类标题，缺任一 → 红灯。
            # 用整段第3段文本判（strip 引号避免误伤），否定语境行豁免（描述规则边界不算措施）。
            measure_zone = []
            for ln in seg3.splitlines():
                if VERIFY_MARK in ln:
                    break
                if any(nk in ln for nk in NEG_MARKERS):
                    continue
                measure_zone.append(strip_quotes_and_bold(ln))
            mz = "\n".join(measure_zone)
            has_shared = any(w in mz for w in CLASSIFY_SHARED)
            has_private = any(w in mz for w in CLASSIFY_PRIVATE)
            missing_cls = []
            if not has_shared:
                missing_cls.append("已推到共有仓")
            if not has_private:
                missing_cls.append("已推到私有仓")
            if missing_cls:
                errors.append("[第3段未分类] 第3段措施须按共有仓/私有仓两组分类报告，缺标题：" + "/".join(missing_cls) + "——须写「本次整改措施·已推到共有仓：」与「已推到私有仓措施：」两组各自编号列出（2026-12-21 用户定通用格式硬规矩）")

            # 分类栏"名实相符"（2026-12-21 用户"复盘标签名不副实/为过闸凑格式"后定）：
            # 栏里列了回退/核验/改配置等非推仓动作充数、无真推仓留痕、又没声明无推仓 → 红灯。
            # 否定语境行已在 measure_zone 过滤；此处用完整 seg3 的 classify_measures 再判。
            errors.extend(classify_genuineness_errors(seg3))

            # ★落点块逐项标明推送落点（2026-12-23 船长「这个推到哪里？要标明」追问后立，硬规矩，机器闸门）：
            # 落点块里列了具体文件/条款/锚点/参数键却全块无任何仓落点标识（vault/shared/实名仓/
            # 共有仓/私有仓/两仓/本地自检不推仓）→ 红灯 [落点未标仓]。闸门实测须标注"本地自检、不推仓"。
            vlines = seg3.splitlines()
            vstart = next((i for i, ln in enumerate(vlines) if VERIFY_MARK in ln), -1)
            if vstart >= 0:
                vblock = "\n".join(vlines[vstart:])
                has_item = bool(re.search(
                    r"[\w\-]+\.(md|py|json|sh|js)|锚点[:：]|§\s*\d|第\s*\d+\s*条|timing|rules-source|dispatch_guard",
                    vblock))
                WAREHOUSE_MARKS = ["vault", "shared", "实名仓", "共有仓", "私有仓", "两仓", "双仓",
                                   "本地自检", "不推仓", "不推", "两仓同版"]
                has_warehouse = any(w in vblock for w in WAREHOUSE_MARKS)
                if has_item and not has_warehouse:
                    errors.append(
                        "[落点未标仓] 第3段「已写进硬规矩，可核实」落点块列了具体文件/条款/锚点，"
                        "却全块未标明推送落点——须逐项或分组标注 → vault 实名仓／→ shared 共有仓／"
                        "→ 两仓（含脱敏镜像），闸门实测标注「本地自检、不推仓」（2026-12-23 船长定，总纲§7.5第43条）")

    # 第4段
    if 4 in segs and not segs[4].strip(" ：:*-\n"):
        errors.append("[第4段] 为空，必须列未落地项及理由（无则写「无」）")

    # 三单全景待办清单判定（2026-12-16 用户"复盘后要列明三单全景待办事项"后补）：
    # 四段之外须有三单待办清单：三类单据名齐全 + 至少出现状态词。缺则红灯。
    # 2026-12-16 用户加：清单须列明「会议结束时间」「预计离泊时间」两个字样，缺则红灯。
    TODO_DOCS = ["航次会议", "航次计划", "开航前自查"]
    TODO_STATUS = ["已办", "未办", "待", "红线", "停在", "进行中", "未建", "完结"]
    TODO_TIMES = ["会议结束", "离泊"]
    # 直接在原文判定：strip_quotes 是全篇状态机，遇到不配对的英文 " 会把后续内容吞掉
    # （三单清单在文末，正好被吞），故此处不做去引号，避免假阴性。
    missing_docs = [d for d in TODO_DOCS if d not in text]
    has_status = any(s in text for s in TODO_STATUS)
    missing_times = [t for t in TODO_TIMES if t not in text]
    if missing_docs or not has_status or missing_times:
        bits = []
        if missing_docs:
            bits.append("缺单据类" + "/".join(missing_docs))
        if not has_status:
            bits.append("无状态词")
        if missing_times:
            bits.append("缺时间字段" + "/".join(missing_times))
        errors.append("[三单待办] 复盘末尾未列三单全景待办清单（" + "、".join(bits) + "）——须列航次会议/航次计划/开航前自查三类各一行及状态，并写明会议结束时间、预计离泊时间")

    # ★状态来源判据（2026-12-21 用户"航次计划状态不对"追问后立，硬规矩）：
    # 报「航次计划」**终态**（已完结/已完成）时必须绑定正确的列表来源——li2 / CBHCJHList。
    # 背景：2026-12-21 20:13 那份复盘把 227 航次计划报成"已完结"，取证发现读的是
    # 「航次指令」列表 li1/CBHCZLList（指令一接收就"已完结"），不是航次计划列表。
    # 判据只对"终态"行生效——非终态（待船长审批/停在红线前）不要求来源标识，
    # 避免误伤合规复盘（收窄判据是闸门设计的通用原则：宁窄勿宽、宁可漏判不可误杀）。
    STATE_SRC_PLAN = ["li2", "CBHCJHList", "航次计划列表"]
    STATE_TERMINAL = ["已完结", "已完成"]
    WRONG_LIST = ["CBHCZLList", "航次指令"]
    # 判据范围＝三单待办清单段（从"三单全景待办"到文末），不扫全文——
    # 正文里"讲坑"时提到两个列表是正常的，只有【状态清单行】才是状态判据。
    tail = text
    for anchor in ["三单全景待办", "三单待办", "三单全景"]:
        idx = text.rfind(anchor)
        if idx >= 0:
            tail = text[idx:]
            break
    plan_lines = [ln for ln in tail.split("\n") if "航次计划" in ln]
    term_lines = [ln for ln in plan_lines if any(t in ln for t in STATE_TERMINAL)]
    if term_lines:
        has_src = any(any(s in ln for s in STATE_SRC_PLAN) for ln in plan_lines)
        # 错列判据只在【状态行】上做：同一行既报航次计划终态、又引用指令列表 → 混用
        wrong_ref = [ln for ln in term_lines if any(w in ln for w in WRONG_LIST)]
        if not has_src:
            errors.append(
                "[状态来源] 报航次计划「已完结/已完成」未绑定正确列表来源——须在写航次计划状态的同一行/清单里"
                "标出列表标识（li2 或 CBHCJHList 或 航次计划列表）。2026-12-21 教训：把「航次指令」列表 "
                "li1/CBHCZLList 的『已完结』当成航次计划状态（真实为待船长审批），指令一接收就已完结、"
                "不能代表计划状态"
            )
        elif wrong_ref:
            errors.append(
                "[状态来源] 航次计划状态行引用了「航次指令」列表（CBHCZLList）——航次计划状态只能取自 "
                "li2/CBHCJHList，指令状态只能说明指令环节，两者禁混用"
            )

    # ★不适用项数判据（2026-12-21 用户"三单全景待办，开航前自查，规则要求呈现不适用项数。
    # 你为什么没有？"追问后立，硬规矩）：
    # 总纲 §7.5「防走样元规矩」明写"自查办结报告固定含『本次〈重载/空载〉，不适用共 N 项』，
    # 不吐不算办结"，且用户 2026-12-21 口述"文末三单全景中开航前自查要包含不适勾选了几项"。
    # 踩坑实例：2026-12-21 20:31 那份复盘的三单清单里，自查行只写"进行中…三岗已全黑"，
    # **没写不适用项数**——规则早在 12-15 就立了，但没绑到"发出去"这个动作上，靠记性＝漏。
    # 判据：清单段内凡写「开航前自查」状态行，必须出现"不适用 N 项"字样（数字+项）。
    # 宁窄勿宽：只查清单段的状态行，不扫全文；只要求"不适用+数字+项"，不限定具体措辞。
    # ★例外（2026-12-21 当轮自测发现漏洞后定）：平台上**一项都没填**的自查单（未办/未建/
    #   尚未填报）确实还没有不适用数可报，这类行不要求——否则误伤合规复盘。
    #   但「进行中」且**判定已填完**的单子（各岗已提交、只剩船长确认）必须有项数——
    #   这正是 2026-12-21 20:31 那份复盘漏报的场景（227 判定已填却没报不适用数）。
    # 「不适用」后接数字即可（"不适用 10 项"/"不适用10"/"不适用10项"都算）——
    # 判据宁窄勿宽：只要求出现计数，不限定"项"字，避免误伤合规写法。
    NA_PAT = r"不适用\s*[0-9０-９一二三四五六七八九十]+\s*项?"
    NO_COUNT_YET = ["未办", "未建", "未填报", "尚未填", "未填", "待建", "未发起"]
    SC_STATE_WORDS = ["已完结", "已完成", "进行中", "未办", "已办", "待", "停在", "确认", "提交"]
    sc_lines = [ln for ln in tail.split("\n") if "开航前自查" in ln]
    need_lines = []
    for ln in sc_lines:
        # 排除"泛指提及"（非状态行）
        if not any(st in ln for st in SC_STATE_WORDS):
            continue
        # 一项都没填的单子 → 没有不适用数可报，不要求
        if any(y in ln for y in NO_COUNT_YET) and not re.search(NA_PAT, ln):
            continue
        need_lines.append(ln)
    if need_lines:
        bad_sc = [ln for ln in need_lines if not re.search(NA_PAT, ln)]
        if bad_sc:
            errors.append(
                "[不适用项数] 开航前自查状态行未呈现『不适用 N 项』——三单全景清单里凡写开航前自查状态，"
                "同一行必须带上不适用项数（如『不适用 10 项』）。依据：总纲 §7.5 防走样元规矩"
                "『自查办结报告固定含不适用共 N 项，不吐不算办结』+ 2026-12-21 用户口述"
                "『文末三单全景中开航前自查要包含不适勾选了几项』。缺项的写法如："
                + " / ".join(x.strip()[:60] for x in bad_sc[:3])
            )

    # ★清单制式判据（2026-12-22 用户"看看你写的什么狗屁东西／我现在搞这么多文字，
    # 是存心给我添堵，让我直接不要看吗？"追问后立，硬规矩）：
    # 上一份复盘的三单全景清单写成三大段散文（单段近 300 字、全篇超 900 字），
    # 把来源列表名、操作列枚举、统计口径、逐项列举、他人账号视角、历史已完结航次噪音
    # 全夹进清单行里。根因＝规范里有标准样本，但本脚本对清单只查「三类单据名齐不齐
    # ＋状态词＋两个时间」，不查行数/字数/取证细节——那坨长的照样绿灯通关。
    # 本判据把「一类一行、一行一句、禁夹带取证细节」代码化：
    #   ① 清单段内一类单据只许一行（航次会议/航次计划/开航前自查各 ≤1 行）
    #   ② 单行硬上限 60 字
    #   ③ 清单行内命中取证词表 → 红灯
    # 判据范围＝清单段（从"三单全景待办"锚点到文末，含其后的"未完结状态卡"块）。
    LIST_MAX_LEN = 60
    # 取证细节词表：这些属"取证过程"，不属"待办清单"。
    # 逐条列明来源列表名／操作列枚举／统计口径／逐项列举／他人账号视角／历史航次噪音。
    EVIDENCE_WORDS = [
        "来源", "操作列", "radio", "真读", "回读", "逐项", "统计口径",
        "CBHYJLList", "khqzclist", "CBHCJHList", "CBHCZLList", "CBHYJZLList",
        "确认 回退", "回退 终止", "终止 查看", "及更早", "及更早已", "视图",
        "通用 4", "散货船 10", "空载返程不适用",
    ]
    # 清单段分两块：**全景块**（当前航次，三类各一行）与**状态卡块**（跨航次未完结逐条列）。
    # 「一类单据只许一行」只对全景块生效——状态卡是按航次逐条列，天然会有多条同类单据。
    def _split_blocks(t):
        m = re.search(r"未完结状态卡", t)
        if m:
            return t[:m.start()], t[m.start():]
        return t, ""

    pano_block, card_block = _split_blocks(tail)

    def _is_list_row(ln):
        s = ln.strip()
        if not s:
            return False
        if s.startswith("#") or s.startswith("【"):
            return False
        # 标题行（含"三单全景待办"）与围栏标记不算内容行
        if "三单全景待办" in s and "航次计划：" not in s:
            return False
        if s in ("```", "---"):
            return False
        if re.match(r"^未完结状态卡", s):
            return False
        return True

    pano_rows = [ln for ln in pano_block.split("\n") if _is_list_row(ln)]
    card_rows = [ln for ln in card_block.split("\n") if _is_list_row(ln)]
    list_rows = pano_rows + card_rows
    # ① 一类单据只许一行（**仅全景块**）
    for doc in TODO_DOCS:
        cnt = sum(1 for ln in pano_rows if doc in ln)
        if cnt > 1:
            errors.append(
                "[清单制式] 『%s』在三单全景待办里出现 %d 行——一类单据只许一行"
                "（多个航次揉进同一行亦算超行，跨航次未完结项请归『未完结状态卡』逐条列）。"
                "依据：2026-12-22 用户定『一类一行、一行一句、禁夹带取证细节』"
                % (doc, cnt)
            )
    # ② 单行 60 字硬上限（两块都管）
    for ln in list_rows:
        n = len(ln.strip())
        if n > LIST_MAX_LEN:
            errors.append(
                "[清单制式] 清单行超 %d 字（实际 %d 字）——待办清单是给船长一眼看的驱动表，"
                "一行一句、只写『状态＋时间』，取证细节一律不进清单。超限行如：%s"
                % (LIST_MAX_LEN, n, ln.strip()[:70])
            )
    # ③ 取证细节词表（两块都管）
    # 豁免：航次计划行报终态（已完结/已完成）时，[状态来源] 判据**要求**同行情形带列表来源标识
    # （li2 / CBHCJHList / 航次计划列表），这是合规必写，不算"夹带取证细节"。
    # 不豁免的话会把 selftest 正例14b 误判红灯。
    STATE_TERMINAL_TXT = ["已完结", "已完成"]
    for ln in list_rows:
        hit = [w for w in EVIDENCE_WORDS if w in ln]
        if not hit:
            continue
        is_plan_terminal = ("航次计划" in ln and any(t in ln for t in STATE_TERMINAL_TXT))
        if is_plan_terminal:
            # 终态行只豁免"来源"与航次计划列表标识，其余取证词仍照拦
            hit = [w for w in hit if w not in ("来源", "CBHCJHList", "CBHCZLList")]
            if not hit:
                continue
        errors.append(
            "[清单制式] 清单行夹带取证细节（%s）——来源列表名/操作列枚举/统计口径/逐项列举/"
            "他人账号视角/历史已完结航次噪音属取证过程，不属待办清单，请删。行如：%s"
            % ("、".join(hit[:4]), ln.strip()[:70])
        )

    # ★GF-46 留痕声明不实（2026-12-24 豆包230复盘称"留痕随 909ad7b 推私有仓"，
    #   实际 .gitignore 排除 **/references/preflight-logs/，该 commit 一条留痕都没有）：
    #   凡复盘声称"随 <hash> 推仓"，必须真能从该 commit 查到留痕文件，否则红灯。
    try:
        import subprocess
        for h in sorted(set(re.findall(r"随\s*[`']?([0-9a-f]{7,12})[`']?\s*推(?:私有仓|共有仓|两仓)", text))):
            got = False
            for repo in ("/workspace/{{船名}}规则包", "/workspace/ship-dispatch-shared"):
                if not os.path.isdir(repo):
                    continue
                r = subprocess.run(["git", "-C", repo, "show", "--stat", "--format=", h],
                                   capture_output=True, text=True, timeout=8)
                if r.returncode == 0 and re.search(r"preflight-logs|\.actions|\.checklist\.md|\.manifest\.json", r.stdout):
                    got = True
                    break
            if not got:
                errors.append(
                    "[留痕声明不实] 复盘称留痕随 %s 推仓，但该 commit 查无 preflight-logs 留痕文件"
                    "（.gitignore 已排除 **/references/preflight-logs/）；禁把未进仓的本地留痕写成『已推仓』（GF-46）" % h)
    except Exception:
        pass

    return errors



def _selftest_time_span(seconds_ago_start=600, seconds_ago_end=300):
    """返回『起止区间＋时长』字符串——selftest 用，避免静态样例在某个时刻变成『未来时刻』而误判。
    ★2026-12-28 修（跨零点假红）：旧版用 (now - X) % 86400，当 00:00–00:10（now<600）时
    回绕到昨天 23:5x，被『耗时·终点未来』判据 t_end > now_sec 当成未来时刻 → review_guard
    与 sync_rules 假红、卡发布。改为 clamp 到当天 [0, now]：终点=now-1 秒、起点=max(0,
    终点-区间长)，永不回绕、终点恒早于当前墙钟、时长由起止相减自洽。"""
    n = time.localtime()
    now = n.tm_hour * 3600 + n.tm_min * 60 + n.tm_sec
    s1 = max(0, now - 1)
    s0 = max(0, s1 - (seconds_ago_start - seconds_ago_end))
    fmt = lambda x: "%02d:%02d:%02d" % (x // 3600, (x % 3600) // 60, x % 60)
    dur = s1 - s0
    return "%s–%s，%02d:%02d:%02d" % (fmt(s0), fmt(s1), dur // 3600, (dur % 3600) // 60, dur % 60)


def selftest():
    TSPAN = _selftest_time_span()  # 动态『过去的』起止区间，避免静态样例在某时刻成为未来时刻
    good = """【复盘行动 · 测试】
1. 本次耗时：{TSPAN}；环节：写回00:03:00｜打包00:02:00；登录无。
2. 复盘发现：软约束走样，属返工成本。
3. 已落地整改与提速：
本次整改措施·已推到共有仓（提交 `b389d7e` 已 push 至 `origin/master`）：
1. 把回核改成脚本闸门，红灯发不出去。
2. 第3段格式规范推共有仓，双写实名侧。
已推到私有仓措施（提交 `3ce740a` 已 push 至 `origin/master`）：
1. 本船时限台账补记本次用时，实名侧留存。
- 已写进硬规矩，可核实：00-规则总纲.md §7.5 第4条 → 两仓；闸门实测（本地自检、不推仓）全过。
4. 未落地项及理由：无。

三单全景待办（当前航次224，会议结束14:38、预计离泊16:45）：
- 航次会议：已办，会议结束时间14:38。
- 航次计划：停在红线前，预计离泊时间16:45。
- 开航前自查：未办（尚未填报，无不适用项数）。""".format(TSPAN=TSPAN)
    bad = """【复盘行动 · 测试】
1. 本次耗时：约7分钟；环节：办单。
2. 复盘发现：返工。
3. 已落地整改与提速：
- 223自查、223会议补办到各自红线前，三单闭环。
- 写回三套包，两包同步，自检通过。
4. 未落地项及理由：无。"""
    # 反例2：第2段承认执行走样，第3段却写"本次无新增"→ 写无（认错不改），必须拦住
    bad2 = """【复盘行动 · 测试】
1. 本次耗时：{TSPAN}；环节：无。
2. 复盘发现：当日首次三单全景与三账号同时在线两条规则执行走样，属返工成本。
3. 已落地整改与提速：本次无新增。
4. 未落地项及理由：无。""".format(TSPAN=TSPAN)
    # 反例4：第2段没认错、确实无整改，第3段写"本次无新增"→ 照样红灯（2026-12-16 用户
    # "禁的是无，包括确实没有改正措施的无"）。无条件禁无，不区分是否认错。
    bad4 = """【复盘行动 · 测试】
1. 本次耗时：{TSPAN}；环节：无。
2. 复盘发现：纯查证任务，逐层回读核实，未发现异常。
3. 已落地整改与提速：本次无新增。
4. 未落地项及理由：无。""".format(TSPAN=TSPAN)
    eg = check(good)
    eb = check(bad)
    e2 = check(bad2)
    ok = True
    if eg:
        print("❌ selftest 失败：合规样例被误判红灯")
        for e in eg: print("   ", e)
        ok = False
    else:
        print("✅ 合规样例 → 绿灯")
    if not eb:
        print("❌ selftest 失败：违规样例没被拦住")
        ok = False
    else:
        print(f"✅ 违规样例(办单成果词) → 红灯（拦住 {len(eb)} 处）")
        for e in eb[:6]: print("   ", e)
    if not any("第3段写无" in e for e in e2):
        print("❌ selftest 失败：认错不改(写无)样例没被拦住")
        ok = False
    else:
        print(f"✅ 违规样例(认错不改→写无) → 红灯（拦住 {len(e2)} 处）")
        for e in e2[:6]: print("   ", e)
    # 反例4：确实无整改也写"无" → 无条件禁无，必须拦住
    e4 = check(bad4)
    if not any("第3段写无" in e for e in e4):
        print("❌ selftest 失败：确实无整改写无的样例没被拦住")
        ok = False
    else:
        print(f"✅ 违规样例(确实无整改也写无) → 红灯（拦住 {len(e4)} 处）")
        for e in e4[:6]: print("   ", e)
    # 反例3：第3段立了新硬规矩却无当轮真跑留痕 → 立规未真跑，必须拦住
    bad3 = """【复盘行动 · 测试】
1. 本次耗时：{TSPAN}；环节：无。
2. 复盘发现：软约束走样，属返工成本。
3. 已落地整改与提速：
- 把三单全景须真读写进总纲，收紧为新硬规矩。
4. 未落地项及理由：无。""".format(TSPAN=TSPAN)
    e3 = check(bad3)
    if not any("立规未真跑" in e for e in e3):
        print("❌ selftest 失败：立规未真跑样例没被拦住")
        ok = False
    else:
        print(f"✅ 违规样例(立规未真跑) → 红灯（拦住 {len(e3)} 处）")
        for e in e3[:6]: print("   ", e)
    # 反例5：第2段点出办单坑（账号token重登卡住），全文无双写留痕 → 必须拦住
    bad5 = """【复盘行动 · 测试】
1. 本次耗时：{TSPAN}；环节：无。
2. 复盘发现：{{大副}}账号token失效、重登卡住，属返工成本。
3. 已落地整改与提速：
- 把token统一开工探活写进总纲，收紧为硬规矩，真跑验证通过。
4. 未落地项及理由：无。

三单全景待办（当前航次224，会议结束14:38、预计离泊16:45）：
- 航次会议：已办，会议结束时间14:38。
- 航次计划：停在红线前，预计离泊时间16:45。
- 开航前自查：未办（尚未填报，无不适用项数）。""".format(TSPAN=TSPAN)
    # 反例5 含真实人名"{{大副}}"，但闸门判据是办单坑词，与实名无关；此处仅验证双写判定
    e5 = check(bad5)
    if not any("未双写" in e for e in e5):
        print("❌ selftest 失败：办单坑未双写样例没被拦住")
        ok = False
    else:
        print(f"✅ 违规样例(办单坑未双写) → 红灯（拦住 {len(e5)} 处）")
        for e in e5[:6]: print("   ", e)
    # 反例6（2026-12-21）：第2段认错git流程走样，第3段写"无新增整改项/待您定"搪塞 → 必须拦住
    bad6 = """【复盘行动 · 测试】
1. 本次耗时：{TSPAN}；环节：无。
2. 复盘发现：vault 两次 push 前未显式 pull，用查落后=0代替，流程违规属实。
3. 已落地整改与提速：本次为查询核实，未改规则、无新增整改项，无 fixes 台账条目可贴。（是否写回闸门待您定）
4. 未落地项及理由：无。""".format(TSPAN=TSPAN)
    e6 = check(bad6)
    if not any("第3段写无" in e for e in e6):
        print("❌ selftest 失败：认错不改+搪塞词样例没被拦住")
        ok = False
    else:
        print(f"✅ 违规样例(认错不改·搪塞词) → 红灯（拦住 {len(e6)} 处）")
        for e in e6[:6]: print("   ", e)
    # 反例7（2026-12-21）：第2段点git流程坑但全文无双写留痕 → 必须拦住
    bad7 = """【复盘行动 · 测试】
1. 本次耗时：{TSPAN}；环节：无。
2. 复盘发现：git push 前漏 pull 的流程走样，属执行违规。
3. 已落地整改与提速：把 push 前先 pull 写进总纲，收紧为硬规矩，真跑验证通过。
4. 未落地项及理由：无。

三单全景待办（当前航次224，会议结束14:38、预计离泊16:45）：
- 航次会议：已办，会议结束时间14:38。
- 航次计划：停在红线前，预计离泊时间16:45。
- 开航前自查：未办（尚未填报，无不适用项数）。""".format(TSPAN=TSPAN)
    e7 = check(bad7)
    if not any("未双写" in e for e in e7):
        print("❌ selftest 失败：git流程坑未双写样例没被拦住")
        ok = False
    else:
        print(f"✅ 违规样例(git流程坑未双写) → 红灯（拦住 {len(e7)} 处）")
        for e in e7[:6]: print("   ", e)
    # 反例8（2026-12-21）：第3段措施未按共有仓/私有仓分类 → 必须拦住
    bad8 = """【复盘行动 · 测试】
1. 本次耗时：{TSPAN}；环节：无。
2. 复盘发现：格式走样，属执行违规。
3. 已落地整改与提速：
- 把回核改成脚本闸门，红灯发不出去。
- 第3段边界写进总纲，实测通过。
4. 未落地项及理由：无。

三单全景待办（当前航次224，会议结束14:38、预计离泊16:45）：
- 航次会议：已办，会议结束时间14:38。
- 航次计划：停在红线前，预计离泊时间16:45。
- 开航前自查：未办（尚未填报，无不适用项数）。""".format(TSPAN=TSPAN)
    e8 = check(bad8)
    if not any("第3段未分类" in e for e in e8):
        print("❌ selftest 失败：第3段未分类样例没被拦住")
        ok = False
    else:
        print(f"✅ 违规样例(第3段未分类) → 红灯（拦住 {len(e8)} 处）")
        for e in e8[:6]: print("   ", e)
    # 反例9（2026-12-21）：分类栏列的全是本地回退/核验/改配置等非推仓动作充数 → 必须拦住
    bad9 = """【复盘行动 · 测试】
1. 本次耗时：{TSPAN}；环节：无。
2. 复盘发现：回退口径走样，属执行违规。
3. 已落地整改与提速：
本次整改措施·已推到共有仓：
无新推内容——本次为回退到已推的版本A，版本A口径此前已在共有仓，无需新增。
已推到私有仓措施：
①文件回版本A：git checkout 撤销 vault 三文件+shared 四文件；核验关键词清零。
②定时任务回版本A：改回每7天保鲜；去掉措辞还原。
③核验：两仓工作区干净、HEAD=origin 一致、交付物在位、台账闸过。
4. 未落地项及理由：无。

三单全景待办（当前航次224，会议结束14:38、预计离泊16:45）：
- 航次会议：已办，会议结束时间14:38。
- 航次计划：停在红线前，预计离泊时间16:45。
- 开航前自查：未办（尚未填报，无不适用项数）。""".format(TSPAN=TSPAN)
    e9 = check(bad9)
    if not any("名实不符" in e for e in e9):
        print("❌ selftest 失败：分类栏拿回退动作充数样例没被拦住")
        ok = False
    else:
        print(f"✅ 违规样例(分类栏名实不符·回退充数) → 红灯（拦住 {len(e9)} 处）")
        for e in e9[:6]: print("   ", e)
    # 合规样例9b：如实声明"本次无推仓动作"，不该被名实不符误判
    # ★2026-12-24 GF-52 修：合规样例两栏都要**明确声明**无推仓——
    #   原样例只在私有仓栏声明，��有仓栏写「无需新增」这种含混表述；
    #   而「已推到X仓措施」这个栏名本身就承诺了"推过"，栏下写含混话＝名实不符，
    #   判红是对的。合规示范应当把两栏都写成明确声明。
    good9b = bad9.replace(
        "无新推内容——本次为回退到已推的版本A，版本A口径此前已在共有仓，无需新增。",
        "本次无推仓动作（本轮为回退/核验，无新增推仓）；版本A口径此前已在共有仓，本轮无需重复推送。").replace(
        "①文件回版本A：git checkout 撤销 vault 三文件+shared 四文件；核验关键词清零。\n②定时任务回版本A：改回每7天保鲜；去掉措辞还原。\n③核验：两仓工作区干净、HEAD=origin 一致、交付物在位、台账闸过。",
        "本次无推仓动作（本轮为回退/核验，无新增推仓）；真整改已双写推共有仓，见上组。")
    e9b = check(good9b)
    # ★2026-12-25 GF-56：同时断言不得被「搪塞词」误杀——法定声明句含"无新增推仓"，
    #   原 selftest 只查"名实不符"，这条自相矛盾的红灯一直漏过。
    if any("名实不符" in e for e in e9b) or any("第3段写无" in e for e in e9b):
        print("❌ selftest 失败：如实声明无推仓的合规样例被误判（名实不符/搪塞词）")
        for e in e9b: print("   ", e)
        ok = False
    else:
        print("✅ 合规样例(如实声明无推仓) → 绿灯（未被名实不符/搪塞词误判）")
    # 反例10（2026-12-21）：第2段把多个办单坑压缩成一句概括、未逐条列 → 必须拦住
    bad10 = """【复盘行动 · 227 去程航次计划】
1. 本次耗时：{TSPAN}；环节：建单00:02:00 填表00:20:37 提交00:04:00 确认00:03:29；登录往返9次。
2. 复盘发现：慢在两处：登录9次往返约00:04:30；风险行控件返工约00:06:00，其中三项是假阴性排查。{{大副}}账号token失效重登卡住，属返工成本。
3. 已落地整改与提速：
- 把坑清单写进航次计划技能SKILL.md，收紧为硬规矩，实测通过。
- 同步写进 community 脱敏公共仓。
4. 未落地项及理由：会话压缩本身无法从平台侧消除。

三单全景待办（当前航次227，会议结束18:58、预计离泊20:30）：
- 航次会议：待确认，会议结束时间18:58。
- 航次计划：待船长审批，预计离泊时间20:30。
- 开航前自查：进行中。""".format(TSPAN=TSPAN)
    e10 = check(bad10)
    if not any("逐条列明" in e or "被概括" in e for e in e10):
        print("❌ selftest 失败：第2段坑被压缩成概括句的样例没被拦住")
        ok = False
    else:
        print(f"✅ 违规样例(第2段坑被概括未逐条列) → 红灯（拦住 {len(e10)} 处）")
        for e in e10[:6]: print("   ", e)
    # 正例11（2026-12-21）：第2段逐条列出 4 个坑（带编号），不应被"逐条列明"闸门误判
    good11 = """【复盘行动 · 227 去程航次计划】
1. 本次耗时：{TSPAN}；环节：建单00:02:00 填表00:20:37 提交00:04:00 确认00:03:29；登录往返9次。
2. 复盘发现：本轮踩的坑逐条列明：
① 同一标签连登三账号互相顶掉 token，返工成本，已写回总纲登录细则。
② "是否补录"弹层挡住表单导致填表被打断，返工成本，已写回技能。
③ 可能性行0-4 填不上而行5/6成功，返工成本，已写回技能并校正form-schema。
④ 审核层默认下一执行人是{{海务}}，属固定成本，按规矩未盲点已报用户。
3. 已落地整改与提速：
- 把 18 条坑位清单写进航次计划技能SKILL.md，收紧为硬规矩，实测通过。
- 同步写进 community 脱敏公共仓。
4. 未落地项及理由：会话压缩本身无法从平台侧消除。

三单全景待办（当前航次227，会议结束18:58、预计离泊20:30）：
- 航次会议：待确认，会议结束时间18:58。
- 航次计划：待船长审批，预计离泊时间20:30。
- 开航前自查：进行中。""".format(TSPAN=TSPAN)
    e11 = check(good11)
    if any("逐条列明" in e or "被概括" in e for e in e11):
        print("❌ selftest 失败：逐条列坑的合规样例被误判")
        for e in e11[:6]: print("   ", e)
        ok = False
    else:
        print("✅ 合规样例(第2段逐条列坑) → 绿灯（未被误判）")

    # 反例13（2026-12-21）：报航次计划状态但未绑定 li2/CBHCJHList 来源 → 应红 [状态来源]
    bad13 = """【复盘行动 · 227 状态误报】
1. 本次耗时：{TSPAN}；环节：真读平台00:00:30。
2. 复盘发现：① 读列表读错页签，把指令状态当计划状态，返工成本。
3. 已落地整改与提速：
本次整改措施·已推到共有仓：
1. 把状态来源判据写进闸门，红灯发不出去。
已推到私有仓措施：
1. 总纲补状态真读条，实名侧留存。
4. 未落地项及理由：无。

三单全景待办（当前航次227，会议结束18:58、预计离泊20:30）：
- 航次会议：待确认，会议结束时间18:58。
- 航次计划：已完结，预计离泊时间20:30。
- 开航前自查：进行中。""".format(TSPAN=TSPAN)
    e13 = check(bad13)
    if not any("状态来源" in e for e in e13):
        print("❌ selftest 失败：报航次计划状态未绑来源的样例没被拦住")
        ok = False
    else:
        print("✅ 违规样例(航次计划状态未绑列表来源) → 红灯（拦住）")
        for e in e13[:4]:
            if "状态来源" in e: print("   ", e)

    # 正例13b：带 li2/CBHCJHList 来源标识 → 不应被 [状态来源] 误判
    good13 = """【复盘行动 · 227 状态真读】
1. 本次耗时：{TSPAN}；环节：真读平台00:04:00 写回00:02:00。
2. 复盘发现：① 读列表读错页签，把指令状态当计划状态，返工成本，已写回技能。
3. 已落地整改与提速：
本次整改措施·已推到共有仓：
1. 把状态来源判据写进闸门，红灯发不出去。
已推到私有仓措施：
1. 总纲补状态真读条，实名侧留存。
4. 未落地项及理由：无。

三单全景待办（当前航次227，会议结束18:58、预计离泊20:30）：
- 航次会议：待确认，会议结束时间18:58。
- 航次计划：已完结（来源 航次计划列表 CBHCJHList / li2），预计离泊时间20:30。
- 开航前自查：进行中，43 项＝是 33／否 0／不适用 10 项。""".format(TSPAN=TSPAN)
    e13b = check(good13)
    if any("状态来源" in e for e in e13b):
        print("❌ selftest 失败：带来源标识的合规样例被误判")
        for e in e13b[:6]: print("   ", e)
        ok = False
    else:
        print("✅ 合规样例(航次计划状态带列表来源) → 绿灯（未被误判）")
    # 反例14（2026-12-21）：自查状态行漏「不适用 N 项」→ 应红 [不适用项数]
    bad14 = """【复盘行动 · 自查不适用项数】
1. 本次耗时：{TSPAN}；环节：真读平台00:03:00。
2. 复盘发现：① 三单全景自查行漏不适用项数，返工成本。
3. 已落地整改与提速：
本次整改措施·已推到共有仓：
1. 把不适用项数判据写进闸门，红灯发不出去。
已推到私有仓措施：
1. 总纲补不适用项数条，实名侧留存。
4. 未落地项及理由：无。

三单全景待办（当前航次227，会议结束18:58、预计离泊20:30）：
- 航次会议：待确认，会议结束时间18:58。
- 航次计划：已完结（来源 航次计划列表 CBHCJHList / li2），预计离泊时间20:30。
- 开航前自查：进行中，三岗已全黑、船长确认前停等放行。""".format(TSPAN=TSPAN)
    e14 = check(bad14)
    if not any("不适用项数" in e for e in e14):
        print("❌ selftest 失败：自查行漏『不适用 N 项』的样例没被拦住")
        ok = False
    else:
        print("✅ 违规样例(自查行漏不适用项数) → 红灯（拦住）")
        for e in e14[:4]:
            if "不适用项数" in e: print("   ", e)

    # 正例14b：自查行带「不适用 N 项」→ 不应被 [不适用项数] 误判
    good14 = """【复盘行动 · 自查不适用项数】
1. 本次耗时：{TSPAN}；环节：真读平台00:03:00。
2. 复盘发现：① 三单全景自查行漏不适用项数，返工成本，已写回技能。
3. 已落地整改与提速：
本次整改措施·已推到共有仓：
1. 把不适用项数判据写进闸门，红灯发不出去。
已推到私有仓措施：
1. 总纲补不适用项数条，实名侧留存。
4. 未落地项及理由：无。

三单全景待办（当前航次227，会议结束18:58、预计离泊20:30）：
- 航次会议：待确认，会议结束时间18:58。
- 航次计划：已完结（来源 航次计划列表 CBHCJHList / li2），预计离泊时间20:30。
- 开航前自查：进行中，43 项＝是 33／否 0／不适用 10 项，船长确认前停等放行。""".format(TSPAN=TSPAN)
    e14b = check(good14)
    if any("不适用项数" in e for e in e14b):
        print("❌ selftest 失败：带『不适用 N 项』的合规样例被误判")
        for e in e14b:
            if "不适用项数" in e: print("   ", e)
        ok = False
    else:
        print("✅ 合规样例(自查行带不适用项数) → 绿灯（未被误判）")

    # 反例15（2026-12-22）：三单全景清单写成三大段散文——超行/超字/夹带取证细节 → 应红 [清单制式]
    # 用真踩坑那份的形态：每个航次三类单据揉进一行，还夹来源列表名、操作列、统计口径、历史噪音。
    bad15 = """【复盘行动 · 清单制式】
1. 本次耗时：{TSPAN}；环节：真读平台00:03:00。
2. 复盘发现：① 三单全景清单写成大段散文，返工成本，已写回规范。
3. 已落地整改与提速：
本次整改措施·已推到共有仓：
1. 把清单制式判据写进闸门，红灯发不出去。
已推到私有仓措施：
1. 复盘规范补清单制式条，实名侧留存。
4. 未落地项及理由：无。

三单全景待办（当前航次227B，会议结束08:00、预计离泊08:30）：
- 航次会议：227B 会议未建（返程按既有口径默认不办，只报不办；若照办则会议结束时间 2026-12-22 08:00）；227 去程会议单存在、状态待确认（{{船长}}侧「确认」＝红线未点）；226B 及更早已完结。预计离泊时间 2026-12-22 08:30。
- 航次计划：227B 待船长审批（{{船长}}侧 li2/CBHCJHList 真读，预离 2026-12-22 08:30:00、预抵 2026-12-22 13:00:00）；227 去程 待船长审批；226B 及更早已完成；当前页无「船长确认」按钮行。预计离泊时间 2026-12-22 08:30。
- 开航前自查：227B 进行中，三岗（{{大副}} 29／{{轮机长}} 8／{{船长}} 6）已交、检查人全部转黑，停在「确认」前（{{船长}}侧操作列＝确认 回退 终止 查看）；43 项＝是 29／否 0／不适用 14 项；{{大副}}侧同单操作列＝查看。""".format(TSPAN=TSPAN)
    e15 = check(bad15)
    if not any("清单制式" in e for e in e15):
        print("❌ selftest 失败：清单超行/超字/夹带取证细节的样例没被拦住")
        ok = False
    else:
        print("✅ 违规样例(清单大段散文) → 红灯（拦住）")
        for e in e15[:4]:
            if "清单制式" in e: print("   ", e)

    # 正例15b（2026-12-22）：用户点头的样本 C 形态 → 绿灯（不得误判）
    good15 = """【复盘行动 · 清单制式】
1. 本次耗时：{TSPAN}；环节：真读平台00:03:00。
2. 复盘发现：① 三单全景清单写成大段散文，返工成本，已写回规范。
3. 已落地整改与提速：
本次整改措施·已推到共有仓：
1. 把清单制式判据写进闸门，红灯发不出去。
已推到私有仓措施：
1. 复盘规范补清单制式条，实名侧留存。
4. 未落地项及理由：无。

三单全景待办（当前航次227B，会议结束08:00、预计离泊08:30）：
- 航次会议：未建（返程默认不办）。
- 航次计划：待船长审批，预计离泊时间 2026-12-22 08:30。
- 开航前自查：进行中，43项＝是29／否0／不适用14，停在船长确认前。

未完结状态卡：
- 227 航次会议：待确认，会议结束时间 2026-12-21 18:58
- 227 航次计划：待船长审批，预计离泊时间 2026-12-21 20:30
- 227B 航次计划：待船长审批，预计离泊时间 2026-12-22 08:30
- 227B 开航前自查：进行中，待船长确认""".format(TSPAN=TSPAN)
    e15b = check(good15)
    if any("清单制式" in e for e in e15b):
        print("❌ selftest 失败：样本C（用户点头的清单形态）被误判红灯")
        for e in e15b:
            if "清单制式" in e: print("   ", e)
        ok = False
    else:
        print("✅ 合规样例(样本C 清单形态) → 绿灯（未被误判）")

    # 反例16（2026-12-22）：第1段耗时终点写成未来时刻 → 应红 [耗时·终点未来]
    now_s = time.localtime()
    now_sec = now_s.tm_hour * 3600 + now_s.tm_min * 60 + now_s.tm_sec

    def _hms(sec_of_day):
        sec_of_day %= 86400
        return "%02d:%02d:%02d" % (sec_of_day // 3600, (sec_of_day % 3600) // 60, sec_of_day % 60)

    future = (now_sec + 3600) % 86400
    fut_txt = _hms(future)
    start_txt = _hms(max(0, now_sec - 600))
    bad16 = (
        "【复盘行动 · 耗时终点未来反例】\n"
        "1. 本次耗时：%s–%s，00:30:00；环节：取证00:10:00。\n"
        "2. 复盘发现：① 某项执行走样，属返工成本。\n"
        "3. 已落地整改与提速：\n"
        "本次整改措施·已推到共有仓：\n"
        "一、通用坑补一条。\n"
        "已推到私有仓措施：\n"
        "一、总纲立一条。\n"
        "   已写进硬规矩，可核实：总纲某条 → 两仓。\n"
        "4. 未落地项及理由：某项待定。\n"
        "\n三单全景待办（当前航次224B，会议结束00:30、预计离泊01:00）：\n"
        "- 航次会议：已办，会议结束时间00:30。\n"
        "- 航次计划：待船长审批，预计离泊时间 2026-12-17 01:00。\n"
        "- 开航前自查：未办（尚未填报，无不适用项数）。\n"
    ) % (start_txt, fut_txt)
    e16 = check(bad16)
    if not any("耗时·终点未来" in e for e in e16):
        print("❌ selftest 失败：第1段耗时终点写成未来时刻未被拦")
        ok = False
    else:
        print("✅ 反例16（第1段耗时终点＝未来时刻）→ 红灯拦下（耗时·终点未来）")

    # 正例16b：终点＝真实当前时刻之前、总时长自洽 → 不得误判
    start_sec16b = max(0, now_sec - 600)
    end_sec16b = max(0, now_sec - 300)
    s16b = _hms(start_sec16b)
    e16b_txt = _hms(end_sec16b)
    dur16b = end_sec16b - start_sec16b
    ok16b = (
        "【复盘行动 · 耗时合规正例】\n"
        "1. 本次耗时：%s–%s，%02d:%02d:%02d；环节：取证00:04:00｜整改00:06:00。\n"
        "2. 复盘发现：① 某项执行走样，属返工成本。\n"
        "3. 已落地整改与提速：\n"
        "本次整改措施·已推到共有仓：\n"
        "一、通用坑补一条。\n"
        "已推到私有仓措施：\n"
        "一、总纲立一条。\n"
        "   已写进硬规矩，可核实：总纲某条 → 两仓。\n"
        "4. 未落地项及理由：某项待定。\n"
        "\n三单全景待办（当前航次224B，会议结束00:30、预计离泊01:00）：\n"
        "- 航次会议：已办，会议结束时间00:30。\n"
        "- 航次计划：待船长审批，预计离泊时间 2026-12-17 01:00。\n"
        "- 开航前自查：未办（尚未填报，无不适用项数）。\n"
    ) % (s16b, e16b_txt, dur16b // 3600, (dur16b % 3600) // 60, dur16b % 60)
    e16b = check(ok16b)
    if any("耗时·" in e for e in e16b):
        print("❌ selftest 失败：合规耗时被误判")
        for e in e16b:
            if "耗时·" in e: print("   ", e)
        ok = False
    else:
        print("✅ 正例16b（第1段耗时终点真实且时长自洽）→ 绿灯（未被误判）")

    # 反例17（2026-12-23）：落点块列了具体文件/条款/锚点却全块未标仓 → 红灯 [落点未标仓]
    bad17 = (
        "【复盘行动 · 落点未标仓反例】\n"
        "1. 本次耗时：%s–%s，%02d:%02d:%02d；环节：取证00:04:00｜整改00:06:00。\n"
        "2. 复盘发现：\n"
        "① 落点未标仓，属复盘格式走样，根因是规则无强制执行点。\n"
        "② 混列实名与脱敏文件未标仓，属复盘格式走样，分不清推到哪里。\n"
        "③ 闸门实测与推仓动作混列冒充已推仓，属漏标走样。\n"
        "3. 已落地整改与提速：\n"
        "本次整改措施·已推到共有仓（提交 `b389d7e` 已 push 至 `origin/master`）：\n"
        "一、把落点标仓写进 community 脱敏公共仓。\n"
        "已推到私有仓措施（提交 `3ce740a` 已 push 至 `origin/master`）：\n"
        "一、总纲立一条。\n"
        "   已写进硬规矩，可核实：总纲〔锚点:RG-TEST〕、rules-source.json 的 timing 键、dispatch_guard.py；闸门实测全过。\n"
        "4. 未落地项及理由：某项待定。\n"
        "\n三单全景待办（当前航次224B，会议结束00:30、预计离泊01:00）：\n"
        "- 航次会议：已办，会议结束时间00:30。\n"
        "- 航次计划：待船长审批，预计离泊时间 2026-12-17 01:00。\n"
        "- 开航前自查：未办（尚未填报，无不适用项数）。\n"
    ) % (s16b, e16b_txt, dur16b // 3600, (dur16b % 3600) // 60, dur16b % 60)
    e17 = check(bad17)
    if not any("落点未标仓" in e for e in e17):
        print("❌ selftest 失败：落点块列具体项却未标仓未被拦")
        ok = False
    else:
        print("✅ 反例17（落点块未标仓）→ 红灯拦下（落点未标仓）")

    # 正例17b：落点块逐项标明推送落点、闸门实测标「本地自检、不推仓」→ 绿灯
    good17b = bad17.replace(
        "总纲〔锚点:RG-TEST〕、rules-source.json 的 timing 键、dispatch_guard.py；闸门实测全过。",
        "总纲〔锚点:RG-TEST〕→ 两仓；rules-source.json 的 timing 键 → 两仓脱敏镜像；dispatch_guard.py → 两仓；"
        "闸门实测（本地自检、不推仓）：sync_rules 33过0败。")
    e17b = check(good17b)
    if e17b:
        print("❌ selftest 失败：落点标仓合规样例被误判")
        for e in e17b: print("   ", e)
        ok = False
    else:
        print("✅ 正例17b（落点逐项标仓＋闸门实测标注本地自检）→ 绿灯")

    # 反例18（2026-12-24 豆包230评估 P1-⑤）：办单轮第2段全是机制坑、无一条业务坑 → 红
    bad18 = (
        "【复盘行动 · 业务坑缺席反例】\n"
        "1. 本次耗时：%s–%s，%02d:%02d:%02d；环节：{{船长}}登录00:01:30｜填表00:03:00｜发起00:02:00；账号认证2次。\n"
        "2. 复盘发现：\n"
        "① 复盘迟发，属汇报机制走样，根因是规则无强制执行点。\n"
        "② 先拉未报，属汇报机制走样，根因是规则无强制执行点。\n"
        "③ 同病复发，属机制走样，根因是规则无强制执行点。\n"
        "3. 已落地整改与提速：\n"
        "本次整改措施·已推到共有仓：\n"
        "一、把口径写进 community 脱敏公共仓；新坑已落 community/pitfalls/规则与复盘坑.md 坑库篇目。\n"
        "已推到私有仓措施：\n"
        "一、总纲立一条。\n"
        "   已写进硬规矩，可核实：总纲〔锚点:RG-TEST〕→ 两仓；闸门实测（本地自检、不推仓）全过。\n"
        "4. 未落地项及理由：无。\n"
        "\n三单全景待办（当前航次230，会议结束00:30、预计离泊01:00）：\n"
        "- 航次会议：无该单，会议结束时间00:30。\n"
        "- 航次计划：待船长审批，预计离泊时间 2026-12-24 01:00。\n"
        "- 开航前自查：无该单，本次未建。\n"
    ) % (s16b, e16b_txt, dur16b // 3600, (dur16b % 3600) // 60, dur16b % 60)
    e18 = check(bad18)
    if not any("第2段全为机制坑" in e for e in e18):
        print("❌ selftest 失败：办单轮全机制坑未被拦", e18)
        ok = False
    else:
        print("✅ 反例18（办单轮第2段全机制坑）→ 红灯拦下（第2段全为机制坑）")

    # 正例18b：办单轮第2段含真实业务坑 → 不误红
    good18b = bad18.replace(
        "① 复盘迟发，属汇报机制走样，根因是规则无强制执行点。",
        "① 填表时 xm-select 控件异步渲染假阴性坑，属控件契约走样，根因是未两次回读一致才作数。")
    e18b = check(good18b)
    if any("第2段全为机制坑" in e for e in e18b):
        print("❌ selftest 失败：含业务坑的合规样例被误判", e18b)
        ok = False
    else:
        print("✅ 正例18b（办单轮含业务坑）→ 绿灯（未被误判）")

    # 反例19（2026-12-24 GF-46）：复盘称留痕随 <hash> 推仓，但该 commit 查无 preflight-logs → 红灯
    bad19 = good18b + "\n附：本轮留痕随 `0000000` 推私有仓。\n"
    e19 = check(bad19)
    if not any("留痕声明不实" in e for e in e19):
        print("❌ selftest 失败：留痕声明不实样例没被拦住", e19)
        ok = False
    else:
        print("✅ 反例19（留痕随空commit推仓）→ 红灯拦下（留痕声明不实）")

    # ★2026-12-24 GF-52 新增三场景（本轮闸门自身缺陷的三处修）：
    #   反例20：两栏都没真推仓留痕（原实现只命中 NON_PUSH_ACTIONS 才红 ⇒ 逃逸）
    #   正例20b：推仓留痕写在**栏标题行**里（原先标题行被 continue 跳过 ⇒ 留痕被吞）
    #   正例20c：坑库文件名「脱敏与还原.md」里的"还原"不算非推仓动作（文件名≠动作）
    base20 = """【复盘行动 · 测试】
1. 本次耗时：{TSPAN}；环节：无。
2. 复盘发现：某机制坑复现，属执行走样。
3. 已落地整改与提速：
{PRIV}
4. 未落地项及理由：无。

三单全景待办（当前航次224，会议结束14:38、预计离泊16:45）：
- 航次会议：已办，会议结束时间14:38。
- 航次计划：停在红线前，预计离泊时间16:45。
- 开航前自查：未办（尚未填报，无不适用项数）。"""
    priv_nopush = """本次整改措施·已推到共有仓：
一、新坑 `GF-51` 写入 `pitfalls/规则与复盘坑.md`，正解四款。
已推到私有仓措施：
一、总纲写入第 60 条，四条硬规矩。
二、必列项补三条。"""
    e20 = check(base20.replace("{PRIV}", priv_nopush).format(TSPAN=TSPAN))
    if not any("名实不符" in e for e in e20):
        print("❌ selftest 失败：两栏无真推仓留痕却没被拦住（GF-52 修判据覆盖面）")
        ok = False
    else:
        print("✅ 反例20（两栏均无真推仓留痕）→ 红灯拦下（名实不符）")

    priv_title_push = """本次整改措施·已推到共有仓（提交 `b389d7e` 已 push 至 `origin/master`）：
一、新坑 `VP-17` 写入 `pitfalls/航次计划.md`。
已推到私有仓措施（提交 `3ce740a` 已 push 至 `origin/master`）：
一、总纲写入第 60 条。
二、必列项补三条。"""
    e20b = check(base20.replace("{PRIV}", priv_title_push).format(TSPAN=TSPAN))
    if any("名实不符" in e for e in e20b):
        print("❌ selftest 失败：推仓留痕写在栏标题行被判红（GF-52 修标题行被吞）")
        for e in e20b:
            if "名实不符" in e: print("   ", e[:160])
        ok = False
    else:
        print("✅ 正例20b（推仓留痕写在栏标题行）→ 绿灯（未被误判）")

    priv_filename = """本次整改措施·已推到共有仓（提交 `b389d7e` 已 push 至 `origin/master`）：
一、新坑 `TM-05` 写入 `pitfalls/脱敏与还原.md`，正解五款。
已推到私有仓措施（提交 `3ce740a` 已 push 至 `origin/master`）：
一、新坑写入 `pitfalls/脱敏与还原.md`。"""
    e20c = check(base20.replace("{PRIV}", priv_filename).format(TSPAN=TSPAN))
    if any("名实不符" in e for e in e20c):
        print("❌ selftest 失败：文件名「脱敏与还原.md」被判成非推仓动作（GF-52 修文件名上下文）")
        for e in e20c:
            if "名实不符" in e: print("   ", e[:160])
        ok = False
    else:
        print("✅ 正例20c（坑库文件名含「还原」不算动作）→ 绿灯（未被误判）")

    return 0 if ok else 1


def main():
    args = sys.argv[1:]
    if args and args[0] == "--selftest":
        rc = selftest()
        print("SELFTEST PASS" if rc == 0 else "SELFTEST FAIL")
        return rc
    if args and os.path.isfile(args[0]):
        text = open(args[0], encoding="utf-8").read()
    else:
        text = sys.stdin.read()
    errs = check(text)
    if errs:
        print("🔴 复盘闸门未通过，禁止发出，就地重写：")
        for e in errs:
            print("  -", e)
        return 1
    print("🟢 复盘闸门通过（四段齐全/耗时规范/第3段无办单成果与铺陈）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
