#!/usr/bin/env bash
# 开工环境自检 · 自动重建（env_selfcheck）：2026-12-28 船长"为什么沙箱老是会被清空"追问后立。
#
# 由来（2026-12-28 231B 实测）：
#   沙箱属临时隔离环境，会话闲置、单任务超限、页面崩溃、主动重载都会**销毁实例换新机**，
#   /tmp、Chrome 标签、临时克隆的共有仓、注入状态全部消失。本轮因此连续踩坑：
#     · CFG / 注入脚本 / 标签 id 只存 /tmp ⇒ 消失后无从取回，白重登 4 次账号；
#     · /workspace 被清 ⇒ 共有仓没了、私有仓软链没了，开工门探测不到两仓；
#     · 表单首开竞态＋状态丢失叠加 ⇒ 注入"成功"但不落库，返工两轮。
#   根因＝**环境一次性是事实，但"没人在开工前查一遍"**：所有恢复动作都是办单中途出事后补救。
#
# 职责（只做"环境就绪"，不动任何单据）：
#   ① 持久落点 .runtime/ 建好（配置、标签清单、日志、CFG 缓存一律落这里，禁再落 /tmp）；
#   ② 私有仓校验＋真拉；/workspace 软链自动补回（开工门按 /workspace/* 探测仓）；
#   ③ 共有仓校验，缺失即重新克隆（地址三级来源，脚本内不写死实名地址）；
#   ④ .runtime/config.json 缺失即按基准模板生成，字段缺失即补默认值；
#   ⑤ 坑库索引一致性校验（pitfall_index_guard.py），红则阻断；
#   ⑥ CDP 探活＋标签清单核对：只报状态、不代登录（避免静默错账号）。
#
# 用法：
#   bash env_selfcheck.sh                 # 正常自检（缺则自动重建，需网络）
#   bash env_selfcheck.sh --quiet         # 供开工门内部调用，只输出关键行
#   bash env_selfcheck.sh --no-pull       # 离线：跳过 git pull，只校验/重建结构
#   bash env_selfcheck.sh --no-index      # 跳过坑库索引校验
#   bash env_selfcheck.sh selftest        # 自检本脚本（临时目录，不碰真仓）
#
# 日志标记：[OK] 通过 / [REBUILD] 已自动重建 / [WARN] 不阻断 / [BLOCK] 阻断开工
# 退出码：0=环境就绪可开单；1=未就绪（禁止动单，先修环境）
set -u

QUIET=0; NO_PULL=0; NO_INDEX=0
for a in "$@"; do
  case "$a" in
    --quiet) QUIET=1 ;;
    --no-pull) NO_PULL=1 ;;
    --no-index) NO_INDEX=1 ;;
  esac
done

say(){ [ "$QUIET" = "1" ] && case "$1" in *BLOCK*|*REBUILD*) : ;; *) return 0 ;; esac; echo "$1"; }
ok(){   say "  [OK] $1"; }
rb(){   say "  [REBUILD] $1"; }
warn(){ say "  [WARN] $1"; }
blk(){  say "  [BLOCK] $1"; }

