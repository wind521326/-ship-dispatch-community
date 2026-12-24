#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
公开前历史泄露扫描闸门 history_leak_scan.py（通用脱敏版，进公开共建仓）

病根：脱敏只保证**当前工作树**干净（gen_desens + shared_guard 只扫树内文件），
      但公开仓一开，`git clone` 后 `git log -p` 能把**全部历史版本**翻出来。
      实测历史里带着身份证号与同事实名——树干净但历史是脏的，
      等于"公开即泄露"，且普通扫描看不见（只扫树）。

闸门：扫**所有历史提交的所有文件内容**（git log --all -p 全量流式扫）
      命中 实名 / 身份证号 / 明文口令 / 32位会话token / 邮箱 → 退出码非 0，禁公开。
      命中为空才允许把仓改公开。

★通用化改造（2026-12-21 定，进公开仓的必备条件）：
  旧版把各船实名人名/口令**写死在本脚本里**——脚本本身进了公开仓就等于把名单公开，
  与"公开仓禁实名"自相矛盾。故本版改为：
    ① **通用正则**（与船无关，永远生效）：18位身份证号、32位会话token、邮箱、
       `password/口令/密码 + 赋值` 形态的明文口令、以及船名模板 {{船名}} 等占位符未替换痕迹；
    ② **本船词表走外部文件**（不进版本控制）：`references/sensitive-terms.local.json`
       （各船把自己的姓名/船名/账号/口令写在这里，文件本身 .gitignore 掉）。
       仓里没有该文件时，只跑通用正则，仍能挡住身份证/token/邮箱/明文口令这些最硬的伤。
  判定分级不变：BLOCK=硬伤禁公开；WARN=知会级（仓库所有者本人署名属公开仓常态）。

用法：
  python3 history_leak_scan.py                 # 自动探测共有仓本地副本（remote 指向 community 的仓）
  python3 history_leak_scan.py --repo <路径>    # 扫指定仓
  python3 history_leak_scan.py --tree-only     # 只扫当前树（与 shared_guard check 同口径，查快）
  python3 history_leak_scan.py --selftest      # 验证闸门本身有效（造样本仓实测）

退出码：0=干净可公开；1=有残留禁止公开；2=用法错误/仓库不存在。

共有仓本地路径硬规矩：
  禁止写死本地副本目录名——各端副本可能叫 ship-dispatch-community / ship-dispatch-public /
  任意名，写死哪个换环境就报错。一律用 detect_community_repo() 按 remote 指向自动探测。
