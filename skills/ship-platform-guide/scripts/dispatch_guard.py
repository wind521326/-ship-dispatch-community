#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
办单走样自查闸（dispatch_guard）：把"规则写了却没执行"变成决策点强制核对。

背景（2026-12-15 用户"办单时屡次执行走样，全面反思自查整改"后立）：
  系统梳理 12-11~12-15 全部办单走样案例（台账 95 行），发现绝大多数不是规则缺失，
  而是"规则白纸黑字写了却没照办"——根因是助手在开工和关键决策点没有强制停下来
  核对，凭记忆和惯性往前冲。典型：
    · 220 测试用错账号（填表/撤销应在{{大副}}账号）——开工没确认账号分工
    · 220/223 风险可能性漏勾 + 异步假阴性、行序重排——核对清单设计盲区、信单次读数
    · 222 会议漏核连续性、漏问结束时刻——把"提速"误解成"省固定成本/省提问"
    · 221/222 正文雷同——临时写正文没从模板库取
    · 222 建重 5 张单——未来日期被 tx_et 过滤、用 DOM 当落库判据、同步读异步接口
    · 撤销点错按钮——layui confirm 非原生，凭经验假定
    · 发起误判红线 / 223 漏合办——动手前没查规则原文
    · 船长确认翻 5 页——自作主张加码巡检范围
    · "自然还没到/等点名"乱说——没核实就答

  这些不是"多写一条规则"能解决的（规则早已存在），而是缺一道"决策点强制核对"的闸。
  本脚本按单据/动作输出必答核对项，助手须逐条书面作答，脚本校验齐备才放行。

用法：
  python3 dispatch_guard.py list <单据类型> <阶段>       # 列出该阶段的必答核对项
     单据类型: meeting(航次会议) | plan(航次计划) | selfcheck(开航前自查) | all
     阶段:      start(开工前) | submit(提交/发起前) | finish(收尾) | all
  python3 dispatch_guard.py check <作答文件>             # 校验作答是否覆盖全部必答项
  python3 dispatch_guard.py --selftest                   # 自检

作答文件格式（每行一条，键=值）：
  [start] 账号分工={{大副}}填报/{{船长}}审批
  [start] 连续性=已核221完结、推222
  ...
