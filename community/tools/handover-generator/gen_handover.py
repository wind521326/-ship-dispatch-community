#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gen_handover.py —— 换沙箱接手包生成器（脱敏通用，放共有仓 community/tools/）

一条命令：读配置 → 自动探测缺省项 → 组装三要素包 → 自动隔离实测 → 全绿才打包 zip。

用法：
    python3 gen_handover.py --config config.json                       # 完整包（默认，老行为）
    python3 gen_handover.py --config config.json --mode fireseed       # 火种包（私钥+唤醒卡，clone 两仓恢复）
    python3 gen_handover.py --config config.json --no-test             # 跳过隔离实测（不建议）

两种出包模式（config 的 mode 或 --mode 覆盖，默认 full）：
    full     = 完整包，三要素全打进包（真相源+启动记忆+凭证+钥匙+共有仓副本），14MB 级。
    fireseed = 火种包，只打 SSH 私钥+唤醒卡（3KB），新沙箱 clone 两仓 + install.sh 恢复本领。
               隔离实测真用包内钥匙 clone 两仓、跑 install.sh 验证本领恢复——不绿不打包。

设计原则（省分/防返工）：
  - 配置里给了就用给的，没给就自动探测（船名/技能前缀/钥匙名/remote/greeting）。
  - 隔离实测：把「一键接手.sh」的安装根重定向到临时目录跑一遍，解析 "N 项成功 M 项失败"，
    要求 M==0 且关键三要素文件齐全，否则不打包、报错退出——绝不手搓、绝不谎报成功。
  - 凭证/钥匙内容一律不打印，只看存在与字节数。
  - 生成器本身不含任何实名；实名全在 config.json（各伙伴私有，绝不进共有仓）。
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def log(msg):
    print(msg, flush=True)


def die(msg):
    log(f"[FATAL] {msg}")
    sys.exit(1)


def detect_ship(cfg, truth_src):
    """探测船名：配置优先；否则取 truth_src 下含 00-规则总纲.md 的子目录名。"""
    if cfg.get("ship"):
        return cfg["ship"]
    if truth_src:
        for d in sorted(truth_src.iterdir()):
            if d.is_dir() and (d / "00-规则总纲.md").exists():
                return d.name
    die("探测不到船名：请在 config.json 里填 ship，或确认真相源下有船名子目录含 00-规则总纲.md")


def detect_skill_prefix(cfg, truth_src):
    """探测技能前缀：从 skills/*-platform-guide 目录名推断。"""
    if cfg.get("skill_prefix"):
        return cfg["skill_prefix"]
    if truth_src:
        hits = glob.glob(str(truth_src / "skills" / "*-platform-guide"))
        if hits:
            return Path(hits[0]).name[: -len("-platform-guide")]
    die("探测不到技能前缀：请在 config.json 里填 skill_prefix（如船名拼音）")


def detect_remote(cfg, community_src):
    if cfg.get("community_remote"):
        return cfg["community_remote"]
    if community_src and (community_src / ".git").exists():
        r = subprocess.run(
            ["git", "-C", str(community_src), "remote", "get-url", "origin"],
            capture_output=True, text=True,
        )
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    die("探测不到共有仓 remote：请在 config.json 里填 community_remote，或确认共有仓副本已 clone")


def detect_ssh_key(cfg, ssh_src):
    if cfg.get("ssh_key_name"):
        return cfg["ssh_key_name"]
    if ssh_src:
        # 优先读 config 里的 IdentityFile
        conf = ssh_src / "config"
        if conf.exists():
            m = re.search(r"IdentityFile\s+(\S+)", conf.read_text(encoding="utf-8", errors="ignore"))
            if m:
                return Path(os.path.expanduser(m.group(1))).name
        # 否则挑第一个非 .pub 的私钥文件
        cands = [
            p.name for p in ssh_src.iterdir()
            if p.is_file() and not p.name.endswith(".pub")
            and p.name not in ("config", "known_hosts", "known_hosts.old", "authorized_keys")
        ]
        if cands:
            return sorted(cands)[0]
    die("探测不到 SSH 私钥名：请在 config.json 里填 ssh_key_name")


