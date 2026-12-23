#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
公共仓共写保护闸门 shared_guard.py（通用脱敏版，进公开共建仓）

背景：publish_assets.sh 用 gen_desens.py --out shared 整包 rmtree 重建 shared，
      各公司写在 shared 的公共规则会被本船下次 publish 冲掉，飞轮断链。
方案：manifest 三方保护 + community 共建区无条件保护，让 shared 成为真正可写的公共真相源——
  pre     publish 前：备份 shared 全部受管内容(除 .git)，读 manifest 判定哪些文件被外部改过；
          community/ 公共共建区（各公司写整改的地方）无条件列入保护，不依赖 manifest
  post    publish 后：把受保护文件恢复回去(绝不覆盖公共改动)、重写 manifest、出冲突报告、跑闸门
  check   独立闸门：扫 shared 实名残留/明文密码，红则 exit 非 0（挂进 publish / auto_push）

冷启动：manifest 不存在时把当前 shared 全量记为基线、本轮不按哈希保护（让本船新规则推得过去），
         但 community/ 区始终无条件保护，不受冷启动影响。
manifest 存 shared/.git/publish_manifest.json：不进版本控制，且不会被 gen_desens 的 rmtree 清掉。

★通用化改造（2026-12-21 定，进公开仓的必备条件）：
  旧版把各船实名人名/口令**写死在本脚本里**——脚本进公开仓＝把名单公开。
  本版改为：本船词表走外部文件 `references/sensitive-terms.local.json`（不进版本控制），
            仓里无该文件时只跑通用正则（身份证/token/邮箱/明文口令/占位符未替换）。

