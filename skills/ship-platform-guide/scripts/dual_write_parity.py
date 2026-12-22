#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
双写一致性闸门（2026-12-22 豆包 P0「双写对齐」整改）。
职责：私有仓 references/community/ 与公开仓 community/ 的对应脱敏文件须逐字一致（md5 同），
      防止两仓规则/文档版本漂移（GF-15 类）。漂移即红灯，不许打包发布。

路径不写死：私有仓/公开仓由位置参数或环境变量 DWP_VAULT / DWP_PUBLIC 指定，
  默认按 /workspace/* 多候选探测（private=含 <船名>/00-规则总纲.md，public=remote 指向 *ship-dispatch-community*）。

命令：
  python3 dual_write_parity.py                    # 校验一致，漂移 exit 1
  python3 dual_write_parity.py --selftest          # 自检
"""
import sys, os, glob, hashlib, re

HERE = os.path.dirname(os.path.abspath(__file__))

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
    # 私有侧 references/community/ ↔ 公开侧 community/ 逐文件对应
    pdir = None
    for cand in glob.glob(os.path.join(vault, '*', 'skills', 'ship-platform-guide', 'references', 'community')):
        pdir = cand; break
    if not pdir: return []
    out = []
    for f in sorted(glob.glob(os.path.join(pdir, '*.md'))):
        base = os.path.basename(f)
        q = os.path.join(public, 'community', base)
        out.append((base, f, q))
    return out

def check(vault, public):
    ps = pairs(vault, public)
    if not ps:
        print("  ERR 找不到私有侧 references/community 或公开仓 community/（无法校验双写）")
        return 1
    bad = 0
    print("=== 双写一致性校验（私有 references/community ↔ 公开 community/）===")
    for base, f, q in ps:
        if not os.path.isfile(q):
            print(f"  ❌ {base}：公开侧缺失（{q}）"); bad += 1
        elif md5(f) != md5(q):
            print(f"  ❌ {base}：md5 漂移（私有 {md5(f)[:8]} ≠ 公开 {md5(q)[:8]}）"); bad += 1
        else:
            print(f"  ✅ {base}：md5 一致（{md5(f)[:8]}）")
    if bad:
        print(f"  ❌ 双写漂移 {bad} 处 —— 取并集同步后再发布（禁单向覆盖、禁带实名）")
        return 1
    print("  ✅ 双写全一致，无版本漂移")
    return 0

def selftest():
    import shutil, tempfile
    T = tempfile.mkdtemp(prefix='dwp_')
    v = os.path.join(T, 'vault'); q = os.path.join(T, 'public')
    p = os.path.join(v, '测试船', 'skills', 'ship-platform-guide', 'references', 'community')
    os.makedirs(p); os.makedirs(os.path.join(q, 'community'))
    open(os.path.join(p, 'README.md'), 'w').write('同一内容\n')
    open(os.path.join(q, 'community', 'README.md'), 'w').write('同一内容\n')
    ok = True
    if check(v, q) == 0:
        print("  ✅ 场景1 一致样本绿")
    else:
        print("  ❌ 场景1 一致样本应绿"); ok = False
    open(os.path.join(q, 'community', 'README.md'), 'w').write('漂移内容\n')
    if check(v, q) == 1:
        print("  ✅ 场景2 漂移样本红（闸门能拦）")
    else:
        print("  ❌ 场景2 漂移未被拦（闸门失效）"); ok = False
    shutil.rmtree(T)
    print("SELFTEST PASS" if ok else "SELFTEST FAIL")
    return 0 if ok else 1

if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['--selftest']:
        sys.exit(selftest())
    else:
        vault, public = detect_vault(), detect_public()
        if not vault or not public:
            print(f"  ERR 探测仓失败：vault={vault} public={public}（可用 DWP_VAULT/DWP_PUBLIC 指定）")
            sys.exit(1)
        print(f"  vault={vault}  public={public}")
        sys.exit(check(vault, public))