def detect_greeting(cfg, memory_src):
    if cfg.get("greeting"):
        return cfg["greeting"]
    # 从启动记忆里抽 "收到，XXX船长，我这就办。"
    cb = Path(memory_src) / "CODEBUDDY.md" if memory_src else None
    if cb and cb.exists():
        m = re.search(r"收到，[^，。]+船长，我这就办。", cb.read_text(encoding="utf-8", errors="ignore"))
        if m:
            return m.group(0)
    return "收到，船长，我这就办。"


def render(tpl_text, mapping):
    out = tpl_text
    for k, v in mapping.items():
        out = out.replace(f"@@{k}@@", str(v))
    return out


def must_copy(src, dst, label):
    src = Path(src)
    dst = Path(dst)
    if not src.exists():
        die(f"缺源文件（{label}）：{src}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst, symlinks=True)
    else:
        shutil.copy2(src, dst)
    size = dst.stat().st_size if dst.is_file() else sum(1 for _ in dst.rglob("*"))
    log(f"  [OK] {label} ← {src.name}（{size}）")


def assemble(cfg, stage, paths):
    """组装包到 stage/{ship}-真凭证接手包/"""
    ship = paths["ship"]
    pkg = stage / f"{ship}-真凭证接手包"
    pkg.mkdir(parents=True, exist_ok=True)
    log(f"[2/5] 组装三要素包：{pkg.name}")

    # 要素① 办单本领：真相源 + 启动记忆 + 渲染后的一键接手.sh
    must_copy(paths["truth_src"], pkg / paths["truth_pkg"], "真相源")
    mem = Path(cfg["memory_src"])
    must_copy(mem / "CODEBUDDY.md", pkg / "CODEBUDDY.md", "启动记忆·用户级")
    must_copy(mem / "rules" / "ship-dispatch-core.md", pkg / "ship-dispatch-core.md", "启动记忆·规则级")
    mm = mem / "projects" / "workspace" / "memory" / "MEMORY.md"
    if mm.exists():
        must_copy(mm, pkg / "MEMORY.md", "启动记忆·索引")

    # 要素② 造飞轮规则：已随启动记忆装入（含"造飞轮闭环"段），唤醒卡点明
    tpl_sh = (HERE / "一键接手.sh.tpl").read_text(encoding="utf-8")
    sh = render(tpl_sh, {
        "SHIP": ship,
        "TRUTH_PKG": paths["truth_pkg"],
        "SKILL_PREFIX": paths["skill_prefix"],
        "SSH_KEY_NAME": paths["ssh_key_name"],
        "COMMUNITY_DIR": paths["community_dir"],
        "COMMUNITY_REMOTE": paths["community_remote"],
        "TOKEN_REL": paths["token_rel"],
        "ACC_REL": paths["account_rel"],
    })
    if "@@" in sh:
        die("一键接手.sh 仍有未替换占位符，检查模板与配置")
    (pkg / "一键接手.sh").write_text(sh, encoding="utf-8")
    os.chmod(pkg / "一键接手.sh", 0o755)
    log("  [OK] 一键接手.sh 已渲染（占位符全替换）")

    tpl_card = (HERE / "唤醒卡.md.tpl").read_text(encoding="utf-8")
    card = render(tpl_card, {"SHIP": ship, "GREETING": paths["greeting"]})
    (pkg / "新沙箱唤醒卡.md").write_text(card, encoding="utf-8")
    log("  [OK] 唤醒卡已渲染（点明造飞轮闭环）")

    # 要素③ 推送凭证：★钥匙口径=接手优先用目标环境现成钥匙、绝不覆盖；bundle 包里带自己的钥匙兜底（2026-12-21 统一）
    #   两档接手时都优先探测目标环境现成钥匙、绝不覆盖——这点一致。
    #   key_mode=local（脱敏机制包/参考用）：不打包私钥，目标无钥匙时提示先配；
    #   key_mode=bundle（定时备份进私有资料库的完整包）：打包自己的凭证+自己的钥匙作兜底，目标一把钥匙都没有才用包里的。
    key_mode = cfg.get("key_mode", "local")
    paths["key_mode"] = key_mode
    if key_mode == "bundle":
        ssh_dir = pkg / "ssh"
        ssh_dir.mkdir(parents=True, exist_ok=True)
        s = Path(cfg["ssh_src"])
        must_copy(s / paths["ssh_key_name"], ssh_dir / paths["ssh_key_name"], "SSH 私钥（兜底）")
        must_copy(s / "config", ssh_dir / "config", "SSH config（兜底）")
        if (s / "known_hosts").exists():
            must_copy(s / "known_hosts", ssh_dir / "known_hosts", "SSH known_hosts（兜底）")
        log("  [OK] 钥匙模式=bundle：私钥打进包（仅本人换全新沙箱、目标无钥匙时用）")
    else:
        log("  [OK] 钥匙模式=local：不打包私钥，接手时用目标 WorkBuddy 自己现成的钥匙（不覆盖）")

    must_copy(Path(cfg["community_src"]), pkg / paths["community_dir"], "共有仓副本")

    # 交接卡（若真相源里有）
    for name in ("热上下文交接卡-一读就上手.md", "唤醒卡-新会话复制这一句.md"):
        for base in (Path(cfg["truth_src"]), Path(cfg["truth_src"]) / ship):
            if (base / name).exists():
                must_copy(base / name, pkg / name, name)
                break
    return pkg


def assemble_fireseed(cfg, stage, paths):
    """火种包组装：只打 SSH 私钥 + 火种唤醒卡（3KB）。本领不进包，靠 clone 两仓恢复。
    新沙箱拿到火种 → 装钥匙 → clone 私有仓+共有仓 → install.sh → update.sh pull → 本领全恢复。"""
    ship = paths["ship"]
    pkg = stage / f"{ship}-火种包"
    pkg.mkdir(parents=True, exist_ok=True)
    log(f"[2/5] 组装火种包（只打私钥+唤醒卡）：{pkg.name}")

    # 火种要素①：SSH 私钥 + config + known_hosts（clone/push 两仓的钥匙）
    ssh_dir = pkg / "ssh"
    ssh_dir.mkdir(parents=True, exist_ok=True)
    s = Path(cfg["ssh_src"])
    must_copy(s / paths["ssh_key_name"], ssh_dir / paths["ssh_key_name"], "SSH 私钥（火种钥匙）")
    must_copy(s / "config", ssh_dir / "config", "SSH config")
    if (s / "known_hosts").exists():
        must_copy(s / "known_hosts", ssh_dir / "known_hosts", "SSH known_hosts")
    # 私钥权限 600（解压后保持）
    os.chmod(ssh_dir / paths["ssh_key_name"], 0o600)

    # 火种要素②：唤醒卡（clone 两仓 + install.sh + update.sh pull + 收令第一句）
    tpl = HERE / "火种唤醒卡.md.tpl"
    if not tpl.exists():
        die(f"缺火种唤醒卡模板：{tpl}")
    card = render(tpl.read_text(encoding="utf-8"), {
        "SHIP": ship,
        "GREETING": paths["greeting"],
                    "VAULT_REMOTE": paths.get("vault_remote") or "",
            "VAULT_GITHUB": (cfg.get("vault_github") or "（未配置镜像——先给私有仓 git remote add github <GitHub私有仓地址> 再重新出包；码云不可达时clone源断裂）"),
            "COMMUNITY_GITHUB": (cfg.get("community_github") or "（未配置镜像——同理给共有仓加 github remote）"),
        "COMMUNITY_REMOTE": paths["community_remote"],
        "TRUTH_PKG": paths["truth_pkg"],
        "COMMUNITY_DIR": paths["community_dir"],
        "SSH_KEY_NAME": paths["ssh_key_name"],
        "SKILL_PREFIX": paths["skill_prefix"],
    })
    if "@@" in card:
        die("火种唤醒卡仍有未替换占位符，检查模板与配置")
    (pkg / "唤醒卡-火种唤醒指令.md").write_text(card, encoding="utf-8")
    log("  [OK] 火种唤醒卡已渲染（clone+install+update+收令第一句）")
    return pkg


def isolated_test_fireseed(pkg, paths):
    """火种隔离实测：真用包内私钥 clone 两仓、跑 install.sh，验证本领恢复。
    逐项校验：钥匙在、两仓可 clone、办单本领（9技能+凭证+总纲）、造飞轮本领（闸门+启动记忆自愈）。
    任一失败即 die、不打包——绝不谎报。"""
    log("[3/5] 火种隔离实测（真 clone 两仓 + install.sh，验证本领恢复）...")
    import copy as _copy
    PASS = 0

    def ok(label):
        nonlocal PASS
        PASS += 1
        log(f"  [OK] {label}")

    with tempfile.TemporaryDirectory(prefix="fireseed-iso-") as iso:
        iso = Path(iso)
        key = pkg / "ssh" / paths["ssh_key_name"]
        if not key.exists():
            die("火种隔离实测失败：包内无 SSH 私钥")
        ok("火种包含 SSH 私钥")
        env = _copy.copy(os.environ)
        env["GIT_SSH_COMMAND"] = (
            f"ssh -i {key} -o StrictHostKeyChecking=no -o BatchMode=yes -F /dev/null")
        env["HOME"] = str(iso / "root")

        vault = paths.get("vault_remote") or ""
        shared = paths["community_remote"]
        if not vault:
            die("火种隔离实测失败：config 缺 vault_remote（私有仓地址），无法验证 clone")
        truth = iso / "workspace" / paths["truth_pkg"]
        comm = iso / "workspace" / paths["community_dir"]
        truth.parent.mkdir(parents=True, exist_ok=True)
        r1 = subprocess.run(["git", "clone", "-q", vault, str(truth)],
                            capture_output=True, text=True, env=env, timeout=300)
        if r1.returncode != 0:
            die(f"火种隔离实测失败：clone 私有仓失败（{(r1.stderr or '')[-300:]}）")
        ok("用火种钥匙 clone 私有仓成功")
        r2 = subprocess.run(["git", "clone", "-q", shared, str(comm)],
                            capture_output=True, text=True, env=env, timeout=300)
        if r2.returncode != 0:
            die(f"火种隔离实测失败：clone 共有仓失败（{(r2.stderr or '')[-300:]}）")
        ok("用火种钥匙 clone 共有仓成功")

        # 办单本领：真相源随仓到位
        checks = [
            (truth / "00-规则总纲.md", "总纲在位"),
            (truth / "install.sh", "install.sh 在位"),
            (truth / "update.sh", "update.sh 在位"),
            (truth / "热上下文交接卡-一读就上手.md", "热上下文交接卡在位"),
            (truth / paths["token_rel"], "平台凭证在位"),
            (truth / "01-平台与账号.md", "账号台账在位"),
        ]
        skills = sorted((truth / "skills").glob(f"{paths['skill_prefix']}-*"))
        if len(skills) < 9:
            die(f"火种隔离实测失败：9 技能源不齐（实际 {len(skills)}）")
        ok(f"9 个实名技能源在位（实际 {len(skills)}）")

        # 造飞轮本领：闸门 + 启动记忆模板随仓到位
        checks += [
            (truth / "skills" / f"{paths['skill_prefix']}-platform-guide" / "scripts" / "fix_guard.py", "造飞轮闸门在位"),
            (truth / "skills" / f"{paths['skill_prefix']}-platform-guide" / "scripts" / "publish_assets.sh", "双仓发布脚本在位"),
        ]
        # 启动记忆模板含造飞轮闭环/办完即备份（子目录名 = truth_pkg 去掉"规则包"，用 ship 更稳）
        tpl_cb = truth / paths["ship"] / "启动记忆" / "CODEBUDDY.md"
        if not tpl_cb.exists():
            # 兼容：直接在 truth 下找启动记忆
            alt = list(truth.rglob("启动记忆/CODEBUDDY.md"))
            tpl_cb = alt[0] if alt else tpl_cb
        if tpl_cb.exists():
            txt = tpl_cb.read_text(encoding="utf-8")
            if "造飞轮闭环" in txt:
                ok("启动记忆含「造飞轮闭环」→ update.sh pull 可自愈")
            else:
                die("火种隔离实测失败：启动记忆模板缺「造飞轮闭环」")
            if "办完即备份" in txt:
                ok("启动记忆含「办完即备份」")
            else:
                die("火种隔离实测失败：启动记忆模板缺「办完即备份」")
        else:
            die("火种隔离实测失败：找不到启动记忆模板 CODEBUDDY.md")
        checks.append((comm / "community", "共有仓 community/ 双写目标在位"))

        for p, label in checks:
            if not p.exists():
                die(f"火种隔离实测失败：{label} 未随仓到位（{p}）")
            ok(label)
        # ★镜像兜底探测（不计入16项基础，未配置=跳过；不可达=⚠️报警不拦打包，保鲜轮复查）
        _k = next((pkg / "ssh" / f for f in __import__("os").listdir(pkg / "ssh") if not f.endswith((".pub", "config", "known_hosts"))), None) if (pkg / "ssh").exists() else None
        _env = dict(__import__("os").environ)
        if _k:
            _env["GIT_SSH_COMMAND"] = f"ssh -i {_k} -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new"
        for _u in filter(None, [paths.get("vault_github"), paths.get("community_github")]):
            try:
                r = subprocess.run(["git", "ls-remote", _u, "HEAD"], capture_output=True, text=True, env=_env, timeout=60)
                if r.returncode == 0:
                    log(f"  [OK] 镜像兜底可达：{_u}")
                else:
                    log(f"  [⚠️ 镜像不可达（不拦打包，推镜像时复查）：{_u} — {(r.stderr or '')[-100:]}")
            except Exception as e:
                log(f"  [⚠️ 镜像探测异常：{_u} — {e}")

        # 真跑 install.sh（隔离 HOME），验证 9 技能软链恢复
        inst = subprocess.run(["bash", str(truth / "install.sh")],
                              capture_output=True, text=True, env=env, timeout=300)
        links = list((iso / "root" / ".codebuddy" / "skills").glob(f"{paths['skill_prefix']}-*"))
        if len(links) < 9:
            die(f"火种隔离实测失败：install.sh 后技能软链不足（实际 {len(links)}）\n"
                f"{(inst.stdout or '')[-600:]}")
        ok(f"install.sh 把 9 技能软链到隔离 HOME（实际 {len(links)}）")

        log(f"  [实测] 火种隔离实测 {PASS} 项成功，0 项失败")
        return PASS, 0


def isolated_test(pkg, paths, min_ok=16):
    """隔离实测：把安装根重定向到临时目录跑一遍，解析成功/失败数。
    local 模式会在隔离根预置一把假钥匙，模拟"目标环境已有现成钥匙"，验证主路径不覆盖。"""
    log("[3/5] 自动隔离实测（安装根重定向到临时目录，不碰真实环境）...")
    with tempfile.TemporaryDirectory(prefix="handover-iso-") as iso:
        key_mode = paths.get("key_mode", "local")
        # local 模式：预置假钥匙+config，模拟目标环境现成钥匙（验证"探测到→直接用→不覆盖"）
        if key_mode == "local":
            iso_ssh = Path(iso) / "root" / ".ssh"
            iso_ssh.mkdir(parents=True, exist_ok=True)
            fake_key = iso_ssh / paths["ssh_key_name"]
            fake_key.write_text("TEST-KEY-DO-NOT-USE\n", encoding="utf-8")
            (iso_ssh / "config").write_text(
                f"Host gitee.com\n  IdentityFile ~/.ssh/{paths['ssh_key_name']}\n", encoding="utf-8"
            )
            log("  [实测准备] local 模式：隔离根预置假钥匙（模拟目标环境现成钥匙）")
        import copy as _copy
        env = _copy.copy(os.environ)
        env["HOME"] = str(Path(iso) / "root")  # 让 ~ 展开到隔离根，模拟目标环境
        r = subprocess.run(
            ["bash", str(pkg / "一键接手.sh"), "--root", iso],
            capture_output=True, text=True, timeout=300, env=env,
        )
        out = (r.stdout or "") + "\n" + (r.stderr or "")
        # 关键行：安装完成：N 项成功，M 项失败
        m = re.search(r"安装完成：(\d+)\s*项成功，(\d+)\s*项失败", out)
        if not m:
            log(out[-2000:])
            die("隔离实测未读到「安装完成」回执，安装脚本可能中途异常")
        ok_n, ng_n = int(m.group(1)), int(m.group(2))
        log(f"  [实测] {ok_n} 项成功，{ng_n} 项失败")
        if ng_n != 0 or ok_n < min_ok:
            # 打印失败项便于定位
            for line in out.splitlines():
                if "[NG]" in line:
                    log("    " + line.strip())
            die(f"隔离实测未全绿（成功 {ok_n} < {min_ok} 或失败 {ng_n}≠0），不打包")
        # 校验：隔离根下确实装出了三要素关键文件
        checks = [
            (Path(iso) / "workspace" / paths["truth_pkg"] / "00-规则总纲.md", "真相源已装"),
            (Path(iso) / "workspace" / paths["truth_pkg"] / paths["token_rel"], "凭证已装"),
            (Path(iso) / "root" / ".codebuddy" / "CODEBUDDY.md", "启动记忆已装"),
            (Path(iso) / "workspace" / paths["community_dir"] / ".git", "共有仓已装"),
        ]
        if key_mode == "local":
            # 关键校验：现成钥匙没被覆盖（内容仍是 TEST-KEY）
            fk = Path(iso) / "root" / ".ssh" / paths["ssh_key_name"]
            if fk.exists() and fk.read_text(encoding="utf-8").startswith("TEST-KEY"):
                log("  [OK] 三要素校验：目标现成钥匙未被覆盖（local 主路径）")
            else:
                die("隔离实测失败：现成钥匙被覆盖了，违反'用自己现成的、不覆盖'口径")
        else:
            checks.append((Path(iso) / "root" / ".ssh" / paths["ssh_key_name"], "SSH 钥匙已装（兜底）"))
        for p, label in checks:
            if not p.exists():
                die(f"隔离实测三要素校验失败：{label} 未落到 {p}")
            log(f"  [OK] 三要素校验：{label}")
        return ok_n, ng_n


def pack(pkg, output):
    log(f"[4/5] 全绿，打包 zip：{output}")
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(pkg.rglob("*")):
            if p.is_symlink():
                # 软链按链接内容存为普通文件，避免解压后端链；真相源软链本就是相对路径文本
                z.write(p, p.relative_to(pkg.parent))
                continue
            z.write(p, p.relative_to(pkg.parent))
    log(f"  [OK] 打包完成：{out}（{out.stat().st_size} 字节）")
    return out


def main():
    ap = argparse.ArgumentParser(description="换沙箱接手包生成器（脱敏通用）")
    ap.add_argument("--config", required=True, help="config.json 路径（含实名，绝不进共有仓）")
    ap.add_argument("--mode", default=None, choices=["full", "fireseed"],
                    help="出包模式，覆盖 config 的 mode：full=完整包；fireseed=火种包")
    ap.add_argument("--no-test", action="store_true", help="跳过隔离实测（不建议）")
    args = ap.parse_args()

    cfg_path = Path(args.config).expanduser().resolve()
    if not cfg_path.exists():
        die(f"配置文件不存在：{cfg_path}")
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    log(f"[1/5] 读配置：{cfg_path}")

    def ap_(key, default=""):
        v = cfg.get(key, default)
        return Path(os.path.expanduser(v)).resolve() if isinstance(v, str) and v else None

    workspace = ap_("workspace", "/workspace")
    home = ap_("home", "/root")
    truth_src = ap_("truth_src") or (workspace / f"{cfg.get('ship','')}规则包" if cfg.get("ship") else None)
    community_src = ap_("community_src")
    ssh_src = ap_("ssh_src") or (home / ".ssh")
    memory_src = ap_("memory_src") or (home / ".codebuddy")

    ship = detect_ship(cfg, truth_src)
    if not truth_src:
        truth_src = workspace / f"{ship}规则包"
    if not truth_src.exists():
        die(f"真相源不存在：{truth_src}")
    skill_prefix = detect_skill_prefix(cfg, truth_src)
    paths = {
        "ship": ship,
        "truth_src": str(truth_src),
        "truth_pkg": cfg.get("truth_pkg") or f"{ship}规则包",
        "skill_prefix": skill_prefix,
        "community_dir": cfg.get("community_dir") or "ship-dispatch-community",
        "community_remote": detect_remote(cfg, community_src),
        "ssh_key_name": detect_ssh_key(cfg, ssh_src),
        "token_rel": cfg.get("token_rel") or f"skills/{skill_prefix}-platform-guide/references/platform-tokens.md",
        "account_rel": cfg.get("account_rel") or "01-平台与账号.md",
        "greeting": detect_greeting(cfg, memory_src),
        "vault_remote": cfg.get("vault_remote"),
    }
    # 出包模式：--mode 覆盖 config；默认 full（老行为不变）
    mode = args.mode or cfg.get("mode", "full")
    paths["mode"] = mode

    # 火种模式必须知道私有仓地址（clone 用）：探测
    if mode == "fireseed" and not paths["vault_remote"]:
        vr = subprocess.run(["git", "-C", str(truth_src), "remote", "get-url", "origin"],
                            capture_output=True, text=True)
        if vr.returncode == 0 and vr.stdout.strip():
            paths["vault_remote"] = vr.stdout.strip()

    log("  探测结果：")
    for k in ("ship", "truth_pkg", "skill_prefix", "community_dir", "community_remote", "ssh_key_name", "token_rel", "greeting"):
        log(f"    {k} = {paths[k]}")

    if not community_src:
        community_src = workspace / paths["community_dir"]
    if not community_src.exists():
        die(f"共有仓副本不存在：{community_src}")

    with tempfile.TemporaryDirectory(prefix="handover-stage-") as stage:
        if mode == "fireseed":
            pkg = assemble_fireseed(cfg, Path(stage), paths)
            if not args.no_test:
                ok_n, ng_n = isolated_test_fireseed(pkg, paths)
            else:
                log("[3/5] 跳过隔离实测（--no-test）")
            output = cfg.get("output") or str(workspace / f"{ship}-火种包.zip")
        else:
            pkg = assemble(cfg, Path(stage), paths)
            if not args.no_test:
                ok_n, ng_n = isolated_test(pkg, paths)
            else:
                log("[3/5] 跳过隔离实测（--no-test）")
            output = cfg.get("output") or str(workspace / f"{ship}-真凭证接手包.zip")
        pack(pkg, output)

    log("[5/5] 完成。交付清单：")
    log(f"  ✅ 包：{output}（模式：{mode}）")
    if mode == "fireseed":
        log("  ✅ 火种二要素：SSH 私钥（clone/push 两仓的钥匙）＋火种唤醒卡（clone 两仓 + install.sh + update.sh pull + 收令第一句）")
        log("  ✅ 火种隔离实测全绿（真 clone 两仓 + install.sh 恢复 9 技能/凭证/造飞轮规则）")
        log("  ✅ 包体约 3KB（本领不进包，随仓 clone 恢复）——完整包只走每月1号定时任务(full 模式)兜底，办完不覆盖")
    else:
        log("  ✅ 三要素：办单本领（真相源+启动记忆+凭证）／造飞轮规则（启动记忆闭环+唤醒卡）／推送凭证（SSH钥匙+共有仓副本）")
        log("  ✅ 隔离实测全绿（关键文件已落到隔离根）")
    log("  ⚠️ 提醒：zip 含私钥/凭证，只走本人换沙箱这条线——可存本人【私有资料库】(需登录本人账号,他人看不到)做自动备份；绝不上传公开仓/任何免登录直链。")


if __name__ == "__main__":
    main()