# ---------- 定位私有仓（不写死船名/用户名） ----------
# ★跨平台（2027-01-01 Windows/Git Bash 补）：Windows 没有 Linux 的 /workspace，
#   改按「/workspace ＋ 脚本位置上溯」找仓根；本脚本在 <仓根>/<船名>/skills/<技能>/scripts/，
#   一路往上 6 层里必有一层是「两仓同放的父目录」（如 D:\昌汇688）。
_cand_bases(){
  local p i
  echo /workspace
  echo /home/user
  echo "${HOME:-/root}"
  p="$(cd "$(dirname "$0")" 2>/dev/null && pwd)" || return 0
  for i in 1 2 3 4 5 6; do
    p="$(dirname "$p")" || break
    [ -z "$p" ] || [ "$p" = "/" ] && break
    echo "$p"
  done
}
find_vault(){
  local base c
  while IFS= read -r base; do
    [ -d "$base" ] || continue
    for c in "$base"/*/; do
      [ -d "$c/.git" ] || continue
      ls "$c"*/00-规则总纲.md >/dev/null 2>&1 && { echo "${c%/}"; return 0; }
    done
  done < <(_cand_bases)
  return 1
}
# 共有仓：目录名不认，认 remote 指向（GF 既有口径）
find_community(){
  local base c url
  while IFS= read -r base; do
    [ -d "$base" ] || continue
    for c in "$base"/*/; do
      [ -d "$c/.git" ] || continue
      [ -f "$c/community/README.md" ] || continue
      url=$(git -C "$c" config --get remote.origin.url 2>/dev/null || echo "")
      case "$url" in *ship-dispatch-community*) echo "${c%/}"; return 0 ;; esac
    done
  done < <(_cand_bases)
  return 1
}

VAULT="${ENVSC_VAULT:-$(find_vault 2>/dev/null || echo "")}"
if [ -z "$VAULT" ]; then
  blk "找不到私有仓（含 <船名>/00-规则总纲.md 的 git 仓）——先手工恢复私有仓，环境无法自愈"
  exit 1
fi
RT="$VAULT/.runtime"
SKILLS="$VAULT"
SHIP_DIR=$(for d in "$VAULT"/*/; do [ -f "$d/00-规则总纲.md" ] && { echo "${d%/}"; break; }; done)

TS=$(date +%Y%m%d-%H%M%S)
mkdir -p "$RT/logs" || { blk ".runtime 目录不可写：$RT"; exit 1; }
LOG="$RT/logs/env_selfcheck-$TS.log"
: > "$LOG"
logline(){ echo "$1" | tee -a "$LOG" >/dev/null; }
{
  echo "=== env_selfcheck $TS ==="
  echo "vault=$VAULT  ship=${SHIP_DIR:-?}  runtime=$RT"
} >> "$LOG"

FAIL=0
step_rt(){
  ok "运行时落点就绪：$RT（配置/标签清单/CFG 缓存禁再放 /tmp）"
}

# ---------- ② 私有仓 + /workspace 软链 ----------
step_vault(){
  local name head ws vreal
  ws="${ENVSC_WS:-/workspace}"
  vreal=$(cd "$VAULT" 2>/dev/null && pwd -P || echo "$VAULT")
  name=$(basename "$vreal")
  if [ ! -d "$VAULT/.git" ]; then blk "私有仓不是 git 仓：$VAULT"; FAIL=1; return; fi
  if [ "${ENVSC_NO_LINK:-0}" = "1" ]; then
    warn "按 ENVSC_NO_LINK 跳过 $ws 软链（自检/临时仓场景）"
  elif [ "$vreal" = "$ws/$name" ]; then
    ok "私有仓本体就在 $ws/$name（无需软链；禁止在仓内自指建链）"
  elif [ -L "$ws/$name" ]; then
    ok "$ws/$name 软链在位（开工门按 $ws/* 探测两仓）"
  elif [ -d "$ws/$name" ]; then
    warn "$ws/$name 已是实体目录但不是本仓（不覆盖、不在其内建链）"
  elif [ -d "$ws" ] && ln -sfn "$VAULT" "$ws/$name" 2>/dev/null; then
    rb "$ws/$name 软链已补建 → $VAULT"
  else
    warn "$ws/$name 软链补建失败（$ws 不可写）——开工门可能探测不到私有仓"
  fi
  if [ "$NO_PULL" = "1" ]; then warn "离线模式：跳过私有仓 git pull"; return; fi
  head=$(git -C "$VAULT" rev-parse --short HEAD 2>/dev/null || echo "?")
  if git -C "$VAULT" pull --ff-only -q >>"$LOG" 2>&1; then
    ok "私有仓已真拉（HEAD $head）"
  else
    blk "私有仓 git pull 失败（网络/权限/非 fast-forward）——先拉后推纪律，禁止无拉开工"
    FAIL=1
  fi
}

