#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
一键生成接手包配置（脱敏通用）——电脑小白专用，零手填。

用法（伙伴只需发一句给自己的 WorkBuddy，由助手执行）：
  python3 community/tools/handover-generator/auto_config.py

它自己扫描环境：
  · 真相源：/workspace 下含「船名子目录/00-规则总纲.md」的规则包目录
  · 船名：该子目录名
  · 技能前缀：skills/*-platform-guide 推断
  · 共有仓副本：/workspace 下 remote 指向共有仓的 git 仓
  · SSH 私钥：~/.ssh/config 的 IdentityFile 或候选私钥
  · 启动记忆：~/.codebuddy
  · 问候语：从 CODEBUDDY.md 抽「收到，XX船长，我这就办。」
生成 config.json（含实名，只留本地，绝不进公开仓），随后可直接串接 gen_handover.py。

参数：
  --workspace PATH   工作区根（默认 /workspace）
  --home PATH        用户主目录（默认 /root）
  --out PATH         配置输出路径（默认 <workspace>/_handover_config_auto.json）
  --key-mode local|bundle   钥匙模式（默认 local：接手优先用现成钥匙、包内不带私钥；bundle：带自己的凭证+钥匙兜底，供定时备份进私有资料库的完整包用）
  --mode full|fireseed  出包模式（默认 full=完整包三要素全打进包；fireseed=火种包，只打 SSH 私钥+唤醒卡，clone 两仓恢复本领，3KB）
  --build            生成配置后立刻调生成器打包（全自动一条龙）
  --zip PATH         打包输出 zip 路径（配合 --build）

退出码：0=成功；1=探测失败（打印缺什么，方便助手提示用户）。
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys
from pathlib import Path


def log(msg):
    print(msg, flush=True)


def die(msg):
    print(f"[FATAL] {msg}", file=sys.stderr, flush=True)
    sys.exit(1)


def find_truth(workspace):
    """找真相源：/workspace 下含 <子目录>/00-规则总纲.md 的目录。
    ★只读 git 仓（有 .git）——解压的 zip 快照不是真相源（2026-12-21 硬规矩），
    避免误把快照当真相源导致出包落后远端、缺 remote。多个 git 仓时排除共有仓。"""
    ws = Path(workspace)
    candidates = []  # (is_git, d, ship)
    for d in sorted(ws.iterdir()):
        if not d.is_dir() or d.name.startswith("."):
            continue
        ship = None
        # 船名子目录布局：d/<ship>/00-规则总纲.md
        for sub in d.iterdir():
            if sub.is_dir() and (sub / "00-规则总纲.md").exists():
                ship = sub.name
                break
        if ship is None and (d / "00-规则总纲.md").exists():
            ship = d.name
        if ship is None:
            continue
        # 排除共有仓（含 community/ 且 remote 指向 community/shared）
        is_git = (d / ".git").exists()
        r = subprocess.run(["git", "-C", str(d), "remote", "get-url", "origin"],
                           capture_output=True, text=True) if is_git else None
        remote = r.stdout.strip() if r and r.returncode == 0 else ""
        if "community" in remote or "shared" in remote:
            continue
        candidates.append((is_git, d, ship))
    if not candidates:
        return None, None
    # git 仓优先；同类中按名字（真仓名会排在快照前，但快照无 git 已被降权）
    candidates.sort(key=lambda t: (not t[0], t[1].name))
    is_git, d, ship = candidates[0]
    if not is_git:
        log("  [提醒] 未找到含 .git 的真相源仓，仅找到解压快照——按硬规矩快照非真相源，请先 clone 真仓")
    return d, (ship if is_git else None)


def find_skill_prefix(truth):
    hits = sorted(glob.glob(str(truth / "skills" / "*-platform-guide")))
    if not hits:
        hits = sorted(glob.glob(str(truth / "*" / "skills" / "*-platform-guide")))
    if hits:
        return Path(hits[0]).name[: -len("-platform-guide")]
    return None


def find_community(workspace):
    """找共有仓副本：/workspace 下 remote 含 community 的 git 仓。"""
    ws = Path(workspace)
    for d in sorted(ws.iterdir()):
        if (d / ".git").exists():
            r = subprocess.run(["git", "-C", str(d), "remote", "get-url", "origin"],
                               capture_output=True, text=True)
            url = r.stdout.strip()
            if r.returncode == 0 and ("community" in url or "shared" in url):
                return d, url
    return None, None


def find_ssh_key(home):
    ssh = Path(home) / ".ssh"
    conf = ssh / "config"
    if conf.exists():
        m = re.search(r"IdentityFile\s+(\S+)", conf.read_text(encoding="utf-8", errors="ignore"))
        if m:
            return ssh, Path(os.path.expanduser(m.group(1))).name
    if ssh.exists():
        cands = [p.name for p in ssh.iterdir()
                 if p.is_file() and not p.name.endswith(".pub")
                 and p.name not in ("config", "known_hosts", "known_hosts.old", "authorized_keys")]
        if cands:
            return ssh, sorted(cands)[0]
    return ssh, None


def find_greeting(memory_src):
    cb = Path(memory_src) / "CODEBUDDY.md"
    if cb.exists():
        m = re.search(r"收到，[^，。]+船长，我这就办。", cb.read_text(encoding="utf-8", errors="ignore"))
        if m:
            return m.group(0)
    return "收到，船长，我这就办。"


def main():
    ap = argparse.ArgumentParser(description="一键探测生成接手包配置（小白零手填）")
    ap.add_argument("--workspace", default="/workspace")
    ap.add_argument("--home", default="/root")
    ap.add_argument("--out", default=None)
    ap.add_argument("--key-mode", default="local", choices=["local", "bundle"])
    ap.add_argument("--mode", default="full", choices=["full", "fireseed"],
                    help="出包模式：full=完整包（默认，老行为不动）；fireseed=火种包（只打私钥+唤醒卡，clone 两仓恢复本领）")
    ap.add_argument("--build", action="store_true", help="生成配置后立刻打包")
    ap.add_argument("--zip", default=None, help="配合 --build 的 zip 输出路径")
    args = ap.parse_args()

    log("[1/4] 扫描本机环境...")

    truth, ship = find_truth(args.workspace)
    if not truth:
        die("找不到真相源：/workspace 下应有一个规则包目录，内含「船名子目录/00-规则总纲.md」。请确认已 clone 本船私有仓。")
    ship = ship or truth.name
    log(f"  [OK] 真相源 = {truth}")
    log(f"  [OK] 船名 = {ship}")

    prefix = find_skill_prefix(truth) or ship
    log(f"  [OK] 技能前缀 = {prefix}")

    community, remote = find_community(args.workspace)
    if not community:
        die("找不到共有仓副本：/workspace 下应有一个 remote 指向共有仓的 git 仓。请确认已 pull 共有仓。")
    log(f"  [OK] 共有仓 = {community}")
    log(f"  [OK] remote = {remote}")

    ssh, key = find_ssh_key(args.home)
    log(f"  [OK] SSH 钥匙目录 = {ssh}")
    log(f"  [OK] 私钥 = {key or '(未探测到，local 模式可用目标环境现成的)'}")

    memory = Path(args.home) / ".codebuddy"
    greeting = find_greeting(memory)
    log(f"  [OK] 启动记忆 = {memory}")
    log(f"  [OK] 问候语 = {greeting}")

    out = Path(args.out) if args.out else Path(args.workspace) / "_handover_config_auto.json"
    cfg = {
        "ship": ship,
        "truth_pkg": truth.name,
        "skill_prefix": prefix,
        "community_dir": community.name,
        "community_remote": remote,
        "ssh_key_name": key or f"{prefix}_ed25519",
        "key_mode": args.key_mode,
        "mode": args.mode,
        "vault_remote": None,  # 火种模式用：本船私有仓 remote（下面探测）
        "token_rel": f"skills/{prefix}-platform-guide/references/platform-tokens.md",
        "account_rel": "01-平台与账号.md",
        "greeting": greeting,
        "workspace": args.workspace,
        "home": args.home,
        "truth_src": str(truth),
        "community_src": str(community),
        "ssh_src": str(ssh),
        "memory_src": str(memory),
        "output": args.zip or str(Path(args.workspace) / (
            f"{ship}-火种包.zip" if args.mode == "fireseed" else f"{ship}-换沙箱包-完整版.zip")),
    }
    if args.mode == "fireseed":
        # 火种包需要私有仓 remote（clone 用）：从真相源仓 remote 探测
        tr = subprocess.run(["git", "-C", str(truth), "remote", "get-url", "origin"],
                            capture_output=True, text=True)
        if tr.returncode == 0 and tr.stdout.strip():
            cfg["vault_remote"] = tr.stdout.strip()
        # ★GitHub 镜像兜底探测（2026-12-22 用户定：防码云封号/意外无法拉；配置了 remote github 即随卡写入并实测）
        for name, repo in (("vault_github", truth), ("community_github", community)):
            gr = subprocess.run(["git", "-C", str(repo), "remote", "get-url", "github"],
                                capture_output=True, text=True)
            cfg[name] = gr.stdout.strip() if gr.returncode == 0 and gr.stdout.strip() else None
        if cfg.get("vault_github") or cfg.get("community_github"):
            log(f"  [OK] 镜像兜底 = vault:{cfg.get('vault_github') or '未配置'} community:{cfg.get('community_github') or '未配置'}")
        else:
            log("  [⚠️ 未配置 GitHub 镜像 remote（gh被封/无法拉时无兜底）——按 README「镜像兜底」节补：git remote add github <地址>")
        log(f"  [OK] 火种模式·私有仓 remote = {cfg['vault_remote']}")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"[2/4] 配置已生成：{out}")
    log("  ⚠️ 该配置含实名/路径，只留本地，绝不进公开仓。")

    if not args.build:
        log("[3/4] 未加 --build，跳过打包。")
        log(f"[4/4] 完成。下一步：python3 gen_handover.py --config {out}")
        return

    log("[3/4] 串接生成器，全自动打包（含隔离实测）...")
    gen = Path(__file__).with_name("gen_handover.py")
    cmd = [sys.executable, str(gen), "--config", str(out), "--mode", args.mode]
    r = subprocess.run(cmd, text=True)
    if r.returncode != 0:
        die("生成器打包失败，见上方日志。")
    log("[4/4] 完成：配置 + 打包 + 隔离实测全自动跑通。")


if __name__ == "__main__":
    main()
