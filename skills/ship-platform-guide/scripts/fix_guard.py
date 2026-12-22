#!/usr/bin/env python3
"""
整改落地机器闸门（2026-12-17 用户"要措施不要承诺"后定）。
病根：复盘/汇报用"三条闸门已落地"这类概括数字，掩盖"五类只落两类"；靠记性防不住。
措施：把"整改是否真落地"变成脚本可验证、漏项非0拦截；报告表格由脚本生成，条数脚本数，杜绝手写概括。

命令：
  python3 fix_guard.py verify           # 逐条核验 fixes.json 每条 key 是否真在 file，漏项 exit 1
  python3 fix_guard.py report [--date YYYY-MM-DD]  # 输出对账表 Markdown，行数=台账实际条数
  python3 fix_guard.py check-claim "声称N条"        # 扫报告文本里的概括数字与台账条数对账，不符 exit 1
"""
import sys, json, os, re, argparse

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../.."))  # {{船名}}规则包
FIXES = os.path.join(os.path.dirname(__file__), "fixes.json")
# 公共共建区所在仓：两端路径不同（主端 /workspace/船舶办单技能通用包，
# 第二端 /workspace/ship-dispatch-shared），按存在性自动探测，找不到的都不算落地。
_SHARED_CANDIDATES = [
    # ★2026-12-19 修：真实活跃工作副本优先——/workspace/ship-dispatch-shared 是 remote 指向
    # ship-dispatch-community.git 的活跃仓、publish 实际推送目标、community 公共改动实时落地处。
    # 原来 public(旧方案A,已停更4282字节旧版) 排在前面且仍存在，探测先命中它 → 双写闸门在校验
    # 一个不再推送的旧仓，形同虚设。改为 shared 优先，public/community 仅留作他端兼容候选。
    "/workspace/ship-dispatch-shared",
    "/workspace/ship-dispatch-community",  # 现行公开共建仓权威名（他端可能按此名 clone）
    "/workspace/ship-dispatch-public",  # 旧方案A命名（兼容历史另一端）
    "/workspace/船舶办单技能通用包",
]
SHARED = next((p for p in _SHARED_CANDIDATES if os.path.isdir(p)), _SHARED_CANDIDATES[0])
# 实名/凭证残留扫描（与 shared_guard.py 对齐）
SENSITIVE = ["{{船长}}", "{{大副}}", "{{大管轮}}", "{{轮机长}}", "{{机工}}", "{{水手}}", "{{水手}}",
             "{{海务}}", "{{海务}}", "{{海务}}", "{{船名}}", "{{Gitee用户名}}", "{{用户名}}",
             "{{船长密码}}", "{{船长密码}}", "{{大副密码}}", "{{身份证号}}"]


def load():
    with open(FIXES, encoding="utf-8") as f:
        return json.load(f)


def entries(data, date=None):
    if date:
        return date, data.get(date, [])
    # 默认最新日期组
    dates = sorted(k for k in data if re.match(r"^\d{4}-\d{2}-\d{2}$", k))
    if not dates:
        return None, []
    d = dates[-1]
    return d, data[d]


def resolve_file(rel):
    """兼容船名子目录迁移前后的 file 写法。
    迁移后 ROOT=.../{{船名}}（船名子目录）；历史条目 file 仍带 '{{船名}}/' 前缀，
    直接拼会成 {{船名}}/{{船名}}/... 全 MISS。先按原样拼，不存在再去掉首段船名前缀重试。
    """
    p = os.path.join(ROOT, rel)
    if os.path.exists(p):
        return p
    parts = rel.replace("\\", "/").split("/")
    if len(parts) > 1:
        p2 = os.path.join(ROOT, *parts[1:])  # 去掉第一段（可能是船名子目录）
        if os.path.exists(p2):
            return p2
    return p  # 都不存在，返回原样让上层报 MISS