# ---------- ③ 共有仓 ----------
community_url(){
  # 三级来源：环境变量 → .runtime/config.json → 私有仓里同 host 的既有 remote 拼接
  echo "${ENVSC_COMMUNITY_URL:-$(python3 - "$RT/config.json" <<'PY' 2>/dev/null
import json,sys
try:
    print(json.load(open(sys.argv[1])).get("community_url",""))
except Exception:
    print("")
PY
)}"
}
step_community(){
  local C URL
  C=$(find_community 2>/dev/null || echo "")
  if [ -n "$C" ]; then
    if [ "$NO_PULL" = "1" ]; then ok "共有仓在位：$C（离线跳过 pull）"; return; fi
    if git -C "$C" pull --ff-only -q >>"$LOG" 2>&1; then
      ok "共有仓已真拉：$C"
    else
      blk "共有仓 git pull 失败：$C"
      FAIL=1
    fi
    return
  fi
  URL=$(community_url)
  URL=${URL:-$(git -C "$VAULT" config --get remote.origin.url 2>/dev/null | sed 's#/[^/]*$#/ship-dispatch-community.git#')}
  if [ -z "$URL" ]; then
    if [ "$NO_PULL" = "1" ]; then
      warn "共有仓缺失且离线模式无地址可克隆——联网后重跑本脚本补齐（联网状态下此项为 BLOCK）"
      return
    fi
    blk "共有仓缺失且无可用地址（设 ENVSC_COMMUNITY_URL 或写 .runtime/config.json 的 community_url）"
    FAIL=1; return
  fi
  if [ "$NO_PULL" = "1" ]; then
    warn "共有仓缺失，离线模式不克隆（地址 $URL）——联网后重跑即自动重建"
    return
  fi
  mkdir -p /workspace 2>/dev/null
  if git clone -q "$URL" /workspace/ship-dispatch-community >>"$LOG" 2>&1; then
    rb "共有仓被沙箱清空 → 已重新克隆到 /workspace/ship-dispatch-community"
  else
    blk "共有仓克隆失败：$URL（检查 SSH key / 网络）"
    FAIL=1
  fi
}

