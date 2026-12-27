#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""周度仓库巡检一键校验器（飞轮复用资产）。

把每周重复执行的凭证核对、全量语法检查、机器闸在位、双写一致性、核心闸门自检
收敛为一条命令，输出可直接粘进周报的结论表。只读，不修改任何仓库文件，
不输出 SSH 私钥或令牌内容（只报存在与权限布尔值）。

用法：
    python3 gitee_audit_check.py [--vault PATH] [--public PATH]
    python3 gitee_audit_check.py --json      # 机器可读输出，便于存档比对

退出码：0=全部 P0 通过；1=存在 P0 阻断项；2=环境/参数错误。
"""
import argparse
import ast
import glob
import json
import os
import re
import stat
import subprocess
import sys

TIMEOUT = 120
RESULTS = []


def add(level, name, ok, detail=""):
    RESULTS.append({"level": level, "name": name, "ok": bool(ok), "detail": detail})


def run(cmd, cwd=None):
    try:
        p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, timeout=TIMEOUT)
        return p.returncode, p.stdout
    except Exception as e:
        return 1, str(e)


def git_out(repo, *args):
    rc, out = run(["git", "-C", repo] + list(args))
    return out.strip() if rc == 0 else ""


def detect_repos(vault, public):
    if not vault or not public:
        for c in sorted(glob.glob("/workspace/*/")):
            if not os.path.isdir(os.path.join(c, ".git")):
                continue
            if glob.glob(os.path.join(c, "*", "00-规则总纲.md")):
                vault = vault or c.rstrip("/")
            if os.path.isfile(os.path.join(c, "community", "README.md")):
                url = git_out(c.rstrip("/"), "config", "--get", "remote.origin.url")
                if "ship-dispatch-community" in url:
                    public = public or c.rstrip("/")
    return vault, public


def check_credentials():
    key = os.path.expanduser("~/.ssh/gitee_ed25519")
    cfg = os.path.expanduser("~/.ssh/config")
    has_key = os.path.isfile(key)
    mode_key = stat.S_IMODE(os.stat(key).st_mode) if has_key else 0
    has_cfg = os.path.isfile(cfg)
    mode_cfg = stat.S_IMODE(os.stat(cfg).st_mode) if has_cfg else 0
    ssh_ok = has_key and has_cfg and mode_key == 0o600 and mode_cfg == 0o600
    token_ok = bool(os.environ.get("GITEE_TOKEN")) or os.path.isfile(os.path.expanduser("~/.gitee/token"))
    add("INFO", "火种 SSH 钥匙", ssh_ok,
        "私钥存在=%s 权限=%s；config 存在=%s 权限=%s" %
        (has_key, oct(mode_key) if has_key else "-", has_cfg, oct(mode_cfg) if has_cfg else "-"))
    add("INFO", "API 令牌", token_ok, "环境变量或 ~/.gitee/token 存在=%s（不回显内容）" % token_ok)
    if not ssh_ok:
        add("P0", "凭证门禁", False, "火种 SSH 钥匙未就位或权限非 600，禁止执行拉取")


def check_syntax(repo, label):
    bad = []
    counts = {"sh": 0, "py": 0, "js": 0}
    for root, dirs, files in os.walk(repo):
        dirs[:] = [d for d in dirs if d != ".git"]
        for f in files:
            p = os.path.join(root, f)
            ext = os.path.splitext(f)[1]
            if ext == ".sh":
                counts["sh"] += 1
                rc, out = run(["bash", "-n", p])
                if rc != 0:
                    bad.append(os.path.relpath(p, repo) + ": " + out.strip()[:120])
            elif ext == ".py":
                counts["py"] += 1
                try:
                    ast.parse(open(p, encoding="utf-8").read(), filename=p)
                except Exception as e:
                    bad.append(os.path.relpath(p, repo) + ": " + str(e)[:120])
            elif ext == ".js":
                counts["js"] += 1
                rc, out = run(["node", "--check", p])
                if rc != 0:
                    bad.append(os.path.relpath(p, repo) + ": " + out.strip()[:120])
    add("P0", "%s 全量语法" % label, not bad,
        "sh=%d py=%d js=%d；失败=%d%s" % (counts["sh"], counts["py"], counts["js"], len(bad),
                                        ("｜" + "; ".join(bad[:3])) if bad else ""))


def check_hook(repo, label):
    h = os.path.join(repo, ".git", "hooks", "pre-push")
    ok = os.path.isfile(h) and bool(os.stat(h).st_mode & stat.S_IXUSR)
    add("P0", "%s pre-push 机器闸" % label, ok, "已安装且可执行=%s" % ok)


def check_repo_basics(repo, label):
    branch = git_out(repo, "branch", "--show-current")
    head = git_out(repo, "log", "-1", "--format=%h %ad %s", "--date=short")
    dirty = bool(git_out(repo, "status", "--porcelain"))
    add("INFO", "%s 基线" % label, True, "分支=%s｜HEAD=%s｜工作区干净=%s" % (branch, head[:90], not dirty))


def check_gate(cmd, name, cwd, level="P1", tail=3):
    rc, out = run(cmd, cwd=cwd)
    lines = [x.strip() for x in out.splitlines() if x.strip()]
    detail = "｜".join(lines[-tail:])[:300] if lines else "(无输出)"
    add(level, name, rc == 0, "rc=%d %s" % (rc, detail))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vault")
    ap.add_argument("--public")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    vault, public = detect_repos(a.vault, a.public)
    if not vault or not public:
        print("无法自动探测两仓，请用 --vault / --public 指定", file=sys.stderr)
        return 2

    check_credentials()
    for repo, label in [(vault, "真相源仓"), (public, "共建仓")]:
        check_repo_basics(repo, label)
        check_syntax(repo, label)
        check_hook(repo, label)

    cand = glob.glob(os.path.join(vault, "*", "skills", "*platform-guide", "scripts"))
    s_v = cand[0] if cand else os.path.join(vault, "skills", "ship-platform-guide", "scripts")
    check_gate(["python3", os.path.join(s_v, "dual_write_parity.py"), "--check-core", "--strict"],
               "双写内容级一致性", vault, level="P0", tail=2)
    check_gate(["python3", os.path.join(s_v, "pitfall_index_guard.py")], "坑库索引与两仓同版", vault)
    check_gate(["python3", os.path.join(s_v, "gates_inventory_guard.py")], "闸门盘点", vault)
    check_gate(["python3", os.path.join(s_v, "exec_gate.py"), "--selftest"], "执行中段门禁自检", vault)

    for name, script, mode in [("台账结构", "ledger_guard.sh", []),
                               ("整改落地核验", "fix_guard.py", ["verify"])]:
        p = os.path.join(s_v, script)
        cmd = (["python3", p] if script.endswith(".py") else ["bash", p]) + mode
        rc, out = run(cmd, cwd=vault)
        lines = [x.strip() for x in out.splitlines() if x.strip()]
        add("P1", name, rc == 0, "rc=%d %s" % (rc, "｜".join(lines[-2:])[:240]))

    files = git_out(vault, "ls-files").splitlines()
    n_logs = sum(1 for f in files if "preflight-logs/" in f)
    ci = glob.glob(os.path.join(vault, ".github/workflows/*")) + glob.glob(os.path.join(public, ".github/workflows/*"))
    add("INFO", "仓库规模与 CI", True,
        "真相源已入库文件=%d（其中本机留痕=%d）｜CI 工作流=%d（0 表示仅有本地闸门、无远端 CI）"
        % (len(files), n_logs, len(ci)))

    p0_fail = [r for r in RESULTS if r["level"] == "P0" and not r["ok"]]
    p1_fail = [r for r in RESULTS if r["level"] == "P1" and not r["ok"]]
    if a.json:
        print(json.dumps({"p0_fail": len(p0_fail), "p1_fail": len(p1_fail), "checks": RESULTS},
                         ensure_ascii=False, indent=2))
    else:
        print("=== 周度仓库巡检一键校验 ===")
        for r in RESULTS:
            print("  [%s] %s %s — %s" % (r["level"], "PASS" if r["ok"] else "FAIL", r["name"], r["detail"]))
        print("汇总：P0 阻断 %d 项｜P1 待跟进 %d 项" % (len(p0_fail), len(p1_fail)))
    return 1 if p0_fail else 0


if __name__ == "__main__":
    sys.exit(main())
