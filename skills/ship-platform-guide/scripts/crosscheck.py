#!/usr/bin/env python3
"""
跨文件规则一致性校验（2026-12-17 用户第19条"分层+一致性校验"定）。
设计：真相源分层——总纲管规则/红线/元规矩，各SKILL管操作细则，配置管数值。
     同一条规则会在多处陈述，改一处后必须校验另一处口径没打架，防"规则明明有却执行走样"。
检查项：每条规则给出"各处必须包含的口径子串"(contains) + "任何处不得残留的旧口径"(forbid)。
     任一不满足 exit 1，挂进 sync_rules.sh D 段，口径冲突则打包不放行。
命令：python3 crosscheck.py
"""
import os, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../.."))

# 每条规则：id -> (contains: [(relfile, 子串)...], forbid: [(relfile, 旧子串)...])
# contains 要求指定文件含该子串（口径一致）；forbid 要求指定文件不含旧口径（可能带"覆盖旧..."说明的用更精确的禁用串）
RULES = {
    "耗时红线8/5/3": {
        "contains": [
            ("00-规则总纲.md", "计划 480s／自查 300s／会议 180s"),
            ("skills/ship-platform-guide/SKILL.md", "480s/8分"),
            ("skills/ship-platform-guide/scripts/time_budgets.json", '"红线秒": 480'),
            ("skills/ship-platform-guide/scripts/time_budgets.json", '"红线秒": 300'),
            ("skills/ship-platform-guide/scripts/time_budgets.json", '"红线秒": 180'),
        ],
        "forbid": [
            ("skills/ship-platform-guide/scripts/time_budgets.json", '"红线秒": 540'),
            ("skills/ship-platform-guide/scripts/time_budgets.json", '"红线秒": 360'),
        ],
    },
    "航次计划三按钮代点授权": {
        "contains": [
            ("00-规则总纲.md", "参与人确认／船长确认」代点＋「船长审批」询问放行"),
            ("skills/ship-voyage-plan/SKILL.md", "列表首页三按钮代点/询问规则"),
            ("skills/ship-voyage-plan/references/runbook.md", "列表首页三按钮巡检代点/询问"),
        ],
        "forbid": [],
    },
    "审批日期口径": {
        "contains": [
            ("00-规则总纲.md", "预计离泊时间的日期"),
            ("skills/ship-voyage-plan/SKILL.md", "预计离泊时间的日期"),
        ],
        "forbid": [],
    },
    "元规矩总纲六条": {
        "contains": [
            ("00-规则总纲.md", "★元规矩总纲（2026-12-17 用户 19 条指令固化"),
        ],
        "forbid": [],
    },
    "A路线公共真相源共写保护": {
        "contains": [
            ("00-规则总纲.md", "shared 升公共真相源·共写保护"),
            ("skills/ship-platform-guide/scripts/shared_guard.py", "COMMUNITY_PREFIX = \"community/\""),
            ("skills/ship-platform-guide/scripts/publish_assets.sh", "python3 \"$SCRIPTS/shared_guard.py\" pre"),
            ("skills/ship-platform-guide/scripts/publish_assets.sh", "python3 \"$SCRIPTS/shared_guard.py\" post"),
            ("skills/ship-platform-guide/scripts/auto_push.sh", "shared_guard.py\" check"),
        ],
        "forbid": [],
    },
    "办单坑整改强制双写社区": {
        "contains": [
            ("00-规则总纲.md", "★办单坑整改强制双写公共共建区"),
            ("skills/ship-platform-guide/scripts/fix_guard.py", "双写闸门：带 community 字段的整改"),
            ("skills/ship-platform-guide/scripts/review_guard.py", "DOUBLE_WRITE_WORDS"),
            ("skills/ship-platform-guide/scripts/fixes.json", "\"id\": \"办单坑整改强制双写公共共建区\""),
        ],
        "forbid": [],
    },
    "全员双写新成员同规": {
        "contains": [
            ("00-规则总纲.md", "★全员双写·新成员同规"),
            ("skills/ship-platform-guide/scripts/fixes.json", "\"id\": \"全员双写·新成员同规\""),
        ],
        "forbid": [],
    },
    "独有资料备份各自资料库": {
        "contains": [
            ("00-规则总纲.md", "★每船独有资料备份到各自 WorkBuddy 资料库"),
            ("skills/ship-platform-guide/scripts/fixes.json", "\"id\": \"每船独有资料备份各自资料库\""),
        ],
        "forbid": [],
    },
    "取消新成员私有仓备份": {
        "contains": [
            ("00-规则总纲.md", "新成员不再建私有仓、助手不用写代码"),
            ("skills/ship-platform-guide/scripts/fixes.json", "\"id\": \"取消新成员私有仓备份改资料库\""),
        ],
        "forbid": [
            ("00-规则总纲.md", "自动备份到该成员自己的远程私有仓"),
        ],
    },
    "共享仓许可证保护": {
        "contains": [
            ("skills/ship-platform-guide/scripts/shared_guard.py", "LICENSE_FILES = {\"LICENSE\", \"LICENCE\", \"NOTICE\", \"COPYING\"}"),
            ("skills/ship-platform-guide/scripts/fixes.json", "\"id\": \"共享仓根目录许可证纳入无条件保护\""),
        ],
        "forbid": [],
    },
    "公开前历史泄露闸门": {
        "contains": [
            ("00-规则总纲.md", "★共享仓改公开·公开前历史泄露闸门"),
            ("skills/ship-platform-guide/scripts/history_leak_scan.py", "公开前历史泄露扫描闸门 history_leak_scan.py"),
            ("skills/ship-platform-guide/scripts/fixes.json", "\"id\": \"公开前历史泄露扫描闸门（树干净≠历史干净）\""),
            ("skills/ship-platform-guide/references/open-source-release-checklist.md", "公开前泄露扫描"),
        ],
        "forbid": [],
    },
    "共享仓公开许可口径Apache-2.0": {
        "contains": [
            ("00-规则总纲.md", "★共享仓公开许可口径＝Apache License 2.0"),
            ("skills/ship-platform-guide/references/open-source-release-checklist.md", "Gitee 许可证向导七步逐项选择表"),
            ("skills/ship-platform-guide/scripts/fixes.json", "\"id\": \"共享仓公开许可口径Apache-2.0+七步向导表\""),
        ],
        "forbid": [],
    },
    "换沙箱接手与资料库备份节律": {
        "contains": [
            ("00-规则总纲.md", "★换沙箱接手包按安装脚本路径契约组织"),
            ("00-规则总纲.md", "★新伙伴本船资料库备份节律"),
            ("skills/ship-platform-guide/references/community/onboarding-and-backup.md", "换沙箱接手包必须按安装脚本的\"路径契约\"组织"),
            ("skills/ship-platform-guide/references/community/onboarding-and-backup.md", "新伙伴本船资料库备份节律"),
            ("skills/ship-platform-guide/scripts/fixes.json", "\"id\": \"换沙箱接手包按安装脚本路径契约组织+隔离实测\""),
            ("skills/ship-platform-guide/scripts/fixes.json", "\"id\": \"新伙伴本船资料库备份节律+记事本含唤醒卡口令\""),
        ],
        "forbid": [],
    },
    "多会话共写合并章程+收令句船名+旧仓清理": {
        "contains": [
            ("00-规则总纲.md", "★多会话/多公司共写同一公共仓·长期合并章程"),
            ("00-规则总纲.md", "★公共仓收令第一句用船名标识"),
            ("00-规则总纲.md", "★旧仓 ship-dispatch-shared 已删·清理残留引用"),
            ("skills/ship-platform-guide/references/community/multi-session-merge-rules.md", "多会话共写同一公共仓 · 长期合并规则"),
            ("skills/ship-platform-guide/scripts/gen_desens.py", "收到，{{船名}}轮，我这就办"),
            ("skills/ship-platform-guide/scripts/fixes.json", "\"id\": \"多会话共写合并章程+收令句用船名+旧仓清理\""),
        ],
        "forbid": [
            ("00-规则总纲.md", "git@gitee.com:{{Gitee用户名}}/ship-dispatch-shared.git"),
        ],
    },
    "判断共有仓制度先实读禁凭记忆": {
        "contains": [
            ("00-规则总纲.md", "判断\"共有仓有没有某制度\"先实读目录、禁凭记忆断言\"没有\""),
            ("skills/ship-platform-guide/references/community/README.md", "判断\"共有仓有没有某项制度/规则\"之前必须先实读本目录"),
        ],
        "forbid": [],
    },
    "开工先拉两仓先私有后共有闸门": {
        "contains": [
            ("skills/ship-platform-guide/references/kickoff-checklist.md", "先拉两仓 + 先读私有仓本船独有、后读共有仓"),
            ("skills/ship-platform-guide/scripts/read_order_gate.sh", "先拉两仓 + 先读私有仓本船独有、后读共有仓"),
            ("skills/ship-platform-guide/scripts/sync_rules.sh", "read_order_gate 开工顺序闸门自检通过"),
        ],
        "forbid": [],
    },
    "所有坑一律推共有仓除实名外": {
        "contains": [
            ("00-规则总纲.md", "所有坑一律推共有仓·除实名不得公开外"),
            ("skills/ship-platform-guide/references/community/README.md", "所有坑一律推共有仓·除实名不得公开外"),
        ],
        "forbid": [],
    },
    "拿不准也直接推共有仓不问船长管理员处理": {
        "contains": [
            ("00-规则总纲.md", "改推私有仓本船命名子目录"),
            ("skills/ship-platform-guide/references/community/README.md", "改推私有仓本船命名子目录"),
        ],
        "forbid": [],
    },
    "飞轮动作裁定口径补推共有仓": {
        "contains": [
            ("00-规则总纲.md", "飞轮动作裁定口径"),
            ("skills/ship-platform-guide/references/community/README.md", "飞轮动作裁定口径"),
        ],
        "forbid": [],
    },
}


def read(rel):
    p = os.path.join(ROOT, rel)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8", errors="ignore") as f:
        return f.read()


def main():
    fail = 0
    print("[跨文件规则一致性校验]")
    for rid, spec in RULES.items():
        errs = []
        for rel, needle in spec["contains"]:
            t = read(rel)
            if t is None:
                errs.append(f"文件缺失 {rel}")
            elif needle not in t:
                errs.append(f"{rel} 未含“{needle}”")
        for rel, needle in spec["forbid"]:
            t = read(rel)
            if t is not None and needle in t:
                errs.append(f"{rel} 残留旧口径“{needle}”")
        if errs:
            fail += 1
            print(f"  ❌ {rid}")
            for e in errs:
                print(f"      {e}")
        else:
            print(f"  ✅ {rid}")
    print(f"结果：{len(RULES)} 条规则，冲突 {fail}")
    if fail:
        print("⛔ 有口径冲突，禁止声称规则已落地，先对齐再打包。")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