# ---------- ④ .runtime/config.json ----------
step_config(){
  local CFG="$RT/config.json"
  # ★2026-12-28 修：沙箱重建后生成的模板 ship/accounts/community_url 全空，等于配置退化为空壳。
  #   传入真相源路径与 remote，生成时按 ①船名＝真相源目录名 ②三角色＝01-平台与账号.md 表 回填。
  python3 - "$CFG" "$RT" "$VAULT" "$(git -C "$VAULT" remote get-url origin 2>/dev/null)" <<'PY' >>"$LOG" 2>&1
import json,os,sys,re
cfg_path, rt = sys.argv[1], sys.argv[2]
vault = sys.argv[3] if len(sys.argv) > 3 else ""
remote = sys.argv[4] if len(sys.argv) > 4 else ""

def guess_ship():
    """船名＝真相源下唯一的船名子目录名（仓根下有「昌汇688」这类目录），不是仓根名。"""
    if not vault:
        return ""
    subs = [d for d in os.listdir(vault)
            if os.path.isdir(os.path.join(vault, d)) and not d.startswith(".")
            and d not in ("skills", "community", "assets", "docs", "ops", "agents")]
    cn = [d for d in subs if re.search(r"[\u4e00-\u9fa5]", d)
          and not re.search(r"报告|索引|复盘|交接|手册|规范", d)]
    # 天然会有「<船名>」「<船名>进出港报告」这类兄弟目录，按最短名取船名本体
    cn.sort(key=len)
    return cn[0] if cn else ""

def guess_accounts():
    """从真相源 01-平台与账号.md 的 `姓名（角色）` 表回填，读不到就留空。"""
    out = {"船长": "", "大副": "", "轮机长": ""}
    f = os.path.join(vault, "01-平台与账号.md")
    if not os.path.exists(f):
        return out
    txt = open(f, encoding="utf-8").read()
    for m in re.finditer(r"([\u4e00-\u9fa5]{2,4})\s*[（(]\s*(船长|大副|轮机长)\s*[)）]", txt):
        name, role = m.group(1), m.group(2)
        if role in out and not out[role]:
            out[role] = name
    return out

def guess_community():
    """按私有仓 remote 的父级路径推同名共建仓（不写死账号名）。"""
    r = (remote or "").strip()
    if "/" not in r:
        return ""
    return r.rsplit("/", 1)[0] + "/ship-dispatch-community.git"

base = {
  "ship": guess_ship(),
  "accounts": guess_accounts(),
  "captcha_url": "https://hytx.cjris.com.cn:8085/DataOperate/Verify_code.ashx",
  "login_url": "https://hytx.cjris.com.cn:8085/webpages/ulogin.html",
  "timeouts": {"voyage_plan_s": 480, "selfcheck_s": 300, "meeting_s": 180},
  "runtime_files": {"tabs": "tabs.json", "cfgs": "cfgs/", "inject": "inject/"},
  "community_url": guess_community()
}
# 已存在的空字段也补齐（只填空值，不覆盖人工改动）
def backfill(d):
    ch = False
    if not d.get("ship"): d["ship"] = base["ship"]; ch = True
    if not d.get("community_url"): d["community_url"] = base["community_url"]; ch = True
    acc = d.setdefault("accounts", {})
    for k, v in base["accounts"].items():
        if v and not acc.get(k):
            acc[k] = v; ch = True
    return ch
created = False
if not os.path.exists(cfg_path):
    os.makedirs(os.path.dirname(cfg_path), exist_ok=True)
    json.dump(base, open(cfg_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    created = True
    data = base
else:
    try:
        data = json.load(open(cfg_path, encoding="utf-8"))
    except Exception:
        print("BADJSON")
        sys.exit(3)
    filled = False
    def merge(d, b):
        changed = False
        for k, v in b.items():
            if k not in d:
                d[k] = v; changed = True
            elif isinstance(v, dict) and isinstance(d[k], dict):
                changed = merge(d[k], v) or changed
        return changed
    filled = merge(data, base)
    filled = backfill(data) or filled
    if filled:
        json.dump(data, open(cfg_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("FILLED" if filled else "OK")
    sys.exit(0)
print("CREATED")
PY
  local rc=$?
  case "$rc" in
    0) if grep -q CREATED "$LOG"; then rb ".runtime/config.json 缺失 → 已按基准模板生成"; else ok ".runtime/config.json 在位（缺失字段已自动补默认值）"; fi ;;
    3) blk ".runtime/config.json 格式损坏（JSON 解析失败）——修好再开工"; FAIL=1 ;;
    *) blk ".runtime/config.json 校验异常"; FAIL=1 ;;
  esac
  mkdir -p "$RT/cfgs" "$RT/inject" 2>/dev/null
}

# ---------- ⑤ 坑库索引 ----------
step_index(){
  [ "$NO_INDEX" = "1" ] && { warn "按参数跳过坑库索引校验"; return; }
  local G=""
  for p in "$SHIP_DIR"/skills/*/scripts/pitfall_index_guard.py "$SKILLS"/skills/*/scripts/pitfall_index_guard.py; do
    [ -f "$p" ] && { G="$p"; break; }
  done
  if [ -z "$G" ]; then warn "未找到 pitfall_index_guard.py，跳过索引校验"; return; fi
  # 清掉外层（如 preflight_gate selftest）可能遗留的仓路径变量，否则索引闸会去校验临时仓
  if ( cd "$VAULT" && env -u PFG_VAULT -u PFG_COMMUNITY -u PFG_LOGDIR python3 "$G" ) >>"$LOG" 2>&1; then ok "坑库索引一致性通过"; else
    blk "坑库索引不一致（条数/篇数/索引对不上）——修好再开工，否则推不出去"
    FAIL=1
  fi
}

# ---------- ⑥ CDP 与标签 ----------
step_browser(){
  local v list n
  v=$(curl -s --max-time 3 http://127.0.0.1:9222/json/version 2>/dev/null || true)
  if [ -z "$v" ]; then warn "CDP 9222 未就绪（浏览器未起）——登录前需先拉起 Chrome"; return; fi
  list=$(curl -s --max-time 3 http://127.0.0.1:9222/json/list 2>/dev/null || echo "[]")
  n=$(printf '%s' "$list" | python3 -c 'import json,sys
try: print(len([t for t in json.load(sys.stdin) if t.get("type")=="page"]))
except Exception: print(0)' 2>/dev/null)
  if [ -f "$RT/tabs.json" ]; then
    ok "CDP 就绪（page 标签 $n 个）；tabs.json 在位（仍须逐号回读 token，重置后必重登）"
  else
    warn "CDP 就绪（page 标签 $n 个）；tabs.json 缺失 → 需按账号重新登录并回写 .runtime/tabs.json"
  fi
}

run_all(){
  step_rt; step_vault; step_community; step_config; step_index; step_browser
  if [ "$FAIL" != "0" ]; then say "  [BLOCK] 环境未就绪，禁止动单；日志：$LOG"; exit 1; fi
  say "  [OK] 环境就绪可开单（日志：$LOG）"
  exit 0
}

# ---------- selftest ----------
selftest(){
  local T="/tmp/_envsc_$$"
  rm -rf "$T"; mkdir -p "$T/vault/某船" "$T/rt"
  : > "$T/vault/某船/00-规则总纲.md"
  git -C "$T/vault" init -q
  git -C "$T/vault" config user.email st@example.com
  git -C "$T/vault" config user.name st
  git -C "$T/vault" add -A && git -C "$T/vault" commit -q -m init
  local out rc
  out=$(ENVSC_VAULT="$T/vault" ENVSC_NO_LINK=1 bash "$0" --no-pull --no-index 2>&1); rc=$?
  echo "$out" | grep -q "运行时落点就绪" && echo "  ok  场景1 运行时目录就位" || { echo "  ng  场景1"; rm -rf "$T"; return 1; }
  echo "$out" | grep -q "config.json 缺失" && echo "  ok  场景2 配置缺失即生成" || { echo "  ng  场景2"; rm -rf "$T"; return 1; }
  [ -f "$T/vault/.runtime/config.json" ] && echo "  ok  场景3 配置落到 .runtime（非 /tmp）" || { echo "  ng  场景3"; rm -rf "$T"; return 1; }
  [ "$rc" = "0" ] && echo "  ok  场景4 无拉离线也放行（结构完整）" || { echo "  ng  场景4 rc=$rc"; rm -rf "$T"; return 1; }
  echo '{"broken":' > "$T/vault/.runtime/config.json"
  out=$(ENVSC_VAULT="$T/vault" ENVSC_NO_LINK=1 bash "$0" --no-pull --no-index 2>&1); rc=$?
  { [ "$rc" = "1" ] && echo "$out" | grep -q "格式损坏"; } && echo "  ok  场景5 配置损坏即阻断" || { echo "  ng  场景5 rc=$rc"; rm -rf "$T"; return 1; }
  # 场景6：私有仓本体就在 $WS/<仓名> 时禁在仓内自指建链（2026-12-31 自指链让 gen_desens 取错路径、内容级比对失效）
  local W="$T/ws"
  mkdir -p "$W/某船"; : > "$W/某船/00-规则总纲.md"
  git -C "$W/某船" init -q; git -C "$W/某船" config user.email st@example.com; git -C "$W/某船" config user.name st
  git -C "$W/某船" add -A && git -C "$W/某船" commit -q -m init
  out=$(ENVSC_VAULT="$W/某船" ENVSC_WS="$W" ENVSC_NO_LINK=0 bash "$0" --no-pull --no-index 2>&1); rc=$?
  { echo "$out" | grep -q "私有仓本体就在"; [ ! -e "$W/某船/某船" ]; } && echo "  ok  场景6 本体在 WS 下禁自指建链" || { echo "  ng  场景6 rc=$rc 自指链存在=$([ -e "$W/某船/某船" ] && echo 是 || echo 否)"; rm -rf "$T"; return 1; }
  rm -rf "$T"
  echo "=== env_selfcheck selftest 全绿 ==="
  return 0
}

if [ "${1:-}" = "selftest" ]; then selftest; exit $?; fi
run_all
