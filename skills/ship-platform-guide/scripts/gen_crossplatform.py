#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
跨平台包生成器：从实名规则包一键生成跨平台通用包（2026-12-16 用户
"跨平台包要求脚本运行、一键同步，不是手动补位"后立）。

跨平台包 = 脱敏包主体（规则逐字 + 实体占位，复用 gen_desens 的脱敏逻辑）
          + 5 个注入脚本头部的【跨平台提醒】注释（JS 用 /* */，Python 用 #）
          + 3 个平台专属配置文件（真源 assets/platform-migration/：
            apply_platform.py / 平台配置表.json / 跨平台适配指南.md）

设计：规则条款不在本包手改，全部继承实名包真相源；本包只维护"跨平台特有层"
（提醒头文案、3 个配置文件），这些也已固化为真相源 assets/platform-migration/。
改任何规则后跑 sync_rules.sh：脱敏包重生成 → 跨平台包随即重生成，全程一键、不手动补位。

用法：
  python3 gen_crossplatform.py [--out DIR]     # 默认生成到 /workspace/船舶办单技能跨平台通用包
  python3 gen_crossplatform.py --out /tmp/cp_test   # 试生成验证
"""
import os, sys, shutil, argparse

# 复用同目录 gen_desens.py 的脱敏逻辑（单一真源，避免两套脱敏规则漂移）
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_desens as G

TRUTH = G.TRUTH
DEFAULT_OUT = "/workspace/船舶办单技能跨平台通用包"
CROSS_ASSETS = os.path.join(TRUTH, "assets", "platform-migration")
DESENS_ASSETS = os.path.join(TRUTH, "assets", "desens")

NOTE_JS = "/* 【跨平台提醒】本脚本字段/按钮id按原平台写死，换到不同软件不能直接跑；请按《跨平台适配指南.md》第六步对照新平台重写。办单规矩见规则总纲，照用不变。 */"
NOTE_PY = "# 【跨平台提醒】本脚本港口/岗位写法按原平台约定，换平台按新平台字段改写；43 项判定口径（通用27+散货船增项16）照用。"

# 需加提醒头的注入脚本（相对包根，ship-* 命名）。JS 插首行，PY 插 coding 行之后。
REMIND = {
    "skills/ship-voyage-plan/scripts/oneshot_fill.js": "js",
    "skills/ship-voyage-plan/scripts/oneshot_hczl.js": "js",
    "skills/ship-pre-voyage-meeting/scripts/hyjl_fast.js": "js",
    "skills/ship-pre-departure-selfcheck/scripts/oneshot_selfcheck.js": "js",
    "skills/ship-pre-departure-selfcheck/scripts/make_scfg.py": "py",
}
MARK = "【跨平台提醒】"


def add_note(path, kind):
    """幂等加提醒头：已有标记则跳过，不重复叠加。"""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if MARK in text:
        return False
    if kind == "js":
        text = NOTE_JS + "\n" + text
    else:
        lines = text.splitlines(keepends=True)
        # 插在 # -*- coding -*- 之后（若存在），否则插首行
        ins = 0
        for i, ln in enumerate(lines[:4]):
            if "coding" in ln and ln.lstrip().startswith("#"):
                ins = i + 1
                break
        lines.insert(ins, NOTE_PY + "\n")
        text = "".join(lines)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return True


def generate(out):
    if os.path.abspath(out) == os.path.abspath(TRUTH):
        print("拒绝：输出目录不能是真相源本身")
        return 1
    # 增量同步（GF-96）：原地覆盖＋精确清理，不整目录 rmtree，
    # 避免 update.sh pull 每次重生成触发桌面端批量删除拦截弹窗。
    os.makedirs(out, exist_ok=True)
    expected = set()

    # 1) 主体：逐文件复制实名包并脱敏（规则逐字保留，只占位敏感实体）
    generated = 0
    exclude = set(G.EXCLUDE_FILES) | {
        "skills/ship-platform-guide/scripts/gen_crossplatform.py",
    }
    for dp, dns, fns in os.walk(TRUTH):
        # 排除：缓存/仓库元数据/备份目录/**嵌套历史副本「{{船名}}规则包」**（早期误打包留下的重复真相源，
        # 带进来会让跨平台包体积翻倍且内容陈旧；gen_desens.py 已排除，此处同步，2026-12-17 修）
        dns[:] = [d for d in dns if d not in ("__pycache__", ".git", "_backup_before_apply",
                                            "{{船名}}规则包", "handover_shell")]
        for fn in fns:
            src = os.path.join(dp, fn)
            rel = os.path.relpath(src, TRUTH)
            if rel in exclude:
                continue
            dst = os.path.join(out, G.map_path(rel))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            expected.add(os.path.relpath(dst, out))
            try:
                t = open(src, encoding="utf-8").read()
            except Exception:
                shutil.copy2(src, dst); generated += 1; continue
            open(dst, "w", encoding="utf-8").write(G.desensitize(t))
            generated += 1

    # 2) 带入脱敏包专属的机制文件（船况配置表/apply_config/README + agents）
    for f in ["船况配置表.json", "apply_config.py", "README.md"]:
        src = os.path.join(DESENS_ASSETS, f)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(out, f))
            expected.add(f)
    agents_assets = os.path.join(DESENS_ASSETS, "agents")
    if os.path.isdir(agents_assets):
        for dp, dns, fns in os.walk(agents_assets):
            for fn in fns:
                rel = os.path.relpath(os.path.join(dp, fn), agents_assets)
                dst = os.path.join(out, "skills", rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(os.path.join(dp, fn), dst)
                expected.add(os.path.relpath(dst, out))

    # 3) 带入跨平台专属配置文件（真源 assets/platform-migration/）
    carried = []
    for f in ["apply_platform.py", "平台配置表.json", "跨平台适配指南.md"]:
        src = os.path.join(CROSS_ASSETS, f)
        if not os.path.exists(src):
            print(f"❌ 跨平台真源缺失：{src}")
            return 2
        shutil.copy2(src, os.path.join(out, f))
        expected.add(f)
        carried.append(f)

    # 4) 给注入脚本加【跨平台提醒】头
    noted = []
    for rel, kind in REMIND.items():
        p = os.path.join(out, rel)
        if os.path.exists(p) and add_note(p, kind):
            noted.append(rel)

    removed = G.prune_extra(out, expected)
    print(f"生成 {generated} 个文件（脱敏主体）；带入跨平台专属 {len(carried)} 个：{', '.join(carried)}")
    print(f"注入脚本加跨平台提醒头 {len(noted)} 个；清理多余 {removed} 个：{', '.join(noted)}")

    # 5) 泄露扫描
    leaks = G.scan_leak(out)
    if leaks:
        print(f"❌ 泄露扫描发现 {len(leaks)} 处残留真实实体，拒绝交付：")
        for p, term, line in leaks[:30]:
            print(f"   {p}: 「{term}」 行：{line}")
        return 3
    print("✅ 泄露扫描通过；跨平台包已从真相源一键生成（规则随实名包同步，无需手动补位）。")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=DEFAULT_OUT)
    a = ap.parse_args()
    sys.exit(generate(a.out))
