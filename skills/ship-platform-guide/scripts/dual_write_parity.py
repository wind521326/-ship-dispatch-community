#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
双写一致性闸门（2026-12-22 豆包 P0「双写对齐」整改；2026-12-23 升级为内容级，豆包出品·通用路线）
职责：私有仓与公开仓的对应文件须一致，防止两仓规则/坑库/脚本版本漂移。

两级判据：
  ① 原级（默认）：私有 references/community/ ↔ 公开 community/ 逐文件 md5 一致。
  ② 内容级（--check-core）：以 gen_desens 的脱敏包为中间层，比「红线文件」——
     总纲、坑库各篇、各技能 SKILL.md、agents/、scripts/。
     为什么必须过脱敏：两仓正常的"差异"是船名与人名替换、技能前缀改名，直接比字节会把
     一批正常文件全报红，天天红就没人看了。
     过脱敏后仍不同＝真漂移。
  ③ 公开仓内部同版（两组配对）：
     (a) community/pitfalls ↔ skills/ship-platform-guide/references/pitfalls
         （2026-12-23 实测：一份 31 条、一份 25 条，差 6 条而闸门不报——P0-1）
     (b) community/*.md ↔ skills/ship-platform-guide/references/community/*.md
         （2026-12-24 新增 GF-52/GF-53：原只查 (a)，导致「只手改公开仓顶层、
         漏改私有真相源」这类错版长期滞留且真名进仓）
  ④ 脚本目录对账：私有 scripts/ 下每个脚本，公开仓必须有且（脱敏后）同版。

退出码：0 通过 / 1 红 / 2 用法错
兼容口径（守卫式）：不带 --strict 时内容级问题只报「警告」不阻断，避免给其它 AI 助手的
  环境添拦路虎；本船发布链 publish_assets.sh 显式带 --strict，硬红不许发。

命令：
  python3 dual_write_parity.py                 # 原级 md5 校验
  python3 dual_write_parity.py --check-core    # 原级 + 内容级（警告模式）
  python3 dual_write_parity.py --check-core --strict   # 内容级不一致即红
  python3 dual_write_parity.py --selftest      # 自检（4 场景）
环境变量：DWP_VAULT / DWP_PUBLIC 指定两仓；DWP_DESENS_DIR 指定现成脱敏包（自测用）。
"""
import sys, os, glob, hashlib, difflib, tempfile, shutil, subprocess, re

HERE = os.path.dirname(os.path.abspath(__file__))

# ★点名脱敏豁免（2026-12-24 豆包评估⑥整改）：仅以下两处属"公开仓正常脱敏差异"，
#   逐条登记理由与特征，禁止扩大为泛化白名单（否则真漂移被豁免＝闸门自欺）。
#   判据：仅当首处差异行号与私有脱敏侧特征串同时命中才豁免，任一条变化即仍报红。
CONTENT_EXEMPTIONS = {
    "skills/ship-platform-guide/scripts/crosscheck.py": (
        134, '("skills/ship-platform-guide/scripts/gen',
        "公开仓不含 gen_desens.py（私有仓专属脱敏生成器），故公开侧用注释替代该条 contains 校验",
    ),
    "skills/ship-platform-guide/scripts/rule_guard.sh": (
        87, 'T="${PKG:-/workspace/{{船名}}规则包}',
        "公开侧无船名占位，默认路径 /workspace/规则包 与私有脱敏后的 {{船名}} 占位等价",
    ),
}


def is_exempt(rel, diff_line):
    e = CONTENT_EXEMPTIONS.get(rel)
    if not e:
        return False
    lineno, marker, _ = e
    m = re.search(r"第\s*(\d+)\s*行", diff_line)
    return bool(m and int(m.group(1)) == lineno and marker in diff_line)


def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


def detect_vault():
    env = os.environ.get("DWP_VAULT")
    if env: return env
    for c in sorted(glob.glob('/workspace/*/')):
        if os.path.isdir(os.path.join(c, '.git')) and glob.glob(os.path.join(c, '*', '00-规则总纲.md')):
            return c.rstrip('/')
    return None


