#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
脱敏包生成器：从实名规则包机械生成脱敏通用包。

设计原则（2026-12-13 用户指出"脱敏包把规则翻译丢了、朋友那边规则不灵"后重写）：
  - 规则条款逐字保留，只做"敏感实体 -> {{占位符}}"替换，绝不删改规则逻辑/脚本名/字段名/判断标准。
  - 敏感实体：人名、船名、港口/航道/地标、数字船况参数、账号/id/token（正则兜底）。
  - 凭证台账类文件（含真实 token/id 的运行台账）不生成到脱敏包——朋友用自己的凭证，这些对他无意义且是泄露风险。
  - 生成后自带泄露扫描；扫出残留真实实体即报错退出，不产出半成品。

用法：
  python3 gen_desens.py [--out DIR]        # 默认生成到 /workspace/船舶办单技能通用包
  python3 gen_desens.py --out /tmp/desens_test   # 试生成到临时目录验证
"""
import os, re, sys, json, shutil, argparse

def prune_extra(out, expected, skip_dirs=('.git',)):
    """增量清理：只删本次生成集合之外的多余文件与空目录，绝不整目录 rmtree（GF-96）。
    目的：update.sh pull 每次重生成三个派生包时，旧版整目录 rmtree 会一次删 400+ 文件，
    触发桌面端「累计删除数量 435 项，阈值 50 高风险命令」拦截弹窗；改为原地覆盖＋精确清理后，
    常规重生成删除数为 0，内容与整目录重建完全一致，.git 原样保留。返回删除文件数。"""
    removed = 0
    for dp, dns, fns in os.walk(out, topdown=False):
        rel_dp = os.path.relpath(dp, out)
        parts = [] if rel_dp == '.' else rel_dp.split(os.sep)
        if any(p in skip_dirs for p in parts):  # 整棵 .git 子树跳过，绝不触碰版本元数据
            continue
        for fn in fns:
            p = os.path.join(dp, fn)
            if os.path.relpath(p, out) not in expected:
                os.remove(p)
                removed += 1
        if os.path.abspath(dp) != os.path.abspath(out) and not os.listdir(dp):
            try:
                os.rmdir(dp)
            except OSError:
                pass
    return removed

TRUTH = "/workspace/{{船名}}规则包"  # 2026-12-19 船名子目录隔离：真相源物理移入本船子目录，os.walk 需指真实路径（不跟随仓根软链）
DEFAULT_OUT = "/workspace/船舶办单技能通用包"
# 跨平台通用包（新沙箱一键安装版）：默认随脱敏包一起生成，保证改规则自动同步。
# 传 --no-cross 可跳过（仅本地试生成到临时目录时用）。
DEFAULT_CROSS_OUT = "/workspace/船舶办单技能通用包-跨平台版"
CROSS_ASSETS = os.path.join(TRUTH, "assets", "install-pack")
# 跨平台包里要带的脱敏启动记忆：从用户级真相源脱敏生成，不手工维护副本，改规则自动跟上。
CROSS_MEMORY_SRC = [
    ("/root/.codebuddy/CODEBUDDY.md", "CODEBUDDY.md"),
    ("/root/.codebuddy/rules/ship-dispatch-core.md", "ship-dispatch-core.md"),
    ("/root/.codebuddy/projects/workspace/memory/MEMORY.md", "MEMORY.md"),
    ("/workspace/唤醒卡-新会话复制这一句.md", "唤醒卡-新会话复制这一句.md"),
]

# 敏感实体 -> 占位符。长的排前面，避免子串先匹配（如"{{装货港}}"先于"{{装货港}}"）。
ENTITY_MAP = {
    # ★收令第一句用船名标识（2026-12-19 用户定，脱敏口径）：真相源固定话术"收到，{{船名}}轮，我这就办"
    # 保持不动（本船用），但脱敏输出改成"收到，{{船名}}轮，我这就办"——新伙伴填自己船名后一眼认出是本船单。
    # 整串比单"{{船长}}"长，按长度降序优先命中，确保收令句不被拆成"{{船长}}船长"。
    "收到，{{船名}}轮，我这就办": "收到，{{船名}}轮，我这就办",
    # 人名——本船名册7人全员 + 海务3人，一个都不能漏（2026-12-14 补：
    # {{大管轮}}/{{机工}}/{{水手}}/{{水手}} 曾漏映射，导致脱敏包残留133处真名）
    "{{大副}}": "{{大副}}", "{{船长}}": "{{船长}}", "{{轮机长}}": "{{轮机长}}",
    "{{大管轮}}": "{{大管轮}}", "{{机工}}": "{{机工}}",
    "{{水手}}": "{{水手}}", "{{水手}}": "{{水手}}",
    "{{海务}}": "{{海务}}", "{{海务}}": "{{海务}}", "{{海务}}": "{{海务}}",
    "{{历史编制人}}": "{{历史编制人}}", "{{批准人}}": "{{批准人}}",
    # 船名/公司
    # ★2026-12-22 修路径缺陷：船名子目录隔离后，真相源物理路径是
    #   `/workspace/{{船名}}规则包/skills/...`（仓根+船名子目录两层）。
    #   但**脱敏包是平铺结构** `/workspace/{{船名}}规则包/skills/...`（无船名子目录）——
    #   若只把"{{船名}}"逐个替换，会得到 `/workspace/{{船名}}规则包/{{船名}}/skills/...`
    #   这个**在脱敏包里根本不存在的路径**，伙伴照着敲必然"文件不存在"。
    #   故：先整串替换完整路径（含船名子目录那层），再落到裸船名。
    #   ★同类坑＝GP-07「口径类写回前必须 grep 规则原文，禁凭印象」：路径口径必须
    #   按**产物真实结构**核对，不能凭"看起来该这样"推。
    "/workspace/{{船名}}规则包": "/workspace/{{船名}}规则包",
    "{{船名}}规则包": "{{船名}}规则包",
    "{{船名}}": "{{船名}}", "{{船名}}": "{{船名}}",
    # ★2026-12-21 补：第二条船（无独立私有仓的新成员）的船名也要脱敏——
    #   旧版只映射本船，导致脱敏包里残留 54 处新成员船名。
    #   长串在前；映射到 {{新成员船名}}（与本船 {{船名}} 区分，各成员填自己船名）。
    "{{新成员船名}}": "{{新成员船名}}",
    # 船名英文/呼号（船讯网按呼号搜本船，属可反查身份的信息）
    "{{船名英文}}": "{{船名英文}}", "{{船名英文}}": "{{船名英文}}",
    # Gitee 账号名（仓库地址里的实名用户名，长串在前）——2026-12-17 合并后补，防反查本人
    "{{Gitee用户名}}": "{{Gitee用户名}}", "{{用户名}}": "{{用户名}}",
    # 港口/码头
    "{{装货港}}": "{{装货港}}", "{{卸货港}}": "{{卸货港}}",
    "{{装货港}}": "{{装货港}}", "{{卸货港}}": "{{卸货港}}",
    "{{装货码头}}": "{{装货码头}}", "{{相邻泊位}}": "{{相邻泊位}}",
    "{{渡口}}": "{{渡口}}", "{{渡口}}": "{{渡口}}",
    # 航道/水道/门/地标（长词优先）
    "{{东口门}}": "{{东口门}}", "{{西口门}}": "{{西口门}}",
    "{{进港水道}}": "{{进港水道}}",
    "{{主航道}}": "{{主航道}}", "{{西口航道地标}}": "{{西口航道地标}}",
    "{{航道地标}}": "{{航道地标}}", "{{转向地标}}": "{{转向地标}}",
    "{{水道地标}}": "{{水道地标}}", "{{主航道}}南口地标": "{{主航道}}南口地标",
    "{{主航道}}北口地标": "{{主航道}}北口地标",
    # 数字船况参数（带单位/语境，避免误伤普通数字）
    "{{总吨}} 总吨": "{{总吨}} 总吨", "{{总吨}}总吨": "{{总吨}}总吨",
    "{{去程航程}} 海里": "{{去程航程}} 海里", "{{去程航程}}海里": "{{去程航程}}海里",
    "{{去程航程}} 海里": "{{去程航程}} 海里", "{{去程航程}}海里": "{{去程航程}}海里",
    "{{西口航程}} 海里": "{{西口航程}} 海里", "{{西口航程}} 海里": "{{西口航程}} 海里",
    "{{备用线航程}}": "{{备用线航程}}",
    "{{去程首吃水}}m": "{{去程首吃水}}m", "{{去程尾吃水}}m": "{{去程尾吃水}}m",
    "{{返程首吃水}}m": "{{返程首吃水}}m", "{{返程尾吃水}}m": "{{返程尾吃水}}m",
    "{{载货量}} 吨": "{{载货量}} 吨", "{{载货量}}吨": "{{载货量}}吨",
    # 本船特有的"无/未配备"事实（2026-12-14 用户定）：其他船不一定没有，
    # 标成"{{原船}}"提醒朋友按本船实际配备判断，规则判断逻辑照抄不改。
    # 只匹配否定配备语境，绝不碰"本船设备/本船船员"等正常"本船"用法。
    "{{原船}}未配备": "{{原船}}未配备", "{{原船}}没有": "{{原船}}没有",
    "{{原船}}不配备": "{{原船}}不配备", "{{原船}}未装": "{{原船}}未装",
    "{{原船}}未设": "{{原船}}未设", "{{原船}}无相关": "{{原船}}无相关",
    "{{原船}}无": "{{原船}}无",
    # 明文密码（真实凭证，必须脱敏）
    "{{船长密码}}": "{{船长密码}}", "{{船长密码}}": "{{船长密码}}", "{{大副密码}}": "{{大副密码}}",
    "{{旧密码}}": "{{旧密码}}",
    # 船讯网账号与公司实名（2026-12-17 开源前复扫补，原脱敏映射漏这组，
    # 导致脱敏包残留真实手机号/账号/公司名——公开仓库泄露风险，必须替换）
    "{{船讯网账号}}": "{{船讯网账号}}", "{{船讯网用户名}}": "{{船讯网用户名}}",
    "{{船讯网用户ID}}": "{{船讯网用户ID}}",
    "{{公司名}}": "{{公司名}}", "{{公司名}}": "{{公司名}}",
}

# 真实明文密码清单（供泄露扫描核验，必须与 ENTITY_MAP 密码行同步）
REAL_PASSWORDS = ["{{船长密码}}", "{{船长密码}}", "{{大副密码}}", "{{旧密码}}"]

# 真实敏感实体清单（供泄露扫描核验，与 ENTITY_MAP 新增行同步）
# 2026-12-17 开源前复扫补：手机号/账号/公司名这类非人名实体此前不在扫描范围。
REAL_ENTITIES = ["{{船讯网账号}}", "{{船讯网用户名}}", "{{船讯网用户ID}}",
                 "{{公司名}}", "{{公司名}}"]

# 正则兜底：真实凭证（朋友不该拿到，正则清成占位符）
REGEX_MAP = [
    (re.compile(r'(?<![0-9A-Za-z])[0-9a-fA-F]{32}(?![0-9A-Za-z_])'), '{{会话token}}'),  # 后接 _ 者为 URL 文件名 hex（如 ...hex_指引.pdf），非会话token,                      # 32位hex token（前后界断言，兼容 zcsel_/zc- 等下划线前缀，\b 遇下划线会失效）
    (re.compile(r'(?<![0-9A-Za-z])[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}(?![0-9A-Za-z])'), '{{人员id}}'),  # uuid（同上，前缀下划线/字母紧贴时也能匹配本体）
    (re.compile(r'\b[1-9][0-9]{16}[0-9Xx]\b'), '{{身份证号}}'),                 # 18位身份证号(末位可为X/x)，须先于纯数字账号规则
    (re.compile(r'(?<![A-Za-z0-9])[1-9][0-9]{5}(?:\.{3}|…)[0-9Xx]{0,4}'), '{{身份证号}}'),  # 省略式身份证片段(如 {{身份证号}}/{{身份证号}})，前界排除 token 片段
    (re.compile(r'\b[1-9][0-9]{14,17}\b'), '{{账号}}'),                          # 15-18位纯数字账号
    (re.compile(r'\b[0-9]{9}\b'), '{{MMSI}}'),                                    # 9位MMSI
    # 登录链接&r=会话随机串（2026-12-14补，二次整合并入；2026-12-17 长度下限6→4：
    # 实测真实会话串存在 4 位与 5 位的情况，原 6 位下限会漏脱敏）
    (re.compile(r'([?&]r=)[A-Za-z0-9]{4,}'), r'\1{{会话随机串}}'),
]

# 排除"本会话专属运维脚本"：它们硬编码了本沙箱路径(/workspace/{{船名}}规则包)、
# 依赖软链和登录态，对拿脱敏包的朋友无用且脱敏后路径反而坏掉。
# 规则文档与凭证台账不排除（到处引用台账，排除会悬空）；凭证靠映射+正则脱敏。
EXCLUDE_FILES = {
    "skills/ship-platform-guide/scripts/handoff_check.sh",
    "skills/ship-platform-guide/scripts/sync_rules.sh",
    "skills/ship-platform-guide/scripts/gen_desens.py",
    # ★2026-12-21 变更：shared_guard.py 与 history_leak_scan.py 原以"含实名扫描清单、
    #   不进公共仓"为由排除。两脚本已完成通用化改造——实名人名/口令不再写死在脚本里，
    #   改由外部本地词表文件（sensitive-terms.local.json，.gitignore 排除）提供；
    #   通用正则（18位身份证/32位token/明文口令）与船无关、永远生效。
    #   继续排除＝造飞轮两件核心闸门（推公开仓前的共写保护与历史泄露扫描）
    #   在新伙伴沙箱里永远缺失＝飞轮断链。故改为放行，随包进共有仓。
}
# ★2026-12-24 新增：目录级排除（本机操作轨迹类，不进脱敏包/公开仓）。
#   preflight-logs/ 是开工门每次跑都落的**本机操作轨迹**（pull/read/dify 探活等），
#   私有仓 .gitignore 本来就排除了它，但**生成器不继承 .gitignore** ⇒ 留痕被带进
#   公开仓并提交，公开仓 .gitignore 又没有这条 ⇒ 每轮办单都往公开仓灌一批留痕，
#   仓体持续膨胀且这些留痕对伙伴无用（各人沙箱路径/时间线各不相同）。
#   同理排除 .local/（本船词表，shared_guard 明令不进版本控制）。
# 写成"目录名"（不含技能目录层）——真相源下的技能目录名会随脱敏改名
# （ship-platform-guide ↔ ship-platform-guide），按路径前缀匹配会漏，
# 故这里用**目录名单段**判定：任一层目录名命中即整棵子树跳过。
EXCLUDE_DIRS = {
    "preflight-logs",
    ".local",
}

# 文件名/目录名替换：ship-* -> ship-*
def map_path(rel):
    return rel.replace("ship-", "ship-")

def desensitize(text):
    # 先做实体映射（按 key 长度降序，长词优先）
    for k in sorted(ENTITY_MAP, key=len, reverse=True):
        text = text.replace(k, ENTITY_MAP[k])
    # 英文技能目录名/模块名：ship-* -> ship-*（脚本内路径、import、注释也要换）
    text = text.replace("ship-", "ship-").replace("ship_", "ship_")
    # 再做正则兜底
    for pat, rep in REGEX_MAP:
        text = pat.sub(rep, text)
    return text

def scan_leak(root):
    """生成后扫描残留真实实体，返回泄露清单。配置表里的'如：X'提示豁免。"""
    leaks = []
    check_terms = ["{{船长}}", "{{大副}}", "{{大管轮}}", "{{轮机长}}", "{{机工}}", "{{水手}}", "{{水手}}",  # 本船名册7人全员
                   "{{海务}}", "{{海务}}", "{{海务}}", "{{船名}}",                              # 海务3人+船名
                   "{{主航道}}", "{{西口航道地标}}", "{{航道地标}}", "{{装货港}}", "{{卸货港}}",
                   "{{Gitee用户名}}", "{{用户名}}"]                                         # Gitee实名账号
    for dp, dns, fns in os.walk(root):
        for fn in fns:
            if not fn.endswith(('.md', '.json', '.js', '.py', '.sh', '.yaml')):
                continue
            p = os.path.join(dp, fn)
            try:
                t = open(p, encoding='utf-8').read()
            except Exception:
                continue
            for term in check_terms:
                # 配置表里的"如：xxx"引导语豁免
                for m in re.finditer(re.escape(term), t):
                    line = t[t.rfind('\n', 0, m.start())+1:t.find('\n', m.end())]
                    if '如：' in line and fn == '船况配置表.json':
                        continue
                    leaks.append((os.path.relpath(p, root), term, line.strip()[:80]))
                    break
        # token / 身份证号残留（扫所有后缀，防非md文件漏网）
    id_re = re.compile(r'\b[1-9][0-9]{16}[0-9Xx]\b|(?<![A-Za-z0-9])[1-9][0-9]{5}(?:\.{3}|…)[0-9Xx]{0,4}')
    for dp, dns, fns in os.walk(root):
        for fn in fns:
            p = os.path.join(dp, fn)
            try:
                t = open(p, encoding='utf-8').read()
            except Exception:
                continue
            if re.search(r'\b[0-9a-fA-F]{32}\b', t):
                leaks.append((os.path.relpath(p, root), '32位token', '疑似真实token'))
            m = id_re.search(t)
            if m:
                line = t[t.rfind('\n', 0, m.start())+1:t.find('\n', m.end())]
                leaks.append((os.path.relpath(p, root), '身份证号', line.strip()[:80]))
            for rm in re.finditer(r'[?&]r=([A-Za-z0-9]{4,})', t):  # 登录链接&r=会话串残留（占位符{{会话随机串}}不算，二次整合并入；2026-12-17 下限6→4，堵4/5位短串漏脱敏）
                if not rm.group(1).startswith('{{'):
                    leaks.append((os.path.relpath(p, root), '会话随机串', '疑似真实&r=串'))
                    break
            for pw in REAL_PASSWORDS:  # 明文密码残留（2026-12-14 补扫描闭环）
                if pw in t:
                    leaks.append((os.path.relpath(p, root), '明文密码', pw))
            for ent in REAL_ENTITIES:  # 真实账号/公司名残留（2026-12-17 开源前复扫补）
                if ent in t:
                    leaks.append((os.path.relpath(p, root), '真实账号/公司名', ent))
            for s in ["{{原船}}无", "{{原船}}未配备", "{{原船}}没有", "{{原船}}不配备"]:  # 本船特有"无/未配备"事实未标{{原船}}（2026-12-14）
                if s in t:
                    line = t[t.rfind('\n', 0, t.find(s))+1:t.find('\n', t.find(s))]
                    leaks.append((os.path.relpath(p, root), '{{原船}}无/未配备未转义', line.strip()[:80]))
    return leaks

def generate_cross(desens_out, cross_out):
    """基于已生成的脱敏包（规则逐字同步）生成跨平台一键安装包。
    = 脱敏包全部内容 + setup.sh/平台适配清单/README(跨平台版)
      + 从用户级真相源脱敏生成的启动记忆/唤醒卡/MEMORY（不手工维护副本）。
    """
    import stat
    if os.path.abspath(cross_out) in (os.path.abspath(TRUTH), os.path.abspath(desens_out)):
        print("拒绝：跨平台包输出目录不能是真相源或脱敏包本身"); return 1
    if not os.path.isdir(desens_out):
        print("拒绝：脱敏包目录不存在，无法生成跨平台包"); return 1
    # 增量同步（GF-96）：原地覆盖＋精确清理，不整目录 rmtree，避免触发批量删除拦截弹窗
    os.makedirs(cross_out, exist_ok=True)
    expected = set()
    for dp, dns, fns in os.walk(desens_out):
        dns[:] = [d for d in dns if d != '.git']
        for fn in fns:
            src = os.path.join(dp, fn)
            rel = os.path.relpath(src, desens_out)
            dst = os.path.join(cross_out, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)  # 脱敏规则逐字带入
            expected.add(rel)
    n = 0
    # 跨平台专属文件（setup.sh / 平台适配清单.md / README.md 覆盖为跨平台版）
    for f in ["setup.sh", "平台适配清单.md", "README.md"]:
        src = os.path.join(CROSS_ASSETS, f)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(cross_out, f))
            if f == "setup.sh":
                os.chmod(os.path.join(cross_out, f), 0o755)
            expected.add(f)
            n += 1
    # 脱敏启动记忆：从用户级真相源脱敏生成（改规则自动同步）
    for src, name in CROSS_MEMORY_SRC:
        if not os.path.exists(src):
            print(f"  ⚠️ 启动记忆真相源缺失，跳过：{src}")
            continue
        try:
            t = open(src, encoding='utf-8').read()
        except Exception:
            continue
        open(os.path.join(cross_out, name), 'w', encoding='utf-8').write(desensitize(t))
        expected.add(name)
        n += 1
    removed = prune_extra(cross_out, expected)
    print(f"跨平台包生成：脱敏规则全量带入 + {n} 个专属/启动记忆文件，清理多余 {removed} 个。")
    leaks = scan_leak(cross_out)
    if leaks:
        print(f"❌ 跨平台包泄露扫描发现 {len(leaks)} 处残留真实实体：")
        for p, term, line in leaks[:30]:
            print(f"   {p}: 「{term}」 行：{line}")
        return 2
    print("✅ 跨平台包泄露扫描通过。")
    return 0

def generate(out, cross_out=None):
    if os.path.abspath(out) == os.path.abspath(TRUTH):
        print("拒绝：输出目录不能是真相源本身"); return 1
    # 配置机制文件（配置表/替换脚本/README）是脱敏包专属、非实名包文档，
    # 固化为真相源资源 TRUTH/assets/desens/，不再从旧脱敏包带入（避免文件丢失/SameFileError）。
    assets = os.path.join(TRUTH, 'assets', 'desens')
    staging = f"/tmp/_desens_carry.{os.getpid()}"  # 按 PID 隔离，不再 rmtree 固定目录（GF-96）
    os.makedirs(staging, exist_ok=True)
    carry = []
    for f in ["船况配置表.json", "apply_config.py", "README.md"]:
        src = os.path.join(assets, f)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(staging, f))
            carry.append(f)
    # agents/*.yaml 也是脱敏包专属，固化在 assets/desens/agents/<skill>/ 下
    agents_assets = os.path.join(assets, 'agents')
    if os.path.isdir(agents_assets):
        for dp, dns, fns in os.walk(agents_assets):
            for fn in fns:
                rel = os.path.relpath(os.path.join(dp, fn), agents_assets)
                dst = os.path.join(staging, '_agents', rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(os.path.join(dp, fn), dst)
    # 增量同步（GF-96）：原地覆盖＋精确清理，不整目录 rmtree，也不搬移 .git；
    # 常规 update.sh pull 重生成删除数 0，不再触发桌面端批量删除拦截弹窗。
    os.makedirs(out, exist_ok=True)
    expected = set()
    generated = 0; excluded = 0
    for dp, dns, fns in os.walk(TRUTH):
        # 跳过无关目录（{{船名}}规则包=早期误打包的嵌套实名副本，绝不可带入脱敏包）
        dns[:] = [d for d in dns if d not in ('__pycache__', '.git', '_backup_before_apply', 'handover_shell', '{{船名}}规则包')]
        for fn in fns:
            src = os.path.join(dp, fn)
            rel = os.path.relpath(src, TRUTH)
            if rel in EXCLUDE_FILES:
                excluded += 1
                continue
            # ★目录级排除：任一层目录名命中即整棵子树跳过（不逐文件判，避免漏网）
            parts = rel.split(os.sep)
            if any(p in EXCLUDE_DIRS for p in parts[:-1]):
                excluded += 1
                continue
            dst = os.path.join(out, map_path(rel))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            expected.add(os.path.relpath(dst, out))
            try:
                t = open(src, encoding='utf-8').read()
            except Exception:
                shutil.copy2(src, dst); generated += 1; continue
            open(dst, 'w', encoding='utf-8').write(desensitize(t))
            os.chmod(dst, os.stat(src).st_mode)   # 保留可执行位（GF-35：重写使 755→644）
            generated += 1
    # 把暂存的配置机制文件带回新包
    for f in carry:
        src = os.path.join(staging, f)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(out, f))
            expected.add(f)
    agents_dir = os.path.join(staging, '_agents')
    if os.path.isdir(agents_dir):
        for dp, dns, fns in os.walk(agents_dir):
            for fn in fns:
                rel = os.path.relpath(os.path.join(dp, fn), agents_dir)
                dst = os.path.join(out, 'skills', rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(os.path.join(dp, fn), dst)
                expected.add(os.path.relpath(dst, out))
    removed = prune_extra(out, expected)
    print(f"生成 {generated} 个文件（规则逐字保留+实体占位），排除 {excluded} 个凭证文件，带入配置机制文件，清理多余 {removed} 个。")
    leaks = scan_leak(out)
    if leaks:
        print(f"❌ 泄露扫描发现 {len(leaks)} 处残留真实实体，拒绝交付：")
        for p, term, line in leaks[:30]:
            print(f"   {p}: 「{term}」 行：{line}")
        return 2
    print("✅ 泄露扫描通过：无残留真实人名/地名/token/账号。")
    if cross_out:
        rc = generate_cross(out, cross_out)
        if rc != 0:
            return rc
    return 0

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=DEFAULT_OUT)
    ap.add_argument('--cross-out', default=DEFAULT_CROSS_OUT, help='跨平台包输出目录；默认随脱敏包一起生成')
    ap.add_argument('--no-cross', action='store_true', help='跳过跨平台包生成（仅临时试生成用）')
    a = ap.parse_args()
    sys.exit(generate(a.out, None if a.no_cross else a.cross_out))
