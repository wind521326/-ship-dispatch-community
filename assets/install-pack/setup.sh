#!/bin/bash
# 船舶办单技能包（跨平台通用版）· 新沙箱一键安装
# 适用：其他船 / 其他公司平台。装的是脱敏规则（船名/账号/港口/字段均为 {{占位符}}）。
# 用法：① 先填 船况配置表.json 并跑 python3 apply_config.py；② 进本包根目录运行 bash setup.sh。
set -u
BASE="$(cd "$(dirname "$0")" && pwd)"
OK=0; NG=0
ok(){ echo "  [OK] $1"; OK=$((OK+1)); }
ng(){ echo "  [NG] $1"; NG=$((NG+1)); }
put(){ src="$1"; dst="$2"
  if [ "$(readlink -f "$src" 2>/dev/null)" = "$(readlink -f "$dst" 2>/dev/null)" ]; then ok "已就位：$dst"; return; fi
  mkdir -p "$(dirname "$dst")"
  cp -a "$src" "$dst" 2>/dev/null && ok "已安装 $dst" || ng "安装失败 $dst"; }

echo "=== 船舶办单技能包 · 跨平台一键安装 ==="
echo "包位置: $BASE"

# 1. 脱敏规则包本体 → /workspace（顶层文件 + skills，供技能引用/留档）
DEST=/workspace/船舶办单规则包
mkdir -p "$DEST"
for f in "$BASE"/*.md "$BASE"/*.json "$BASE"/*.py "$BASE"/*.sh; do
  [ -f "$f" ] || continue
  b=$(basename "$f")
  case "$b" in setup.sh|平台适配清单.md) continue;; esac
  cp -a "$f" "$DEST/$b" 2>/dev/null && ok "规则文件 $b" || ng "规则文件 $b"
done
[ -d "$BASE/skills" ] && { cp -a "$BASE/skills" "$DEST/skills" 2>/dev/null && ok "10 个技能目录" || ng "技能目录"; }

# 2. 启动记忆（脱敏版，用户级=所有会话自动加载；项目级=辅助）
[ -f "$BASE/CODEBUDDY.md" ] && {
  put "$BASE/CODEBUDDY.md" /root/.codebuddy/CODEBUDDY.md
  put "$BASE/CODEBUDDY.md" /workspace/CODEBUDDY.md
}
[ -f "$BASE/ship-dispatch-core.md" ] && {
  put "$BASE/ship-dispatch-core.md" /root/.codebuddy/rules/ship-dispatch-core.md
  put "$BASE/ship-dispatch-core.md" /workspace/.codebuddy/rules/ship-dispatch-core.md
}
# 3. 自动记忆索引兜底（环境未禁用时生效）
[ -f "$BASE/MEMORY.md" ] && put "$BASE/MEMORY.md" /root/.codebuddy/projects/workspace/memory/MEMORY.md
# 4. 唤醒卡放 /workspace 根，方便 @ 引用
[ -f "$BASE/唤醒卡-新会话复制这一句.md" ] && put "$BASE/唤醒卡-新会话复制这一句.md" /workspace/唤醒卡-新会话复制这一句.md

# 5. 技能注册（软链 ship-* → ~/.codebuddy/skills/）
mkdir -p /root/.codebuddy/skills
c=0
for d in "$DEST"/skills/ship-*; do
  [ -d "$d" ] || continue
  ln -sfn "$d" "/root/.codebuddy/skills/$(basename "$d")" && c=$((c+1))
done
[ "$c" -ge 9 ] && ok "技能软链注册 $c 个" || ng "技能软链仅注册 $c 个"

# 6. 规则自检
echo
if [ -f "$DEST/skills/ship-platform-guide/scripts/rule_guard.sh" ]; then
  bash "$DEST/skills/ship-platform-guide/scripts/rule_guard.sh" && ok "规则自检通过" || ng "规则自检有残留"
else
  ng "自检脚本缺失"
fi

echo
echo "=== 安装完成：$OK 项成功，$NG 项失败 ==="
cat <<'NEXT'
【下一步 · 人工必做】
1) 这是脱敏通用包：首次使用先填 船况配置表.json 并跑 python3 apply_config.py，
   把 {{船长}}/{{船名}}/{{装货港}}/字段id 等换成你自己船和你公司平台的值。
2) 平台是另一家公司时，按《平台适配清单.md》逐项核对菜单路径/字段id/接口/token机制，
   不同处改技能里的 references 与脚本常量。
3) 平台登录态带不过来，须用你自己账号重新登录（账号密码填在配置表里）。
4) 改过记忆/规则后须新开会话再办单，安装内容才会被自动加载。
5) 办单指令最前面贴《唤醒卡-新会话复制这一句.md》的一句话口令（按你船名替换后）。
NEXT