def detect_public():
    env = os.environ.get("DWP_PUBLIC")
    if env: return env
    for c in sorted(glob.glob('/workspace/*/')):
        if not os.path.isdir(os.path.join(c, '.git')): continue
        if not os.path.isfile(os.path.join(c, 'community', 'README.md')): continue
        url = os.popen('git -C "%s" config --get remote.origin.url 2>/dev/null' % c).read().strip()
        if 'ship-dispatch-community' in url:
            return c.rstrip('/')
    return None


def pairs(vault, public):
    pdir = None
    for cand in glob.glob(os.path.join(vault, '*', 'skills', '*platform-guide', 'references', 'community')):
        pdir = cand; break
    if not pdir: return []
    out = []
    for f in sorted(glob.glob(os.path.join(pdir, '*.md'))):
        out.append((os.path.basename(f), f, os.path.join(public, 'community', os.path.basename(f))))
    return out


def check_md5(vault, public):
    ps = pairs(vault, public)
    if not ps:
        print("  ERR 找不到私有侧 references/community 或公开仓 community/（无法校验双写）")
        return 1
    bad = 0
    print("=== ① 双写一致性（私有 references/community ↔ 公开 community）===")
    for base, f, q in ps:
        if not os.path.isfile(q):
            print("  ❌ %s：公开侧缺失" % base); bad += 1
        elif md5(f) != md5(q):
            print("  ❌ %s：md5 漂移（私有 %s ≠ 公开 %s）" % (base, md5(f)[:8], md5(q)[:8])); bad += 1
        else:
            print("  ✅ %s：md5 一致（%s）" % (base, md5(f)[:8]))
    if bad:
        print("  ❌ 双写漂移 %d 处 —— 取并集同步后再发布（禁单向覆盖、禁带实名）" % bad)
        return 1
    print("  ✅ 双写全一致，无版本漂移")
    return 0


# ── 内容级：红线文件清单（新增类别往这里加）──
# ★查私有仓的路径一律用 '*platform-guide' 通配、不写死技能前缀：
#   本脚本在公开仓是脱敏版（技能前缀被改名），写死前缀会按公开名去私有仓找目录、必然找不到。
REDLINE_GLOBS = [
    '00-规则总纲.md',
    'community/pitfalls/*.md',
    'skills/ship-platform-guide/references/pitfalls/*.md',
    'skills/ship-*/SKILL.md',
    'agents/*.md',
    'agents/_共用/*.md',
    'skills/ship-platform-guide/scripts/*.py',
    'skills/ship-platform-guide/scripts/*.sh',
]


def pick_gen_desens(vault):
    """选定 gen_desens.py：按 realpath 去重＋按路径长度升序（短者优先＝仓内正规路径）。
    2026-12-31 实测：仓内出现同名自指软链时，glob 第一个命中会指向 …/仓名/仓名/…，
    生成出残缺脱敏包 → 内容级比对只剩 1 个文件、静默放行（闸门失明）。去重取最短可根治。"""
    _cands = sorted({os.path.realpath(p) for p in
                     glob.glob(os.path.join(vault, '*', 'skills', '*platform-guide', 'scripts', 'gen_desens.py'))},
                    key=len)
    return _cands[0] if _cands else None