"""
import sys

# 必答核对项：(阶段, 单据类型集合, 键, 提示/判定要点)
# 单据类型集合用 'all' 表示所有单据通用。
ITEMS = [
    # ===== 开工前 start =====
    ("start", "all", "航次连续性", "已倒序读同类列表、核缺号/跳号/重复号/B方向；去程整数返程带B；报下一号"),
    ("start", "all", "三单全景", "当日首次登录已实际打开会议/计划/自查三类列表各读一遍、按当前航次书面报'已办/未办/停在待用户点'三行并留痕；只在书面核对里打勾不算，须真读三列表"),
    ("start", "all", "三账号同时在线", "★GF-44改口径：按token台账用browser_goto带token重载当前标签按需切号(禁连开多标签把旧账号顶成about:blank)，每次切号后回读location.href与list_tabs()落tabs.json过exec_gate.py check-tabs核对在册；验证码代填自点"),
    ("start", "all", "合办范围", "去程任一任务发现其他未办(含尚未建单)自查/会议→默认三单一次办到红线前；返程计划+自查直接合办"),
    ("start", "all", "账号分工", "填表/保存/发起/撤销只在{{大副}}(填报人)；{{船长}}只接收/参与人确认/船长审批/船长确认；参与人确认办单过程中不点、统一巡查时点（2026-12-23船长定）；普通人员视角，不脚本越权"),
    ("start", "all", "规则原文已读", "动手前已读本单据SKILL与总纲红线/红线口径，不凭记忆；发起类非红线、终止类才红线"),
    ("start", "meeting", "连续性交叉核", "办会议前与自查/计划列表交叉核对，未核连续性不得跳号；已补齐缺失航次"),
    ("start", "meeting", "结束时刻已问", "会议结束时刻必须向用户确认是否变更，不自取当前时刻(用户明确说按当前时刻填除外)"),
    # ===== 提交/发起前 submit =====
    ("submit", "all", "查单判据", "以服务端接口/Promise回调读真实状态；DOM不显示≠未落库(未来日期被tx_et过滤)；不得因DOM空就重发(会建重单)"),
    ("submit", "all", "按钮动作核对", "提交前列举当前表单【可见】按钮(id+文本：btn_bzrqr编制人确认/btn_save保存/btn_submit审批/layui-layer-btn0弹层确定)，写明当前动作该点哪个；参与人确认/保存与审批键分离，当前动作是确认或保存时禁止点审批键btn_submit；禁盲取btn_submit"),
    ("submit", "all", "弹层按钮实测", "确认/撤销前先看实际弹层类型：layui confirm须点.layui-layer-btn0(非原生confirm)；Save password先ESC"),
    ("submit", "plan", "风险逐行核", "按因子名逐行核可能性=期望+风险值非空；xm-select异步渲染假阴性，两次读一致才算；不信行号/单次读数"),
    ("submit", "plan", "要素来自卡片", "航次号/预离预抵/港口/风力/载货吃水均从voyages卡片取，preflight_check.py通过再提交"),
    ("submit", "selfcheck", "27项三账号", "岗位6/15/6，三账号填完逐级提交；数量与不适用项符合台账"),
    ("submit", "meeting", "正文来自模板", "正文从meeting-templates.json按航线/季节/轮换取，禁临时写；两篇相似度不得≈1.0；商渔船段按F1~F8轮换"),
    ("submit", "meeting", "正文术语不误判", "正文是航海专业文本，专业术语(如'增派了头'/'网端闪光灯'等惯用表述)按原文正确理解，禁凭外行直觉当笔误标注/质疑/擅改、禁附'疑似笔误'提示(2026-12-17用户纠正)；正文以模板+自检为准"),
    ("submit", "meeting", "官方引用不省字", "商渔船段引用海事局官方应知应会原话(如渔船密集水域保持0.5海里以上)按官方原样保留、禁用词此处例外只放行该引用句(quote_exempt_phrases整句剔除)、正文别处照禁；严禁为凑字数删官方话术的字，字数超限只告警不拦(2026-12-17用户定)；改引用句须同步quote_exempt_phrases"),
    ("submit", "all", "红线未越", "确认操作是否'点下去变已完结'：是→停红线等口令(连发3个0或明确放行)；否→发起类报知即做"),
    # ===== 收尾 finish =====
    ("finish", "all", "列表状态复核", "提交后重载列表读回，以列表真实状态为唯一判据；回执/返回action≠落库。作答须带回证据：列表文件名(.html)＋航次号＋状态栏状态词＋操作列按钮名；表单iframe销毁/结果对象丢失不是失败"),
    ("finish", "all", "三单全景真读禁推断", "复盘/报三单全景前，航次会议/航次计划/船舶开航前自查三行状态须逐单真打开对应列表读实时状态(会议gethyjllist/计划CBHCJHList li2/自查khqzclist)，禁凭记忆或推断填'未建单/待确认'；2026-12-17因推断把已建好的计划(待船长审批)与自查(进行中)误报'未建单'=走样"),
    ("finish", "plan", "船长确认巡检", "{{船长}}账号列表每次打开主动巡检当前页'待船长确认'即代点到底(意见已确认/日期同岸基)，漏点=违规；只巡当前页不翻页加码"),
    ("finish", "all", "首页参与人确认巡检", "【办单过程中不点参与人确认、统一由巡查时再点（2026-12-23船长定）】登{{船长}}(船长)/{{大副}}(大副)账号、办完当次任务到红线后，收尾巡查【航次计划列表首页/当前第一页】(非平台登录后首页待办区，2026-12-16用户纠正)，见'参与人确认'按钮即直接代点击(非红线/不等口令/不翻页/按航次升序)，两账号各巡自己那侧列表首页；界面无该按钮不脚本强开；漏点=违规"),
    ("finish", "all", "口述规则已进硬规矩", "用户本轮以任何措辞口述的规则(新立/收紧/纠正/边界/口径/阈值)已当轮无条件写进真相源(总纲/技能/闸门/启动记忆)+sync联动三包；说了即授权、不反问'要不要写'、不以'范围外/工具层/留待专门轮/下次注意'延后；只停对话/台账/口头=违规"),
    ("finish", "all", "坑已写回", "本次遇到的坑(含工具/CDP/脚本/非办单)当场写回三套包变硬规矩，禁'下次记得'/禁§6豁免；sync自检"),
    ("finish", "all", "立规当轮真跑", "本次新立/收紧的规矩(含三单全景目的论)当轮已真跑一次并留痕；禁把'写回文件/要不要焊进总纲问用户'当完成，禁停下问、直接做"),
    ("finish", "all", "台账+复盘", "逐条记台账；办完即出四段复盘且过review_guard.py机器闸门"),
]

VALID_TYPES = {"meeting", "plan", "selfcheck", "all"}
VALID_STAGES = {"start", "submit", "finish", "all"}

# 证据要素校验：这些键不能只打勾，作答行必须带回可核验的证据，否则红灯。
# （2026-12-24 P0：落库核验/按钮动作从"勾选式"升级为"证据式"，规矩已有，此处只把执行点焊死）
import re as _re
RE_LIST = _re.compile(r"CBHCJHList|CBHZCZLList|CBHCZLList|khqzclist|gethyjllist|CBHYJLList|CBZCJCList|\.html")
RE_STATUS = _re.compile(r"待船长审批|待确认|进行中|已完结|已完成|待船长确认|参与人确认|作废|待提交|编制中|待岸基|待三岗")
RE_VOY = _re.compile(r"\b\d{3}[A-Z]?\b")
RE_BTN = _re.compile(r"btn_bzrqr|btn_save|btn_submit|layui-layer-btn0|确认|保存|提交|审批|同意")
EVIDENCE = {
    "列表状态复核": [("列表文件名", RE_LIST), ("航次号", RE_VOY), ("状态词", RE_STATUS)],
    "三单全景真读禁推断": [("列表文件名", RE_LIST), ("状态词", RE_STATUS)],
    "按钮动作核对": [("按钮id/文本", RE_BTN)],
}


def applicable(type_, stage):
    out = []
    for st, types, key, hint in ITEMS:
        if stage != "all" and st != stage:
            continue
        if type_ != "all" and types not in ("all", type_):
            continue
        out.append((st, key, hint))
    return out


def cmd_list(type_, stage):
    if type_ not in VALID_TYPES or stage not in VALID_STAGES:
        print("单据类型须为 meeting/plan/selfcheck/all；阶段须为 start/submit/finish/all")
        return 2
    items = applicable(type_, stage)
    print(f"=== 办单必答核对项（类型={type_} 阶段={stage}）共 {len(items)} 条 ===")
    for st, key, hint in items:
        print(f"  [{st}] {key}：{hint}")
    print("\n作答格式：每行 '[阶段] 键=你的核对结论'，逐条写；再跑 check 校验。")
    return 0


def cmd_check(path, type_override=None):
    text = open(path, encoding="utf-8").read()
    answered = set()
    answer_text = {}
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln.startswith("["):
            continue
        # 形如 [start] 账号分工=...
        right = ln.split("]", 1)[1].strip() if "]" in ln else ""
        if "=" in right:
            key = right.split("=", 1)[0].strip()
            answered.add(key)
            answer_text[key] = right.split("=", 1)[1].strip()
    # 作答可跨多个单据/阶段，故对全部 ITEMS 的键，看作答覆盖了哪些"本次声明要办的"
    # 简化：check 时要求至少覆盖 start/submit/finish 三类各一条 + 用户自定义的
    # 由调用方在文件首行声明 "TYPE=..." "STAGE=..." 决定必答集
    # ★GF-45：原来默认 TYPE=all，豆包办单没写 TYPE 就被逼答 meeting/selfcheck 专属 6 条。
    #   现在强制声明（文件首行 TYPE= 或 --type），禁默认 all 全量必答。
    declared_type = ""
    declared_stage = "all"
    for ln in text.splitlines():
        if ln.startswith("TYPE="):
            declared_type = ln.split("=", 1)[1].strip()
        elif ln.startswith("STAGE="):
            declared_stage = ln.split("=", 1)[1].strip()
    if type_override:
        declared_type = type_override
    if not declared_type:
        print("🔴 办单自查闸未通过：未声明单据类型（文件首行写 TYPE=meeting|plan|selfcheck|all，或 check 传 --type <类型>）；"
              "禁止默认 all 全量必答、把别单专属项逼成必答（GF-45）")
        return 1
    if declared_type not in VALID_TYPES:
        print("🔴 办单自查闸未通过：未知单据类型 %s（须为 meeting/plan/selfcheck/all）" % declared_type)
        return 1
    required = applicable(declared_type, declared_stage)
    missing = [(st, k) for st, k, _ in required if k not in answered]
    if missing:
        print(f"🔴 办单自查闸未通过，缺 {len(missing)} 条必答：")
        for st, k in missing:
            print(f"  - [{st}] {k}")
        return 1
    # 证据要素校验：已答但缺可核验证据的，同样红灯
    weak = []
    for k, specs in EVIDENCE.items():
        if k not in answered:
            continue
        body = answer_text.get(k, "")
        lack = [name for name, rx in specs if not rx.search(body)]
        if lack:
            weak.append((k, lack))
    if weak:
        print(f"🔴 办单自查闸未通过，{len(weak)} 项作答证据不足（只打勾、未带回可核验要素）：")
        for k, lack in weak:
            print(f"  - {k}：缺 {'、'.join(lack)}")
        return 1
    print(f"🟢 办单自查闸通过（{declared_type}/{declared_stage} 必答 {len(required)} 条齐全，证据齐备）")
    return 0


def selftest():
    # 正向：作答齐全
    good = """TYPE=plan