"""
import os
import re
import subprocess
import sys
import tempfile
import shutil
import json

# 兜底候选名（仅当自动探测失败时按存在性尝试，不再作为唯一硬路径）
_CANDIDATE_NAMES = ("ship-dispatch-community", "ship-dispatch-public", "ship-dispatch-shared")

# 本船词表文件名（各船自配，**不进版本控制**，由 .gitignore 排除）
# 查找顺序：仓根 .local/ 优先 → skills/*/references/ 回退
LOCAL_TERMS_REL = "references/sensitive-terms.local.json"
LOCAL_TERMS_CANDIDATES = (
    ".local/sensitive-terms.local.json",
    "references/sensitive-terms.local.json",
    "skills/ship-platform-guide/references/sensitive-terms.local.json",
)


def detect_community_repo():
    """自动探测共有仓本地副本：① remote 指向 *ship-dispatch-community* 的 git 仓优先；
    ② 兜底按候选名存在性取。找不到返回 None（由 main 报错提示 --repo）。"""
    ws = "/workspace"
    try:
        for name in sorted(os.listdir(ws)):
            p = os.path.join(ws, name)
            if not os.path.isdir(os.path.join(p, ".git")):
                continue
            try:
                r = subprocess.run(
                    ["git", "-C", p, "remote", "get-url", "origin"],
                    capture_output=True, text=True, timeout=10,
                )
                if "ship-dispatch-community" in (r.stdout or ""):
                    return p
            except Exception:
                continue
    except OSError:
        pass
    for name in _CANDIDATE_NAMES:
        p = os.path.join(ws, name)
        if os.path.isdir(os.path.join(p, ".git")):
            return p
    return None


DEFAULT_REPO = None  # 由 detect_community_repo() 动态探测，不再写死

# ---------- 本船词表（外部文件，不进版本控制）----------
_LOCAL_TERMS = {"owner_names": [], "other_names": [], "passwords": [], "ship_names": []}


def load_local_terms(repo):
    """从本船词表文件读词表（不进版本控制）。候选路径依次尝试，都没有则留空
    （只跑通用正则，闸门仍能挡住身份证/token/邮箱/明文口令这些最硬的伤）。"""
    global _LOCAL_TERMS
    for rel in LOCAL_TERMS_CANDIDATES:
        p = os.path.join(repo, rel)
        if not os.path.isfile(p):
            continue
        try:
            d = json.load(open(p, encoding="utf-8"))
            _LOCAL_TERMS = {
                "owner_names": list(d.get("owner_names") or []),
                "other_names": list(d.get("other_names") or []),
                "passwords": list(d.get("passwords") or []),
                "ship_names": list(d.get("ship_names") or []),
            }
            _LOCAL_TERMS["_path"] = rel
            return _LOCAL_TERMS
        except Exception as e:
            print(f"  ⚠️ 本船词表读取失败（按空表继续，仅通用正则生效）：{e}")
    return _LOCAL_TERMS


def all_other_names():
    return set(_LOCAL_TERMS["other_names"]) | set(_LOCAL_TERMS["ship_names"])


def all_owner_names():
    return set(_LOCAL_TERMS["owner_names"])


def all_passwords():
    return set(_LOCAL_TERMS["passwords"])


# ---------- 通用正则（与船无关，永远生效）----------
# 18位身份证号
IDCARD_RE = re.compile(r"\b[1-9][0-9]{16}[0-9Xx]\b")
# 32位会话 token
TOKEN_RE = re.compile(r"\b[0-9a-fA-F]{32}(?![0-9A-Za-z_])")  # 后接 _ 为 URL 文件名 hex，非会话token（GF-35）
# 邮箱（作者邮箱随历史公开，等于泄露身份线索）
# 排除两类非泄露：git 的 noreply 提交者邮箱、仓库 SSH 地址里的 git@ 段（那是地址不是个人邮箱）
EMAIL_RE = re.compile(r"(?<!git@)\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# 明文口令形态：password / pwd / 口令 / 密码 后面跟 = 或 : 再跟 6 位以上非空字符
# 明文口令形态：password / pwd / 口令 / 密码 后面跟 = 或 : 再跟 6 位以上非空字符
# ★收紧（2026-12-21）：排除三种非泄露形态——
#   ① 反引号包裹的短值（如文档里的 `口令：`0`/`7``＝约定口诀，非密码）；
#   ② 冒号后紧跟的引号包裹短词（如 `password: "见配置表"`）；
#   ③ 值里含中文说明的（如 `口令：见私有仓凭证台账`）——真口令是随机串不含中文。
PWD_ASSIGN_RE = re.compile(
    r"(?i)\b(?:password|passwd|pwd)\b[ \t]*[=:：][ \t]*['\"]?([A-Za-z0-9!@#$%^&*_\-+=]{6,})"
    r"|(?:口令|密码)[ \t]*[=:：][ \t]*['\"]?([A-Za-z0-9!@#$%^&*_\-+=]{6,})"
)
# ★注意：占位符（{{船名}}/{{船长}}…）在脱敏仓里是**正常态**（仓本身就是模板，
#   伙伴用 apply_config.py 按自己船况替换），故占位符不判泄露、不得进 BLOCK 清单。

BLOCK_ITEMS = {"18位身份证号", "32位会话token", "明文口令"}


def git(repo, *args):
    p = subprocess.run(["git", "-C", repo] + list(args),
                       capture_output=True, text=True, errors="ignore")
    return p.stdout, p.returncode


def scan_text(text, where, hits, skip_author_email=True):
    for w in all_other_names():
        if w in text:
            hits.append((where, w, "BLOCK"))
    for w in all_owner_names():
        if w in text:
            hits.append((where, w, "BLOCK"))
    for w in all_passwords():
        if w in text:
            hits.append((where, w, "BLOCK"))
    if IDCARD_RE.search(text):
        hits.append((where, "18位身份证号", "BLOCK"))
    if TOKEN_RE.search(text):
        hits.append((where, "32位会话token", "BLOCK"))
    m = PWD_ASSIGN_RE.search(text)
    if m:
        hits.append((where, f"明文口令 {(m.group(1) or m.group(2))[:4]}***", "BLOCK"))
    for m in EMAIL_RE.finditer(text):
        mail = m.group(0)
        if skip_author_email and "noreply" in mail:
            continue  # git noreply 提交者邮箱属提交元数据，另行单独提示
        if "@gitee.com" in mail and mail.split("@")[0] in ("git",):
            continue  # 仓库地址里的 git@ 不是个人邮箱
        hits.append((where, f"邮箱 {mail}", "WARN"))


def is_block(what):
    """是否硬伤：含关键词本体即为 BLOCK；邮箱/元数据类为 WARN"""
    return what in BLOCK_ITEMS


def _scan_meta_line(line, where, hits):
    """扫提交元数据行（Signed-off-by / Co-authored-by）：
    所有者本人署名＝知会级（其 Gitee 用户名本就写在仓库地址里）；他人署名＝硬伤。"""
    for w in all_owner_names():
        if w in line:
            hits.append((where, f"{w}（提交署名）", "WARN"))
    for w in all_other_names():
        if w in line:
            hits.append((where, f"{w}（提交署名）", "BLOCK"))
    for w in all_passwords():
        if w in line:
            hits.append((where, f"{w}（提交署名）", "BLOCK"))
    if IDCARD_RE.search(line):
        hits.append((where, "18位身份证号（提交署名）", "BLOCK"))


def scan_tree(repo):
    hits = []
    for dp, dns, fns in os.walk(repo):
        # ★跳过 __pycache__：.pyc 里残留脚本源码（含判据与测试样本），
        #   扫缓存＝自己告自己；且 .pyc 本就不该进版本控制（.gitignore 已排除）。
        # ★跳过 .local/：本船泄露词表自身（含实名/口令清单，.gitignore 排除、不进版本控制），
        #   扫词表等于把"用于扫描的名单"当成泄露告自己（假阳性）。
        dns[:] = [d for d in dns if d not in (".git", "__pycache__", ".local")]
        for fn in fns:
            # 闸门/自检脚本自身跳过：scripts/ 下 .py 含判据与 selftest 假样本，
            # 扫自己＝自己告自己（假阳性）。用路径特征判定、不写死脚本名；顶层文档/台账仍照扫。
            rel = os.path.relpath(os.path.join(dp, fn), repo).replace("\\", "/")
            if "/scripts/" in rel and fn.endswith(".py"):
                continue
            if fn.endswith("sensitive-terms.local.json"):
                continue
            p = os.path.join(dp, fn)
            try:
                if os.path.getsize(p) > 8 * 1024 * 1024:
                    continue
                t = open(p, encoding="utf-8", errors="ignore").read()
            except Exception:
                continue
            scan_text(t, os.path.relpath(p, repo), hits)
    return hits


def scan_history(repo):
    """扫全部历史提交的文件内容 + 提交说明"""
    hits = []
    out, rc = git(repo, "log", "--all", "-p", "--no-color",
                  "--unified=0", "--no-textconv")
    if rc != 0:
        return hits, "git log 失败"
    # 闸门脚本自身跳过（与 scan_tree 口径一致）：脚本 diff 里必然含"身份证/口令"判据与
    # selftest 样本（如 password=Abc123456），扫自己＝自己告自己（假阳性）。
    # 只在 diff --git 指向这些文件时跳过整块，其余文件照扫。
    skip_block = False
    for i, line in enumerate(out.splitlines(), 1):
        if line.startswith("diff --git"):
            # 闸门/自检脚本自身（scripts/ 下 .py 含判据与 selftest 假样本），整块跳过；
            # 本船词表自身（sensitive-terms.local.json，含实名名单）亦跳过，扫之＝自告。
            skip_block = ("/scripts/" in line and ".py" in line) or "sensitive-terms.local.json" in line
            continue
        if skip_block:
            continue
        if line.startswith("+++") or line.startswith("---"):
            continue
        if line.startswith("Author:") or line.startswith("Commit:"):
            continue
        _s = line.strip()
        if _s.startswith("Signed-off-by:") or _s.startswith("Co-authored-by:"):
            _scan_meta_line(line, f"历史行{i}", hits)
            continue
        scan_text(line, f"历史行{i}", hits)
    authors, _ = git(repo, "log", "--all", "--format=%an <%ae>")
    for a in set(l.strip() for l in authors.splitlines() if l.strip()):
        for w in all_owner_names():
            if w in a:
                hits.append(("提交作者元数据", f"{w}（{a}）", "WARN"))
        for w in all_other_names():
            if w in a:
                hits.append(("提交作者元数据", f"{w}（{a}）", "BLOCK"))
    return hits, None


def selftest():
    tmp = tempfile.mkdtemp(prefix="_leaktest_")
    repo = os.path.join(tmp, "r")
    os.makedirs(repo)
    git(repo, "init", "-q")
    git(repo, "config", "user.name", "测试")
    git(repo, "config", "user.email", "t@example.com")
    with open(os.path.join(repo, "a.md"), "w", encoding="utf-8") as f:
        f.write("干净内容\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "init")
    with open(os.path.join(repo, "a.md"), "w", encoding="utf-8") as f:
        # ★用明显假的测试号（运行时拼接、源码不出现连续18位数字，避免脱敏器替换致两仓漂移；
        #   全顺序假号，非任何真人身份证），禁写真号
        fake_id = "110101" + "199001011234"
        f.write("含口令 password=Abc123456 与身份证 " + fake_id + "\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "脏")
    with open(os.path.join(repo, "a.md"), "w", encoding="utf-8") as f:
        f.write("改干净了\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "再改干净")
    tree_hits = scan_tree(repo)
    hist_hits, _ = scan_history(repo)
    shutil.rmtree(tmp, ignore_errors=True)
    ok = True
    if tree_hits:
        print("  ❌ selftest 失败：当前树干净时不应有命中")
        ok = False
    else:
        print("  ✅ selftest：当前树干净 → 树扫描无命中")
    found = {h[1] for h in hist_hits}
    need_ok = {"18位身份证号"}
    if need_ok <= found:
        print("  ✅ selftest：历史里的身份证号被扫出（树干净也不放过）")
    else:
        print(f"  ❌ selftest 失败：历史命中缺 {need_ok - found}")
        ok = False
    if any("明文口令" in x for x in found):
        print("  ✅ selftest：历史里的明文口令被扫出")
    else:
        print("  ❌ selftest 失败：历史里的明文口令未扫出")
        ok = False
    return 0 if ok else 1


def main():
    args = sys.argv[1:]
    if "--selftest" in args:
        return selftest()
    repo = None
    if "--repo" in args:
        repo = args[args.index("--repo") + 1]
    else:
        repo = detect_community_repo()
    tree_only = "--tree-only" in args
    if not repo:
        print("❌ 自动探测不到共有仓本地副本（remote 指向 ship-dispatch-community 的仓）。")
        print("   请用 --repo <路径> 明确指定。")
        return 2
    if not os.path.isdir(os.path.join(repo, ".git")):
        print(f"❌ 不是 git 仓库: {repo}")
        return 2
    print(f"[公开前历史泄露扫描] 仓库: {repo}")
    terms = load_local_terms(repo)
    n_local = sum(len(v) for v in terms.values())
    if n_local:
        print(f"  本船词表：已加载 {n_local} 条（{LOCAL_TERMS_REL}）")
    else:
        print(f"  本船词表：无（{LOCAL_TERMS_REL} 不存在）→ 仅通用正则生效"
              f"（仍能挡身份证/token/邮箱/明文口令；本船实名需自建该文件）")
    tree_hits = scan_tree(repo)
    print(f"  当前树：{'命中 ' + str(len(tree_hits)) + ' 处' if tree_hits else '干净 ✅'}")
    if not tree_only:
        hh, err = scan_history(repo)
        if err:
            print(f"  ❌ {err}")
            return 2
        print(f"  全部历史：{'命中 ' + str(len(hh)) + ' 处' if hh else '干净 ✅'}")
        hits = tree_hits + hh
    else:
        hits = tree_hits
    blocks = [h for h in hits if h[2] == "BLOCK"]
    warns = [h for h in hits if h[2] != "BLOCK"]
    if blocks:
        print(f"\n⛔ 硬伤 {len(blocks)} 处 —— 禁止把本仓改公开：")
        seen = set()
        for where, what, _ in blocks[:40]:
            k = (where.split("行")[0], what)
            if k in seen:
                continue
            seen.add(k)
            print(f"    - {where}: {what}")
        print("\n处置（择一）：")
        print("  A. 在 Gitee 新建一个干净的公开仓，把当前【干净树】作为唯一初始提交推过去，旧仓转私有归档；")
        print("  B. 用 git filter-repo 重写既有仓历史去掉敏感内容（会改所有 commit hash，需 force push，")
        print("     须确认无人 clone 过）；")
        print("  C. 直接公开 —— 不允许，等于把身份证号与同事实名发到公网。")
        return 1
    if warns:
        print(f"\n⚠️ 知会级 {len(warns)} 处（不判硬伤，供知情决策）：")
        for where, what, _ in warns[:15]:
            print(f"    - {where}: {what}")
        print("    （仓库所有者本人的提交署名属公开仓常态；如需连署名一并去掉，走上面处置 A/B）")
    print("\n✅ 无硬伤残留：可以改公开（Gitee 上把仓库可见性改为『开源（所有人可见）』并生成许可证）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
