#!/usr/bin/env bash
# 开工顺序闸门（2026-12-19 用户"先拉后推、先读私有仓独有后读共有仓，你刚才为什么没执行"追问后定）
# 把"先拉两仓 + 先读私有仓本船独有、后读共有仓"从软提醒变成可核验动作。
# 用法：bash read_order_gate.sh <动作记录文件>       # 判定真实动作顺序
#       bash read_order_gate.sh selftest              # 自检闸门本身有效（挂进 sync_rules E 段）
#   记录文件每行一条，格式：
#     pull:vault          已拉私有仓(vault)
#     pull:shared         已拉共有仓(shared)
#     read:private:<路径>  读了私有仓本船独有资料
#     read:shared:<路径>   读了共有仓 community/ 资料
#   校验：① pull:vault 与 pull:shared 都必须出现；
#         ② 第一条 read:private 必须早于第一条 read:shared（先私有后共有）；
#         ③ 若既读了共有仓却没有任何 read:private → FAIL（跳过私有仓）。
# 退出码 0=通过，1=失败。FAIL 不得声称"已按开工顺序执行"。
set -u

# selftest：内置 1 正常 + 2 坏样本，验证闸门真能拦住顺序颠倒/跳过私有仓
if [ "${1:-}" = "selftest" ]; then
  T=$(mktemp -d)
  printf 'pull:vault\npull:shared\nread:private:00-规则总纲.md\nread:shared:community/README.md\n' > "$T/ok"
  printf 'pull:vault\npull:shared\nread:shared:community/README.md\nread:private:00-规则总纲.md\n' > "$T/bad_seq"
  printf 'pull:shared\nread:shared:community/README.md\n' > "$T/bad_skip"
  r_ok=$(bash "$0" "$T/ok" >/dev/null 2>&1; echo $?)
  r_seq=$(bash "$0" "$T/bad_seq" >/dev/null 2>&1; echo $?)
  r_skip=$(bash "$0" "$T/bad_skip" >/dev/null 2>&1; echo $?)
  rm -rf "$T"
  if [ "$r_ok" = "0" ] && [ "$r_seq" = "1" ] && [ "$r_skip" = "1" ]; then
    echo "✅ read_order_gate selftest：正常样本绿、顺序颠倒/跳过私有仓两坏样本红（闸门有效）"
    exit 0
  fi
  echo "❌ read_order_gate selftest 失败：ok=$r_ok seq=$r_seq skip=$r_skip（应为 0/1/1）"
  exit 1
fi

LOG="${1:-}"
if [ -z "$LOG" ] || [ ! -f "$LOG" ]; then
  echo "🔴 顺序闸门未通过：缺少动作记录文件（用法：bash read_order_gate.sh <记录文件>）"
  exit 1
fi
python3 - "$LOG" <<'PY'
import sys, re
p = sys.argv[1]
lines = [l.strip() for l in open(p, encoding='utf-8') if l.strip() and not l.lstrip().startswith('#')]
ok = True
def bad(msg):
    global ok
    ok = False
    print("  ❌ " + msg)

pull_vault  = any(l == 'pull:vault' for l in lines)
pull_shared = any(l == 'pull:shared' for l in lines)
idx_private = next((i for i, l in enumerate(lines) if l.startswith('read:private:')), None)
idx_shared  = next((i for i, l in enumerate(lines) if l.startswith('read:shared:')), None)

if pull_vault: print("  ✅ 已拉私有仓 vault")
else: bad("未拉私有仓 vault（先拉两仓是第一步）")
if pull_shared: print("  ✅ 已拉共有仓 shared")
else: bad("未拉共有仓 shared（先拉两仓是第一步）")

if idx_shared is not None and idx_private is None:
    bad("读了共有仓却没有任何私有仓独有资料记录——跳过'先读私有仓'")
elif idx_private is not None and idx_shared is not None and idx_private > idx_shared:
    bad("顺序颠倒：第一条 read:shared 早于第一条 read:private（须先私有后共有）")
elif idx_private is not None:
    print("  ✅ 先读私有仓独有、后读共有仓（或只读私有仓），顺序正确")
else:
    print("  ✅ 本次未涉及共有仓阅读，无顺序冲突")

print("==============================")
if ok: print("🟢 开工顺序闸门通过")
else: print("🔴 开工顺序闸门未通过，禁止声称已按'先拉后推、先私有后共有'执行")
sys.exit(0 if ok else 1)
PY