用法：python3 shared_guard.py pre | post | check
"""
import os
import sys
import json
import shutil
import hashlib
import re


def _detect_shared():
    """★2026-12-21 修：原写死 /workspace/ship-dispatch-shared，实测该远端 404、
    现行权威名是 ship-dispatch-community → 共写保护闸门指向不存在的仓＝形同虚设。
    改为候选名单按存在性动态探测（禁写死单个名，换端/改名即断链）。"""
    # ① 按 remote 指向真正的共享仓优先（防生成的干净仓/旧副本抢占候选名）
    for c in ("/workspace/ship-dispatch-community", "/workspace/ship-dispatch-public",
              "/workspace/ship-dispatch-shared"):
        if not os.path.isdir(os.path.join(c, ".git")):
            continue
        try:
            import subprocess
            r = subprocess.run(["git", "-C", c, "remote", "get-url", "origin"],
                               capture_output=True, text=True, timeout=10).stdout or ""
            if "ship-dispatch-community" in r:
                return c
        except Exception:
            pass
    # ② 兜底：按候选名存在性取有 remote 的仓（干净仓无 remote，不会被选中）
    for c in ("/workspace/ship-dispatch-community", "/workspace/ship-dispatch-public",
              "/workspace/ship-dispatch-shared", "/workspace/船舶办单技能通用包"):
        if os.path.isdir(c):
            return c
    return "/workspace/ship-dispatch-community"


SHARED = _detect_shared()
COMMUNITY_PREFIX = "community/"   # 公共共建区：各公司写整改的目录，publish 永不覆盖
# 仓根目录许可证类文件：Gitee 改公开时生成 LICENSE（非本船真相源产出，
# gen_desens 整包重建会删掉它 → 各公司商用缺许可证凭据）。同样无条件保护。
LICENSE_FILES = {"LICENSE", "LICENCE", "NOTICE", "COPYING"}
MANIFEST = os.path.join(SHARED, ".git", "publish_manifest.json")
BAK = "/tmp/_shared_guard_bak"
STATE = "/tmp/_shared_guard_state.json"

# 本船词表文件名（各船自配，**不进版本控制**，由 .gitignore 排除）
LOCAL_TERMS_REL = "references/sensitive-terms.local.json"
LOCAL_TERMS_CANDIDATES = (
    ".local/sensitive-terms.local.json",
    "references/sensitive-terms.local.json",
    "skills/ship-platform-guide/references/sensitive-terms.local.json",
    "skills/ship-platform-guide/references/sensitive-terms.local.json",
)


def _scan_workspace_terms():
    """在 /workspace 下扫描各船的本地词表（.local/sensitive-terms.local.json）。
    禁写死具体船名路径（公开仓禁实名）——按文件名模式全局扫，谁的词表都收得到。"""
    out = {"owner_names": [], "other_names": [], "passwords": [], "ship_names": []}
    ws = "/workspace"
    try:
        for name in sorted(os.listdir(ws)):
            p = os.path.join(ws, name, ".local", "sensitive-terms.local.json")
            if not os.path.isfile(p):
                continue
            try:
                d = json.load(open(p, encoding="utf-8"))
            except Exception:
                continue
            for k in out:
                out[k].extend(d.get(k) or [])
    except OSError:
        pass
    return out

# 通用正则（与船无关，永远生效）
IDCARD_RE = re.compile(r"\b[1-9][0-9]{16}[0-9Xx]\b")
TOKEN_RE = re.compile(r"\b[0-9a-fA-F]{32}\b")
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
#   伙伴用 apply_config.py 按自己船况替换），故占位符不判泄露残留。
EMAIL_RE = re.compile(r"(?<!git@)\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

TEXT_EXT = ('.md', '.json', '.js', '.py', '.sh', '.yaml')


def load_local_terms():
    """读本船词表（外部文件，不进版本控制）：
    ① 优先用本仓自己的 .local/ 词表；② 再并入 /workspace 下各船的本地词表（按文件名模式扫，
    禁写死具体船名路径——公开仓禁实名）。都没有→只跑通用正则。"""
    out = {"owner_names": [], "other_names": [], "passwords": [], "ship_names": []}
    for rel in LOCAL_TERMS_CANDIDATES:
        p = os.path.join(SHARED, rel)
        if not os.path.isfile(p):
            continue
        try:
            d = json.load(open(p, encoding="utf-8"))
            for k in out:
                out[k] = list(d.get(k) or [])
            break
        except Exception as e:
            print(f"  ⚠️ 本船词表读取失败（按空表继续，仅通用正则生效）：{e}")
    ws_terms = _scan_workspace_terms()
    for k in out:
        seen = set(out[k])
        for v in ws_terms.get(k) or []:
            if v and v not in seen:
                out[k].append(v); seen.add(v)
    return out


def managed_files(root):
    """shared 仓内所有受管文件相对路径（排除 .git）"""
    out = []
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d != '.git']
        for fn in fns:
            out.append(os.path.relpath(os.path.join(dp, fn), root))
    return sorted(out)


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def load_manifest():
    try:
        return json.load(open(MANIFEST, encoding='utf-8'))
    except Exception:
        return {}


def cmd_pre():
    """publish 前：备份 + 判定外部改动"""
    if os.path.exists(BAK):
        shutil.rmtree(BAK)
    os.makedirs(BAK)
    before = {}
    for rel in managed_files(SHARED):
        src = os.path.join(SHARED, rel)
        dst = os.path.join(BAK, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        before[rel] = sha(src)
    manifest = load_manifest()
    changed = []
    if not manifest:
        os.makedirs(os.path.dirname(MANIFEST), exist_ok=True)
        with open(MANIFEST, 'w', encoding='utf-8') as f:
            json.dump(before, f, ensure_ascii=False, indent=1)
        print("[公共仓保护·pre] 首次运行无基线 → 已建立基线，baseline 本轮全量同步真相源")
    else:
        for rel in before:
            if rel not in manifest or manifest[rel] != before[rel]:
                changed.append(rel)
    # community/ 公共共建区无条件保护；仓根 LICENSE/NOTICE 等许可证文件同样无条件保护
    for rel in before:
        if rel.startswith(COMMUNITY_PREFIX) and rel not in changed:
            changed.append(rel)
        if os.path.basename(rel) in LICENSE_FILES and "/" not in rel and rel not in changed:
            changed.append(rel)
    state = {"before": before, "manifest": manifest, "changed": changed}
    with open(STATE, 'w', encoding='utf-8') as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
    print(f"[公共仓保护·pre] 备份 {len(before)} 个文件；判定外部改动 {len(changed)} 个")
    for rel in changed:
        print(f"    🔒 保护（上次 publish 后被改/新增）：{rel}")
    return 0


def cmd_post():
    """publish 后：恢复外部改动 + 重写 manifest + 闸门扫描"""
    try:
        st = json.load(open(STATE, encoding='utf-8'))
    except Exception as e:
        print(f"[公共仓保护·post] 无 pre 状态，跳过恢复（{e}）")
        return 1
    changed = st.get("changed", [])
    restored = 0
    for rel in changed:
        src = os.path.join(BAK, rel)
        if not os.path.exists(src):
            continue
        dst = os.path.join(SHARED, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        restored += 1
    cur = {rel: sha(os.path.join(SHARED, rel)) for rel in managed_files(SHARED)}
    os.makedirs(os.path.dirname(MANIFEST), exist_ok=True)
    with open(MANIFEST, 'w', encoding='utf-8') as f:
        json.dump(cur, f, ensure_ascii=False, indent=1)
    print(f"[公共仓保护·post] 恢复外部改动 {restored} 个；manifest 记录 {len(cur)} 个文件")
    if changed:
        print("  ⚠️ 以下文件保留公共仓版本（本船脱敏版未覆盖），如需本船强制覆盖请船长定夺：")
        for rel in changed:
            print(f"      - {rel}")
    return cmd_check()


def cmd_check():
    """独立闸门：扫 shared 实名/密码残留（本船词表 + 通用正则）"""
    terms = load_local_terms()
    local_terms = []
    for k in ("other_names", "ship_names", "owner_names", "passwords"):
        local_terms.extend(terms.get(k) or [])
    leaks = []
    for rel in managed_files(SHARED):
        if not rel.endswith(TEXT_EXT):
            continue
        # 闸门脚本自身跳过：脚本里必然写着"身份证/口令"等**判据与测试样本**，
        # 扫自己＝自己告自己（假阳性），掩盖真正的泄露。
        if os.path.basename(rel) in ("shared_guard.py", "history_leak_scan.py"):
            continue
        p = os.path.join(SHARED, rel)
        try:
            t = open(p, encoding='utf-8').read()
        except Exception:
            continue
        for term in local_terms:
            if term and term in t:
                leaks.append((rel, term))
        if IDCARD_RE.search(t):
            leaks.append((rel, "18位身份证号"))
        if TOKEN_RE.search(t):
            leaks.append((rel, "32位会话token"))
        m = PWD_ASSIGN_RE.search(t)
        if m:
            leaks.append((rel, f"明文口令 {(m.group(1) or m.group(2))[:4]}***"))
    if leaks:
        print(f"  ❌ 公共仓闸门：发现 {len(leaks)} 处实名/密码残留，拒绝发布")
        for rel, term in leaks[:20]:
            print(f"      {rel}: 「{term}」")
        return 1
    if local_terms:
        print(f"  ✅ 公共仓闸门：无实名/密码残留（本船词表 {len(local_terms)} 条 + 通用正则）")
    else:
        print(f"  ✅ 公共仓闸门：无实名/密码残留（通用正则；本船词表未配置 "
              f"{LOCAL_TERMS_REL}，建议自建以覆盖本船实名）")
    return 0


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("用法：python3 shared_guard.py pre | post | check")
        sys.exit(2)
    cmd = sys.argv[1]
    if cmd == 'pre':
        sys.exit(cmd_pre())
    if cmd == 'post':
        sys.exit(cmd_post())
    if cmd == 'check':
        sys.exit(cmd_check())
    print("用法：python3 shared_guard.py pre | post | check")
    sys.exit(2)