STAGE=all
[start] 航次连续性=已核
[start] 三单全景=已读
[start] 三账号同时在线=三号同时在线待命
[start] 合办范围=已判
[start] 账号分工={{大副}}填报
[start] 规则原文已读=是
[submit] 查单判据=Promise读接口
[submit] 按钮动作核对=可见btn_bzrqr编制人确认/btn_save保存，当前动作=编制人确认点btn_bzrqr，不点btn_submit审批；弹层layui-layer-btn0
[submit] 弹层按钮实测=layui btn0
[submit] 风险逐行核=按因子名两次一致
[submit] 要素来自卡片=preflight过
[submit] 红线未越=停审批
[submit] 正文术语不误判=专业术语按原文理解禁标笔误
[submit] 官方引用不省字=官方原话保留禁删字、禁用词只放行引用句
[finish] 列表状态复核=重载CBHCJHList.html 229B 行状态=待船长审批，操作列=参与人确认；回执≠落库已按列表核
[finish] 三单全景真读禁推断=CBHCJHList.html/khqzclist.html 229B 进行中、229 待确认，已逐单实读
[finish] 船长确认巡检=当前页已扫
[finish] 首页参与人确认巡检=航次计划列表首页已扫、无则报知
[finish] 口述规则已进硬规矩=本轮口述规则已写真相源+sync
[finish] 坑已写回=sync过
[finish] 立规当轮真跑=已真跑留痕
[finish] 台账+复盘=已出过闸
"""
    # 反向：缺关键项（风险逐行核、连续性）
    bad = """TYPE=plan