def verify(date=None):
    data = load()
    d, es = entries(data, date)
    fail = 0
    print(f"[整改落地核验 · {d}] 台账声称 {len(es)} 条")
    for i, e in enumerate(es, 1):
        path = resolve_file(e["file"])
        if not os.path.exists(path):
            print(f"  [{i}] MISS 文件不存在: {e['file']}")
            fail += 1
            continue
        with open(path, encoding="utf-8", errors="ignore") as f:
            content = f.read()
        key_ok = e["key"] in content
        if key_ok:
            print(f"  [{i}] OK   {e['id']} — {e['key']}")
        else:
            print(f"  [{i}] MISS {e['id']} — {e['file']} 未含“{e['key']}”")
            fail += 1
        # 双写闸门：带 community 字段的整改，公共共建区落点必须存在且无实名残留
        community = e.get("community")
        if community:
            cp = os.path.join(SHARED, community)
            if not os.path.exists(cp):
                print(f"  [{i}] MISS 双写落点文件不存在: shared/{community}")
                fail += 1
                continue
            with open(cp, encoding="utf-8", errors="ignore") as f:
                ctext = f.read()
            leak = [w for w in SENSITIVE if w in ctext]
            if leak:
                print(f"  [{i}] MISS 双写落点实名残留 {leak}: shared/{community}")
                fail += 1
            else:
                print(f"  [{i}] OK-双写 公共共建区落点存在且无实名: shared/{community}")
    print(f"结果：声称 {len(es)} / 命中 {len(es)-fail} / 漏 {fail}")
    if fail:
        print("⛔ 有漏项，禁止在汇报中写“已落地”，先补齐真相源再跑 verify。")
    return 1 if fail else 0


def report(date=None):
    data = load()
    d, es = entries(data, date)
    print(f"| 类别（本次适用） | 已落地措施 | 核验 |")
    print("|---|---|---|")
    for e in es:
        path = resolve_file(e["file"])
        ok = False
        if os.path.exists(path):
            with open(path, encoding="utf-8", errors="ignore") as f:
                ok = e["key"] in f.read()
        print(f"| {e['id']} | {e['fix']} | {'✅' if ok else '❌未落地'} |")
    print(f"\n（本表由 fix_guard.py report 生成，共 {len(es)} 条，条数脚本数、非手写）")


def check_claim(text):
    data = load()
    d, es = entries(data)
    n = len(es)
    # 抓 "N条闸门/N项整改/三条/两类" 等概括数字
    m = re.search(r"([一二三四五六七八九十\d]+)\s*(条|项)\s*(闸门|整改|措施)", text)
    if not m:
        print("未发现概括数字，放行。")
        return 0
    cn = {"一":1,"二":2,"两":2,"三":3,"四":4,"五":5,"六":6,"七":7,"八":8,"九":9,"十":10,
          "十一":11,"十二":12,"十三":13,"十四":14,"十五":15,"十六":16,"十七":17,"十八":18,"十九":19,"二十":20}
    raw = m.group(1)
    claimed = int(raw) if raw.isdigit() else cn.get(raw, -1)
    if claimed < 0:
        print(f"无法解析概括数字“{raw}”，请写阿拉伯数字。")
        return 1
    if claimed != n:
        print(f"⛔ 概括数字“{m.group(0)}”={claimed}，但台账实际 {n} 条 —— 不符，禁止汇报。")
        return 1
    print(f"OK 概括数字 {claimed} 与台账 {n} 条一致。")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")
    pv = sub.add_parser("verify"); pv.add_argument("--date")
    pr = sub.add_parser("report"); pr.add_argument("--date")
    pc = sub.add_parser("check-claim"); pc.add_argument("text")
    a = ap.parse_args()
    if a.cmd == "verify":
        sys.exit(verify(a.date))
    elif a.cmd == "report":
        report(a.date)
    elif a.cmd == "check-claim":
        sys.exit(check_claim(a.text))
    else:
        ap.print_help()
        sys.exit(2)