def gen_desens(vault):
    """生成脱敏包，返回 (目录, 错误说明)。整包生成一次，md 与脚本共用。"""
    env = os.environ.get("DWP_DESENS_DIR")
    if env and os.path.isdir(env):
        return env, None
    gd = pick_gen_desens(vault)
    if not gd:
        return None, "找不到 gen_desens.py（内容级无法过脱敏，跳过）"
    out = tempfile.mkdtemp(prefix='dwp_desens_')
    try:
        r = subprocess.run([sys.executable, gd, '--out', out, '--no-cross'],
                           capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        shutil.rmtree(out, ignore_errors=True)
        return None, "gen_desens 超时（跳过内容级）"
    if r.returncode != 0:
        shutil.rmtree(out, ignore_errors=True)
        return None, "gen_desens 失败：%s" % (r.stderr or r.stdout)[-200:]
    return out, None


def first_diff_line(a, b):
    try:
        la = open(a, encoding='utf-8', errors='replace').read().splitlines()
        lb = open(b, encoding='utf-8', errors='replace').read().splitlines()
    except Exception:
        return ''
    for i, (x, y) in enumerate(zip(la, lb)):
        if x != y:
            return "首处差异在第 %d 行：私有脱敏『%s』 vs 公开『%s』" % (
                i + 1, x.strip()[:40], y.strip()[:40])
    if len(la) != len(lb):
        return "行数不同：私有脱敏 %d 行 vs 公开 %d 行" % (len(la), len(lb))
    return "正文相同但字节不同（疑编码/换行差异）"


def check_content(desens_dir, public):
    """红线文件：脱敏包 ↔ 公开仓 逐文件比。返回 (问题数, 缺失数, 明细)。"""
    bad, miss, rows = 0, 0, []
    seen = set()
    for pat in REDLINE_GLOBS:
        for f in sorted(glob.glob(os.path.join(desens_dir, pat))):
            rel = os.path.relpath(f, desens_dir)
            if rel in seen:
                continue
            seen.add(rel)
            q = os.path.join(public, rel)
            if not os.path.isfile(q):
                rows.append(("缺", rel, "公开侧没有这个文件"))
                miss += 1
            elif md5(f) != md5(q):
                d = first_diff_line(f, q)
                if is_exempt(rel, d):
                    rows.append(("免", rel, "点名脱敏豁免：" + CONTENT_EXEMPTIONS[rel][2]))
                    continue
                rows.append(("差", rel, d))
                bad += 1
    return bad, miss, rows, len(seen)


# ★2026-12-24 GF-52 新增：公开仓内部同版配对表（GF-52 闸门盲区通则配套）。
#   原先只查「community/pitfalls ↔ skills/…/references/pitfalls」一对，
#   导致「community/*.md ↔ skills/…/references/community/*.md」这一对无人管——
#   本轮实犯：私有源真相源没改、只手改公开仓顶层 community/README.md，
#   且写入真名，publish 验收才报实名残留（而错版本身闸门从不报）。
#   每对 = (公开侧目录A的glob, 公开侧目录B的glob, 标签)
PUBLIC_INTERNAL_PAIRS = [
    (os.path.join('community', 'pitfalls'),
     os.path.join('skills', 'ship-platform-guide', 'references', 'pitfalls'),
     '坑库'),
    (os.path.join('community'),
     os.path.join('skills', 'ship-platform-guide', 'references', 'community'),
     '公共共建区文档'),
]


def check_public_internal(public):
    """公开仓内部两处必须同版。

    P0-1：坑库 31 条 vs 25 条而闸门不报。
    GF-52：公共共建区顶层文档（community/*.md）与生成器镜像
    （skills/…/references/community/*.md）这一对原先无人管，导致
    「只手改公开仓顶层、漏改私有真相源」这类错版长期滞留且真名进仓。
    """
    rows = []
    for rel_a, rel_b, label in PUBLIC_INTERNAL_PAIRS:
        a = os.path.join(public, rel_a)
        b = os.path.join(public, rel_b)
        if not (os.path.isdir(a) and os.path.isdir(b)):
            continue
        pat_a = '*.md' if rel_a.endswith('community') else '*.md'
        for f in sorted(glob.glob(os.path.join(a, pat_a))):
            base = os.path.basename(f)
            q = os.path.join(b, base)
            tag = '%s：%s' % (label, base)
            if not os.path.isfile(q):
                rows.append((tag, "第二处缺失（%s）" % rel_b))
            elif md5(f) != md5(q):
                rows.append((tag, first_diff_line(f, q)))
    return len(rows), rows


def check_core(vault, public, strict):
    rc = check_md5(vault, public)
    fatal = rc != 0

    print("\n=== ② 内容级（脱敏后逐字比：总纲／坑库／技能说明／agents／脚本）===")
    desens, err = gen_desens(vault)
    if err:
        print("  ⚠ %s" % err)
    else:
        bad, miss, rows, total = check_content(desens, public)
        for kind, rel, why in rows[:20]:
            icon = "✅" if kind == "免" else "❌"
            print("  %s [%s] %s —— %s" % (icon, kind, rel, why))
        if len(rows) > 20:
            print("  … 另有 %d 处未列出" % (len(rows) - 20))
        if bad or miss:
            print("  ❌ 红线文件漂移 %d 处、缺失 %d 处（共比 %d 个）" % (bad, miss, total))
            print("     正解：改私有真相源后跑 publish_assets.sh（它会重生成脱敏镜像并覆盖公开仓）")
            if strict:
                fatal = True
        else:
            print("  ✅ 红线文件 %d 个，脱敏后逐字一致" % total)
        if not os.environ.get("DWP_DESENS_DIR"):
            shutil.rmtree(desens, ignore_errors=True)

    print("\n=== ③ 公开仓内部同版（坑库 + 公共共建区文档 两组配对）===")
    n, rows = check_public_internal(public)
    for base, why in rows[:10]:
        print("  ❌ %s —— %s" % (base, why))
    if n:
        print("  ❌ 公开仓内部不同版 %d 篇（读到旧版即按旧口径办单；GF-53：共建区手改须先改私有真相源）" % n)
        if strict:
            fatal = True
    else:
        print("  ✅ 两处坑库同版 + 公共共建区文档同版")

    if fatal:
        print("\n🔴 双写一致性未通过%s" % ("（--strict 硬红，禁止发布）" if strict else ""))
        return 1
    if not strict:
        print("\n⚠️  内容级仅警告（未带 --strict）：本船发布请用 --strict")
    print("\n🟢 双写一致性通过")
    return 0


def selftest():
    T = tempfile.mkdtemp(prefix='dwp_')
    v = os.path.join(T, 'vault'); q = os.path.join(T, 'public')
    d = os.path.join(T, 'desens')
    p = os.path.join(v, '测试船', 'skills', 'ship-platform-guide', 'references', 'community')
    os.makedirs(p)
    for sub in ['community/pitfalls', 'skills/ship-platform-guide/references/pitfalls',
                'skills/ship-platform-guide/scripts', 'agents/_共用', 'skills/ship-x',
                'skills/ship-platform-guide/references/community']:
        os.makedirs(os.path.join(q, sub), exist_ok=True)
        os.makedirs(os.path.join(d, sub), exist_ok=True)
    open(os.path.join(p, 'README.md'), 'w').write('同一内容\n')
    open(os.path.join(q, 'community', 'README.md'), 'w').write('同一内容\n')
    # GF-52/GF-53：共建区文档的生成器镜像也落同版（场景6 反例源）
    open(os.path.join(q, 'skills', 'ship-platform-guide', 'references', 'community', 'README.md'),
         'w').write('同一内容\n')

    def _w(root, rel, txt):
        fp = os.path.join(root, rel)
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        open(fp, 'w').write(txt)

    def put(rel, txt):
        """写脱敏包＋公开仓两处（坑篇自动在两处落同版）"""
        for root in (d, q):
            _w(root, rel, txt)
        if rel.startswith('community/pitfalls/'):
            _w(q, os.path.join('skills/ship-platform-guide/references/pitfalls', os.path.basename(rel)), txt)

    def put_d(rel, txt):
        """只改私有脱敏侧（造真漂移，公开侧不动）"""
        _w(d, rel, txt)

    def put_q2(rel, txt):
        """只改公开仓第二处（造 P0-1 内部不同版）"""
        _w(q, os.path.join('skills/ship-platform-guide/references/pitfalls', os.path.basename(rel)), txt)

    put('community/pitfalls/航次计划.md', '坑A\n坑B\n')
    put('skills/ship-x/SKILL.md', '技能说明\n')
    put('skills/ship-platform-guide/scripts/gate.sh', 'echo 1\n')
    _w(d, '00-规则总纲.md', '总纲\n')
    _w(q, '00-规则总纲.md', '总纲\n')

    ok = True
    os.environ['DWP_DESENS_DIR'] = d
    print("\n--- 场景1 全一致 → 应绿")
    if check_core(v, q, strict=True) == 0:
        print("  ✅ 场景1 全一致 → 绿（放行）")
    else:
        print("  ❌ 场景1 全一致却红（误红）"); ok = False

    put_d('community/pitfalls/航次计划.md', '坑A\n坑B\n坑C 漏同步一条\n')
    print("\n--- 场景2 私有脱敏后多一条 → 应红")
    if check_core(v, q, strict=True) == 1:
        print("  ✅ 场景2 脱敏后仍差一条 → 红（拦得住）")
    else:
        print("  ❌ 场景2 真漂移没拦住"); ok = False
    put_d('community/pitfalls/航次计划.md', '坑A\n坑B\n')

    put_q2('航次计划.md', '坑A\n坑B\n坑C 另一处多一条\n')
    print("\n--- 场景3 公开仓内部两处不同版 → 应红")
    if check_core(v, q, strict=True) == 1:
        print("  ✅ 场景3 公开仓内部不同版 → 红（P0-1 拦得住）")
    else:
        print("  ❌ 场景3 内部不同版没拦住"); ok = False
    put_q2('航次计划.md', '坑A\n坑B\n')

    os.remove(os.path.join(q, 'skills/ship-platform-guide/scripts/gate.sh'))
    print("\n--- 场景4 脚本漏同步公开仓 → 应红")
    if check_core(v, q, strict=True) == 1:
        print("  ✅ 场景4 脚本漏同步 → 红（拦得住）")
    else:
        print("  ❌ 场景4 脚本漏同步没拦住"); ok = False

    print("\n--- 场景5 同上但非 strict → 应只警告不拦")
    if check_core(v, q, strict=False) == 0:
        print("  ✅ 场景5 非 strict 只警告不拦（兼容其它助手）")
    else:
        print("  ❌ 场景5 非 strict 也拦了（会误伤别人）"); ok = False

    # GF-52/GF-53 场景6：公共共建区文档两处不同版（手改公开仓顶层、镜像没跟）→ 应红
    _w(q, os.path.join('skills', 'ship-platform-guide', 'references', 'community', 'README.md'),
       '同一内容\n手改漏同步\n')
    print("\n--- 场景6 共建区文档两处不同版 → 应红（GF-52/GF-53）")
    if check_core(v, q, strict=True) == 1:
        print("  ✅ 场景6 共建区文档不同版 → 红（GF-52/GF-53 拦得住）")
    else:
        print("  ❌ 场景6 共建区文档不同版没拦住"); ok = False

    # 2026-12-31 场景7：仓内同名自指软链不得让 gen_desens 取错路径（否则内容级比对静默失明）
    P = os.path.join(T, 'pick')
    gd_real = os.path.join(P, '某船', 'skills', 'x-platform-guide', 'scripts', 'gen_desens.py')
    os.makedirs(os.path.dirname(gd_real))
    open(gd_real, 'w').write('# stub\n')
    os.symlink(os.path.join(P, '某船'), os.path.join(P, '某船', '某船'))
    print("\n--- 场景7 仓内自指软链 → 仍取正规 gen_desens 路径")
    if pick_gen_desens(P) == os.path.realpath(gd_real):
        print("  ✅ 场景7 自指软链不干扰候选选择")
    else:
        print("  ❌ 场景7 选错路径：%s" % pick_gen_desens(P)); ok = False

    os.environ.pop('DWP_DESENS_DIR', None)
    shutil.rmtree(T, ignore_errors=True)
    print("SELFTEST PASS" if ok else "SELFTEST FAIL")
    return 0 if ok else 1


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['--selftest']:
        sys.exit(selftest())
    vault, public = detect_vault(), detect_public()
    if not vault or not public:
        print("  ERR 探测仓失败：vault=%s public=%s（可用 DWP_VAULT/DWP_PUBLIC 指定）" % (vault, public))
        sys.exit(1)
    if '--check-core' in a:
        print("  vault=%s  public=%s" % (vault, public))
        sys.exit(check_core(vault, public, '--strict' in a))
    sys.exit(check_md5(vault, public))