STAGE=all
[start] 账号分工={{大副}}填报
[submit] 红线未越=停审批
"""
    # 反向：键都答了，但落库/全景两项只打勾、未带回证据要素
    weak = """TYPE=all
STAGE=finish
[finish] 列表状态复核=已刷新
[finish] 三单全景真读禁推断=已读
[finish] 首页参与人确认巡检=已扫
[finish] 口述规则已进硬规矩=已写
[finish] 坑已写回=已回
[finish] 立规当轮真跑=已跑
[finish] 台账+复盘=已出
"""
    import tempfile, os
    g = tempfile.NamedTemporaryFile('w', delete=False, encoding='utf-8'); g.write(good); g.close()
    b = tempfile.NamedTemporaryFile('w', delete=False, encoding='utf-8'); b.write(bad); b.close()
    w = tempfile.NamedTemporaryFile('w', delete=False, encoding='utf-8'); w.write(weak); w.close()
    # GF-45 反例：不声明 TYPE= 须红灯（治"默认 all 白答别单 6 条"）
    notype = """STAGE=all
[finish] 台账+复盘=已出
"""
    nt = tempfile.NamedTemporaryFile('w', delete=False, encoding='utf-8'); nt.write(notype); nt.close()
    g_notype = "\n".join(l for l in good.splitlines() if not l.startswith("TYPE="))
    gn = tempfile.NamedTemporaryFile('w', delete=False, encoding='utf-8'); gn.write(g_notype); gn.close()
    rg = cmd_check(g.name); rb = cmd_check(b.name); rw = cmd_check(w.name)
    rnt = cmd_check(nt.name); rov = cmd_check(gn.name, "plan")
    os.unlink(g.name); os.unlink(b.name); os.unlink(w.name); os.unlink(nt.name); os.unlink(gn.name)
    ok = (rg == 0 and rb == 1 and rw == 1 and rnt == 1 and rov == 0)
    print("SELFTEST PASS" if ok else "SELFTEST FAIL")
    return 0 if ok else 1


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__); return 0
    if a[0] == "--selftest":
        return selftest()
    if a[0] == "list" and len(a) >= 3:
        return cmd_list(a[1], a[2])
    if a[0] == "check" and len(a) >= 2:
        ov = a[3] if len(a) >= 4 and a[2] == "--type" else None
        return cmd_check(a[1], ov)
    print("未知用法，见 --help 顶部说明")
    return 2


if __name__ == "__main__":
    sys.exit(main())
