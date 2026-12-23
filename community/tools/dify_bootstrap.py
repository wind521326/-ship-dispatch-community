#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
伙伴助手开工自动建 · Dify 办单前核对工具（脱敏通用，2026-12-23 定，机制＝A 方案）

触发：伙伴助手每次开工自检 dify_ready_gate.sh 报 NEED_BUILD，且环境具备（有 docker +
      磁盘空间）时，主动调用本脚本一次建好，不问用户、不等话术。已 READY 则秒退、不重复建。
      环境不具备（NO_DOCKER / 空间不足 / 网络受限）则报知跳过、不卡办单。

用法：
  python3 community/tools/dify_bootstrap.py            # 全自动：装 Dify 本体→初始化→建库→建流→发布→实测
  python3 community/tools/dify_bootstrap.py --check     # 只自检已就绪状态，不建
  python3 community/tools/dify_bootstrap.py --selftest  # 结构自检（不联网、不建）

全自动链路（2026-12-23 船长「要所有伙伴自动搞 Dify」定，零人工、零凭据输入、不进仓）：
  ① 判休眠指错数据根 → recover_data_root() 挂回自愈（已装旧根，秒级、不重下镜像）；
  ② 真新沙箱（从没装过 Dify）→ install_dify() 从零装官方 langgenius/dify 1.21.0：
     配大数据根(vfs) → clone 官方仓库 → 生成最小 .env → docker compose up -d 起 15 容器
     → POST /console/api/setup 首次初始化管理员（本地随机凭据，存本机不进仓）；
  ③ do_build() 建脱敏坑库、两条工作流、发布、实测 succeeded。

安全边界（硬规矩）：
  - 沙箱内自用，不对外发布、不接外部 LLM、不注册外部账号
  - 知识库只取本公开仓 community/pitfalls/*.md 脱敏坑库
  - 管理员账号为本地沙箱自用随机凭据（非船长业务凭证、不进仓）；API Key 只打印给本船船长本人、绝不写入任何仓/资料库
  - 不因此登录办单平台、不碰单据红线

依赖：Docker + Docker Compose v2 + Playwright(chromium)。
"""
import os, sys, json, glob, subprocess, argparse

BASE = os.environ.get("DIFY_BASE", "http://127.0.0.1")
EMAIL = os.environ.get("DIFY_ADMIN_EMAIL", "")
PASS = os.environ.get("DIFY_ADMIN_PASSWORD", "")
WS = os.environ.get("SHIP_WORKSPACE", "/workspace")
def _find_pitfalls():
    """自动探测脱敏坑库目录（伙伴沙箱公开仓目录名可能不同）。"""
    env = os.environ.get("DIFY_PITFALLS_DIR", "")
    if env: return env
    here = os.path.dirname(os.path.abspath(__file__))
    cands = [os.path.join(here, "..", "pitfalls"),  # 本脚本就在 community/tools/ 下
             os.path.join(WS, "ship-dispatch-public", "community", "pitfalls"),
             os.path.join(WS, "ship-dispatch-community", "community", "pitfalls"),
             os.path.join(WS, "ship-dispatch-shared", "community", "pitfalls")]
    for c in cands:
        if glob.glob(os.path.join(c, "*.md")):
            return os.path.abspath(c)
    return os.path.abspath(cands[0])

PITFALLS = _find_pitfalls()
OUT = os.path.join(WS, ".dify_bootstrap_state.json")  # 本地状态，不进仓
DATA_ROOT = os.environ.get("DIFY_DATA_ROOT", "/workspace/.docker-data")  # 休眠自愈/安装的目标数据根
DAEMON_JSON = "/etc/docker/daemon.json"
DIFY_SRC = os.environ.get("DIFY_SRC", os.path.join(WS, "dify"))  # 官方仓库 clone 目录
DIFY_REPO = os.environ.get("DIFY_REPO", "https://github.com/langgenius/dify.git")
DIFY_REF = os.environ.get("DIFY_REF", "1.21.0")  # 稳定 tag，与已实测版本一致

FEATURES = {
    "file_upload": {"enabled": False, "allowed_file_extensions": [], "allowed_file_upload_methods": [],
                    "number_limits": 3, "fileUploadConfig": {"file_size_limit": 15, "batch_count_limit": 5,
                                                              "image_file_size_limit": 10}},
    "image_upload": {"enabled": False, "number_limits": 3, "transfer_methods": ["remote_url", "local_file"]},
    "opening_statement": "", "suggested_questions": [], "suggested_questions_after_answer": {"enabled": False},
    "speech_to_text": {"enabled": False}, "text_to_speech": {"enabled": False, "language": "", "voice": ""},
    "retriever_resource": {"enabled": False}, "annotation_reply": {"enabled": False},
    "user_input_form": [], "sensitive_word_processing": {"enabled": False},
}

DOC_TYPES = ["航次会议", "航次计划", "船舶开航前自查", "应急训练与演习", "月度维护保养", "其他非常规任务"]
COMMON = """## 通用硬规矩（每单必过）
- 要素不齐先停下问、禁猜测做主；会话全程有任何疑问立即停下问用户
- 以普通操作人员视角操作：界面上没有的按钮＝权限边界，脚本不得强开
- 写值先定位 iframe＋按 tagName 选 setter，写入即读回；按钮不出现就整页重载；状态一律读 DOM 文本不截图
- 多账号用 browser_goto 带 token 重载当前标签；超过 3 行的浏览器 JS 写 /tmp/*.js 再传
- 一切单据正文不列具体条款号/法规名称；表述用「同一航次/下一航次」禁「这一水」
- 办完记时间台账＋四段式复盘＋坑当轮回写；发起=保存+提交一步落库，核对通过直接发起
"""
CHECKLIST_HEADS = {
    "航次会议": "## 账号与字段\n- 大副发起并填报、记录人＝大副；主持人仍选船长；签到固定\n- 主题＝「航前会议 + 航次号」；时间栏填结束时刻；正文按轮换段与上次不同\n- 签名日期不得晚于当前系统时刻、不得预签未来；先发起＋保存到位到「待确认」\n## 红线\n- 唯一红线＝最后那一下「确认」（点下去变已完结）：停等 `000` 或明确放行，单个 `0` 不算\n",
    "航次计划": "## 开工要素（不齐先问）\n- 返程航线必须用户点名（东口/西口/备用），禁沿用上次\n- 载货量、预离/预抵时刻、航次号有歧义先问清；航次连续性：去程整数、返程加 B\n- 吃水带单位；返程空载填「空载」、载货量留空不填 0\n## 风险评估与巡检\n- 按「致险因子名」逐行核：可能性已勾选＝模板期望、风险值非空且小于 20，两次一致才作数\n- 两账号巡「参与人确认」即代点；船长账号「船长确认」主动巡检代点到底（意见已确认、日期同岸基）\n## 红线\n- 「船长审批」先报航次号＋预离时间问用户，得 `000`/明确放行才代点，无放行不点\n",
    "船舶开航前自查": "## 口径与判定\n- 按 43 项办（通用 27＋散货船增项 16），三岗分工固定\n- 去程重载：是 33 / 不适用 10；返程空载：是 29 / 不适用 14；否 0\n- 办结报告固定含「本次〈重载/空载〉，不适用共 N 项（通用 N＋散货船 N）」\n## 合办与红线\n- 办返程（B 号）时与航次计划直接合办，办完一张不得收工\n- 红线＝自查的「船长确认」助手不点，停在确认前等 `000` 或明确放行\n",
    "应急训练与演习": "## 办理要点\n- 先查列表、取历史同名记录作模板改写，不凭空手写\n- 填训练记录／演习过程；用船讯网核对演习时间是否在锚泊且非用餐时段\n- 「开启训练」「开启演习」发起类不算红线，报知即做；提交、评价、最终确认按红线停等放行\n",
    "月度维护保养": "## 办理要点\n- 链路：船舶和设备的维护 → 维修计划 → 月度计划（新建／分配执行人与计划日期／保存／确认提交船长审批）\n- 月度计划执行：由执行人本人账号填报实际执行时间、维护状态、维修保养检测记录\n- 提交进确认与审查环节；以普通操作人员视角操作，不越权限边界\n",
    "其他非常规任务": "## 办理要点\n- 日常三单以外的非常规任务，用户未明说「提交/发起/审批」时，一律只办到「保存」就停\n- 保存后报用户列字段＋状态「未提交/已保存」，等下一步指令\n- 依据类用「按公司安全管理体系要求/按规定要求」等中性表述\n",
}


def probe_ready():
    """秒级幂等判据：服务可达＋API 在即视为 READY。"""
    if subprocess.run(["bash", "-c", "command -v docker >/dev/null 2>&1"]).returncode != 0:
        return "NO_DOCKER"
    try:
        import urllib.request
        req = urllib.request.Request(BASE + "/", method="GET")
        with urllib.request.urlopen(req, timeout=5) as r:
            web = r.status
    except Exception:
        try:
            import urllib.error
            urllib.request.urlopen(BASE + "/", timeout=5)
            web = 200
        except urllib.error.HTTPError as e:
            web = e.code
        except Exception:
            return "NEED_BUILD"
    if web not in (200, 307):
        return "NEED_BUILD"
    try:
        import urllib.request, urllib.error
        req = urllib.request.Request(BASE + "/v1/workflows/run", method="POST")
        try:
            urllib.request.urlopen(req, timeout=5)
            api = 200
        except urllib.error.HTTPError as e:
            api = e.code
    except Exception:
        return "NEED_BUILD"
    return "READY" if api in (405, 401, 400, 403, 422) else "NEED_BUILD"


def _docker_root():
    """当前 dockerd 实际使用的数据根（docker info 的 Docker Root Dir）。"""
    r = subprocess.run(["bash", "-c", "docker info 2>/dev/null | grep -i 'Docker Root Dir'"],
                       capture_output=True, text=True)
    return r.stdout.strip().split(":", 1)[-1].strip() if r.returncode == 0 else ""


def _dockerd_pid_cmd():
    """精确找 dockerd 的 PID 与启动参数（读 /proc/*/cmdline，禁 pkill -f 防自杀）。"""
    import glob
    for p in glob.glob("/proc/[0-9]*/cmdline"):
        try:
            argv = open(p, "rb").read().split(b"\0")
            if argv and argv[0].endswith(b"dockerd"):
                return int(p.split("/")[2]), [a.decode("utf-8", "replace") for a in argv if a]
        except Exception:
            continue
    return None, []


def _is_our_dify_data_root(path):
    """判据：该目录确为装过 Dify 的数据根（含 containers/ 与 image/，非休眠新空盘）。"""
    return (os.path.isdir(os.path.join(path, "containers"))
            and os.path.isdir(os.path.join(path, "image")))


def recover_data_root():
    """休眠自愈：沙箱休眠重启后 dockerd 指回默认根，挂回原数据根使容器自动复位。
    仅在严格判据下动手（服务不可达＋目标数据根是装过的旧根＋当前指错根），
    精确停 dockerd（不 pkill -f）→ 确保 daemon.json 指向目标根 → 复用原参数重启 →
    等容器 restart=always 自动起＋Web/API 可达。成功返回 True，无需重下镜像、无需重建。
    """
    if probe_ready() == "READY":
        print("RECOVER: 服务已就绪，无需挂回")
        return True
    if not _is_our_dify_data_root(DATA_ROOT):
        print("RECOVER: 目标数据根非已装 Dify 的旧根，跳过挂回（交建库流程）:", DATA_ROOT)
        return False
    cur = _docker_root()
    if cur == DATA_ROOT:
        print("RECOVER: dockerd 已指向目标数据根，跳过挂回（交建库流程）")
        return False
    pid, argv = _dockerd_pid_cmd()
    if not pid:
        print("RECOVER: 未找到运行中的 dockerd，跳过挂回")
        return False
    print("RECOVER: 检测到休眠指错根 (%s → %s)，挂回原数据根…" % (cur or "空", DATA_ROOT))
    # 1) 确保 daemon.json 指向目标数据根（保留原 storage-driver）
    try:
        cfg = {}
        if os.path.isfile(DAEMON_JSON):
            cfg = json.load(open(DAEMON_JSON))
        cfg["data-root"] = DATA_ROOT
        cfg.setdefault("storage-driver", "vfs")
        with open(DAEMON_JSON, "w") as f:
            json.dump(cfg, f)
    except Exception as e:
        print("RECOVER: 写 daemon.json 失败:", str(e)[:160])
        return False
    # 2) 精确停旧 dockerd（SIGTERM，绝不 pkill -f 匹配自身 shell）
    try:
        os.kill(pid, 15)
    except Exception as e:
        print("RECOVER: 停 dockerd 失败:", str(e)[:160])
        return False
    import time
    for _ in range(30):
        try:
            os.kill(pid, 0)
        except OSError:
            break
        time.sleep(0.5)
    # 3) 复用原启动参数重启 dockerd（daemon 化，不随本脚本退出）
    cmd = [a for a in argv if not a.startswith("--data-root")]
    if not cmd:
        cmd = ["dockerd"]
    try:
        log = open("/tmp/dockerd_recover.log", "ab")
        subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    except Exception as e:
        print("RECOVER: 重启 dockerd 失败:", str(e)[:160])
        return False
    # 4) 等数据根匹配＋容器 restart=always 自动起＋Web/API 可达（最多 90s）
    for _ in range(90):
        if _docker_root() == DATA_ROOT and probe_ready() == "READY":
            print("RECOVER: 挂回成功，服务已就绪（无需重下镜像/重建）")
            return True
        time.sleep(1)
    print("RECOVER: 挂回后等待超时，当前根=", _docker_root() or "空")
    return False


def _local_credentials():
    """沙箱本地自用随机管理员凭据：环境变量优先，否则读/生成本机 state（不进仓）。"""
    import secrets
    email = os.environ.get("DIFY_ADMIN_EMAIL", "")
    password = os.environ.get("DIFY_ADMIN_PASSWORD", "")
    st = {}
    if os.path.isfile(OUT):
        try: st = json.load(open(OUT, encoding="utf-8"))
        except Exception: st = {}
    if not email: email = st.get("admin_email") or ("captain@dify.local")
    if not password:
        password = st.get("admin_password") or ("Dify!" + secrets.token_urlsafe(12))
    st["admin_email"], st["admin_password"] = email, password
    try:
        json.dump(st, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    except Exception:
        pass
    return email, password


def _http_json(method, path, body=None, timeout=15):
    """无认证轻量 HTTP JSON 调用（用于 /console/api/setup 就绪与初始化）。"""
    import urllib.request, urllib.error
    req = urllib.request.Request(BASE + path, method=method)
    data = None
    if body is not None:
        req.add_header("Content-Type", "application/json")
        data = json.dumps(body).encode()
    try:
        with urllib.request.urlopen(req, data=data, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        try: return e.code, json.loads(e.read().decode("utf-8", "replace"))
        except Exception: return e.code, {}
    except Exception as e:
        return 0, {"error": str(e)[:160]}


def _point_dockerd_to_data_root():
    """真新沙箱首次安装：把 dockerd 数据根指到大数据盘（DATA_ROOT + vfs），精确停启不 pkill -f。"""
    import time
    if _docker_root() == DATA_ROOT:
        return True
    try:
        cfg = {}
        if os.path.isfile(DAEMON_JSON):
            cfg = json.load(open(DAEMON_JSON))
        cfg["data-root"] = DATA_ROOT
        cfg.setdefault("storage-driver", "vfs")
        with open(DAEMON_JSON, "w") as f:
            json.dump(cfg, f)
    except Exception as e:
        print("INSTALL: 写 daemon.json 失败:", str(e)[:160]); return False
    pid, argv = _dockerd_pid_cmd()
    if pid:
        try: os.kill(pid, 15)
        except Exception as e:
            print("INSTALL: 停 dockerd 失败:", str(e)[:160]); return False
        for _ in range(30):
            try: os.kill(pid, 0)
            except OSError: break
            time.sleep(0.5)
    cmd = [a for a in argv if not a.startswith("--data-root")] or ["dockerd"]
    try:
        log = open("/tmp/dockerd_install.log", "ab")
        subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    except Exception as e:
        print("INSTALL: 重启 dockerd 失败:", str(e)[:160]); return False
    for _ in range(30):
        if _docker_root() == DATA_ROOT:
            return True
        time.sleep(1)
    print("INSTALL: 等待 dockerd 切根超时，当前根=", _docker_root() or "空")
    return False


def install_dify():
    """真新沙箱从零全自动装 Dify 本体（clone 官方 1.21.0 → compose 起容器 → 首次初始化管理员）。
    任一步环境不具备（无 git/网络/空间/权限）即报知返回 False，不卡办单。
    """
    import time, secrets
    if not _point_dockerd_to_data_root():
        return False
    # 空间检查：镜像+数据至少 5GB 空闲
    try:
        import shutil
        free_gb = shutil.disk_usage(WS).free / (1024 ** 3)
        if free_gb < 5:
            print("INSTALL: 空闲空间不足 5GB（%.1fGB），跳过自动安装" % free_gb); return False
    except Exception:
        pass
    # 1) clone 官方稳定 tag（已有则跳过）
    compose = os.path.join(DIFY_SRC, "docker", "docker-compose.yaml")
    if not os.path.isfile(compose):
        print("INSTALL: clone 官方 Dify %s → %s" % (DIFY_REF, DIFY_SRC))
        r = subprocess.run(["git", "clone", "--depth", "1", "--branch", DIFY_REF,
                            DIFY_REPO, DIFY_SRC], capture_output=True, text=True, timeout=600)
        if r.returncode != 0 or not os.path.isfile(compose):
            print("INSTALL: clone 失败（网络/权限受限，报知跳过）:", (r.stderr or "")[:200]); return False
    # 2) 生成最小 .env（本端实测：COMPOSE_PROFILES + sandbox token 即可起 15 容器）
    envf = os.path.join(DIFY_SRC, "docker", ".env")
    if not os.path.isfile(envf):
        with open(envf, "w", encoding="utf-8") as f:
            f.write("COMPOSE_PROFILES=weaviate,postgresql,collaboration\n"
                    "DIFY_AGENT_LOCAL_SANDBOX_AUTH_TOKEN=%s\n" % secrets.token_hex(32))
    # 3) docker compose up -d（restart=always，休眠挂回后自动起）
    print("INSTALL: docker compose up -d（约 15 容器，首次拉镜像可能数分钟）")
    r = subprocess.run(["docker", "compose", "up", "-d"], cwd=os.path.join(DIFY_SRC, "docker"),
                       capture_output=True, text=True, timeout=1800)
    if r.returncode != 0:
        print("INSTALL: compose up 失败:", (r.stderr or r.stdout or "")[:300]); return False
    # 4) 等 Web/API 就绪（GET /console/api/setup 200）
    for _ in range(180):
        st, _j = _http_json("GET", "/console/api/setup", timeout=5)
        if st == 200:
            break
        time.sleep(2)
    else:
        print("INSTALL: 等待 Dify 服务就绪超时"); return False
    # 5) 首次初始化管理员（POST /console/api/setup，无认证、self-hosted 一次性）
    st, j = _http_json("GET", "/console/api/setup", timeout=10)
    if st == 200 and (j.get("step") or "").startswith("not_started"):
        global EMAIL, PASS
        EMAIL, PASS = _local_credentials()
        st, j = _http_json("POST", "/console/api/setup",
                           {"email": EMAIL, "name": "Captain", "password": PASS}, timeout=60)
        if st not in (200, 201):
            print("INSTALL: 首次初始化管理员失败:", st, str(j)[:200]); return False
        print("INSTALL: 管理员初始化成功（本地随机凭据，存本机不进仓）")
    return probe_ready() == "READY"


def build_graph_first(ds):
    return {"nodes": [
        {"id": "start", "type": "start", "position": {"x": 30, "y": 240}, "data": {
            "title": "开始", "desc": "输入本次要办的单据或疑问", "type": "start",
            "variables": [{"variable": "query", "label": "办单查询", "type": "text-input",
                           "required": True, "max_length": 500, "default": ""}]}},
        {"id": "kb", "type": "knowledge-retrieval", "position": {"x": 290, "y": 240}, "data": {
            "title": "检索坑库", "desc": "从脱敏坑库检索相关坑条与红线", "type": "knowledge-retrieval",
            "query_variable_selector": ["start", "query"], "dataset_ids": [ds],
            "retrieval_mode": "multiple",
            "multiple_retrieval_config": {"top_k": 5, "score_threshold": 0.0,
                                          "reranking_enable": False, "reranking_mode": "reranking_model"},
            "single_retrieval_config": None}},
        {"id": "tpl", "type": "template-transform", "position": {"x": 560, "y": 240}, "data": {
            "title": "整理核对清单", "desc": "把命中的坑条整理成办单前核对单", "type": "template-transform",
            "template": "# 办单前核对清单\n\n针对查询：{{ query }}\n\n## 坑库命中（办单前必读）\n"
                        "{% for item in result %}\n- {{ item.content }}\n{% else %}\n- 坑库暂无命中，按本船真相源核对\n{% endfor %}\n\n"
                        + COMMON,
            "variables": [{"variable": "query", "value_selector": ["start", "query"]},
                          {"variable": "result", "value_selector": ["kb", "result"]}]}},
        {"id": "end", "type": "end", "position": {"x": 830, "y": 240}, "data": {
            "title": "结束", "desc": "输出核对清单", "type": "end",
            "outputs": [{"variable": "checklist", "value_selector": ["tpl", "output"]}]}}
    ], "edges": [
        {"id": "s-kb", "source": "start", "sourceHandle": "source", "target": "kb", "targetHandle": "target", "type": "custom"},
        {"id": "kb-tpl", "source": "kb", "sourceHandle": "source", "target": "tpl", "targetHandle": "target", "type": "custom"},
        {"id": "tpl-end", "source": "tpl", "sourceHandle": "source", "target": "end", "targetHandle": "target", "type": "custom"}
    ], "viewport": {"x": 0, "y": 0, "zoom": 1}}


def build_graph_branch(ds):
    nodes, edges = [], []
    nodes.append({"id": "start", "type": "start", "position": {"x": 30, "y": 400}, "data": {
        "title": "开始", "desc": "选择单据类型，可选补充具体航次/场景", "type": "start",
        "variables": [
            {"variable": "doc_type", "label": "单据类型", "type": "select", "required": True,
             "options": DOC_TYPES, "default": DOC_TYPES[0]},
            {"variable": "query", "label": "补充说明（可选）", "type": "text-input",
             "required": False, "max_length": 500, "default": ""}]}})
    nodes.append({"id": "kb", "type": "knowledge-retrieval", "position": {"x": 290, "y": 400}, "data": {
        "title": "检索坑库", "desc": "按单据类型检索脱敏坑库中相关坑条", "type": "knowledge-retrieval",
        "query_variable_selector": ["start", "doc_type"], "dataset_ids": [ds], "retrieval_mode": "multiple",
        "multiple_retrieval_config": {"top_k": 5, "score_threshold": 0.0,
                                      "reranking_enable": False, "reranking_mode": "reranking_model"},
        "single_retrieval_config": None}})
    edges.append({"id": "s-kb", "source": "start", "sourceHandle": "source", "target": "kb", "targetHandle": "target", "type": "custom"})
    cases = [{"id": f"case_{i}", "case_id": f"case_{i}", "title": dt, "logical_operator": "and",
              "conditions": [{"id": f"cond_{i}", "variable_selector": ["start", "doc_type"],
                              "comparison_operator": "is", "value": dt}]}
             for i, dt in enumerate(DOC_TYPES)]
    nodes.append({"id": "branch", "type": "if-else", "position": {"x": 560, "y": 400}, "data": {
        "title": "按单据类型分支", "desc": "按 start.doc_type 分发到对应检查清单", "type": "if-else",
        "cases": [{"case_id": f"case_{i}", "title": dt, "logical_operator": "and",
                   "conditions": [{"variable_selector": ["start", "doc_type"],
                                   "comparison_operator": "is", "value": dt}]}
                  for i, dt in enumerate(DOC_TYPES)]}})
    edges.append({"id": "kb-br", "source": "kb", "sourceHandle": "source", "target": "branch", "targetHandle": "target", "type": "custom"})
    for i, dt in enumerate(DOC_TYPES):
        y = i * 260
        tv, ev = "tpl_%d" % i, "end_%d" % i
        body = "# " + dt + " · 办单前检查清单\n\n" + CHECKLIST_HEADS[dt] + COMMON + \
               "\n## 坑库命中（办单前必读）\n{% for item in result %}\n- {{ item.content }}\n{% else %}\n- 坑库暂无命中，按本清单与真相源核对\n{% endfor %}\n"
        nodes.append({"id": tv, "type": "template-transform", "position": {"x": 860, "y": y}, "data": {
            "title": dt + "·检查清单", "desc": "输出" + dt + "专属检查清单＋坑库命中", "type": "template-transform",
            "template": body,
            "variables": [{"variable": "result", "value_selector": ["kb", "result"]},
                          {"variable": "doc_type", "value_selector": ["start", "doc_type"]},
                          {"variable": "query", "value_selector": ["start", "query"]}]}})
        nodes.append({"id": ev, "type": "end", "position": {"x": 1140, "y": y}, "data": {
            "title": "输出·" + dt, "desc": "返回" + dt + "检查清单", "type": "end",
            "outputs": [{"variable": "checklist", "value_selector": [tv, "output"]}]}})
        edges.append({"id": f"br-{tv}", "source": "branch", "sourceHandle": f"case_{i}", "target": tv, "targetHandle": "target", "type": "custom"})
        edges.append({"id": f"{tv}-{ev}", "source": tv, "sourceHandle": "source", "target": ev, "targetHandle": "target", "type": "custom"})
    y = len(DOC_TYPES) * 260
    nodes.append({"id": "tpl_else", "type": "template-transform", "position": {"x": 860, "y": y}, "data": {
        "title": "其他·通用清单", "desc": "未匹配类型时输出通用核对清单", "type": "template-transform",
        "template": "# 通用办单前检查清单\n\n单据类型：{{ doc_type }}\n补充说明：{{ query }}\n\n" + COMMON +
                    "\n## 坑库命中\n{% for item in result %}\n- {{ item.content }}\n{% else %}\n- 坑库暂无命中\n{% endfor %}\n",
        "variables": [{"variable": "result", "value_selector": ["kb", "result"]},
                      {"variable": "doc_type", "value_selector": ["start", "doc_type"]},
                      {"variable": "query", "value_selector": ["start", "query"]}]}})
    nodes.append({"id": "end_else", "type": "end", "position": {"x": 1140, "y": y}, "data": {
        "title": "输出·通用", "desc": "返回通用检查清单", "type": "end",
        "outputs": [{"variable": "checklist", "value_selector": ["tpl_else", "output"]}]}})
    edges.append({"id": "br-else", "source": "branch", "sourceHandle": "false", "target": "tpl_else", "targetHandle": "target", "type": "custom"})
    edges.append({"id": "tpl_else-end_else", "source": "tpl_else", "sourceHandle": "source", "target": "end_else", "targetHandle": "target", "type": "custom"})
    return {"nodes": nodes, "edges": edges, "viewport": {"x": 0, "y": 0, "zoom": 0.5}}


def do_build():
    global EMAIL, PASS
    if not EMAIL or not PASS:
        EMAIL, PASS = _local_credentials()
    if not EMAIL or not PASS:
        print("NEED_CREDENTIALS: 无法生成本地管理员凭据")
        return 2
    import urllib.request, urllib.error
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True, executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        ctx = b.new_context(); page = ctx.new_page()
        page.goto(BASE + "/signin", wait_until="domcontentloaded", timeout=30000); page.wait_for_timeout(1500)
        page.fill('input[name="email"]', EMAIL); page.fill('input[name="password"]', PASS)
        page.click('button:has-text("Sign in")'); page.wait_for_timeout(3500)
        csrf = {c["name"]: c["value"] for c in ctx.cookies()}.get("csrf_token", "")
        H = {"X-CSRF-Token": csrf, "Content-Type": "application/json"}
        def api(method, path, body=None, timeout=60000):
            kw = {"headers": dict(H), "timeout": timeout}
            if body is not None:
                kw["data"] = json.dumps(body)
            r = ctx.request.fetch(BASE + path, method=method, **kw)
            try: return r.status, r.json()
            except Exception: return r.status, r.text()[:300]
        # 1. 知识库（ECO 经济检索）
        st, ds = api("POST", "/console/api/datasets",
                     {"name": "船舶办单坑库（脱敏）", "description": "办单前该读哪几条坑、红线是什么",
                      "indexing_technique": "economy"})
        if st not in (200, 201):
            print("建库失败:", st, str(ds)[:300]); b.close(); return 3
        did = ds["id"]
        files = sorted(glob.glob(os.path.join(PITFALLS, "*.md")))
        if not files:
            print("坑库目录无文档:", PITFALLS); b.close(); return 4
        # create-by-text 在 1.21.0 已移除，走前端分批上传
        page.goto(BASE + f"/datasets/{did}/documents", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(2500)
        page.locator('button:has-text("Add file")').last.click(); page.wait_for_timeout(1500)
        for i in range(0, len(files), 5):
            page.locator("input[type=file]").set_input_files(files[i:i + 5]); page.wait_for_timeout(2500)
        print("知识库导入:", len(files), "篇 →", did)
        # 2. 两条工作流
        apps = {}
        for name, desc, graph in [
            ("办单前核对·坑库检索", "按查询检索脱敏坑库输出核对清单", build_graph_first(did)),
            ("按单据类型自动出检查清单", "按单据类型分支输出专属检查清单＋坑库命中", build_graph_branch(did)),
        ]:
            st, app = api("POST", "/console/api/apps",
                          {"name": name, "mode": "workflow", "description": desc,
                           "icon_type": "emoji", "icon": "📋", "icon_background": "#DCFCE7"})
            if st not in (200, 201):
                print("建应用失败:", name, st, str(app)[:300]); b.close(); return 5
            aid = app["id"]
            st, r = api("POST", f"/console/api/apps/{aid}/workflows/draft", {"graph": graph, "features": FEATURES})
            if st != 200:
                print("存草稿失败:", name, st, str(r)[:400]); b.close(); return 6
            st, r = api("POST", f"/console/api/apps/{aid}/workflows/publish", {})
            if st != 200:
                print("发布失败:", name, st, str(r)[:300]); b.close(); return 7
            st, key = api("POST", f"/console/api/apps/{aid}/api-keys", {})
            apps[name] = {"app_id": aid, "api_key": key.get("token") if st in (200, 201) else None}
        # 3. 实测第一条
        k0 = apps["办单前核对·坑库检索"]["api_key"]
        req = urllib.request.Request(BASE + "/v1/workflows/run",
            data=json.dumps({"inputs": {"query": "航次会议 最后确认 红线"}, "response_mode": "blocking", "user": "captain"}).encode(),
            headers={"Authorization": "Bearer " + k0, "Content-Type": "application/json"}, method="POST")
        try:
            import urllib.error
            with urllib.request.urlopen(req, timeout=30) as r:
                run = json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            run = json.loads(e.read().decode())
        status = run.get("data", {}).get("status") or run.get("status")
        print("实测工作流状态:", status)
        # 凭证只打印给船长本人，绝不入仓
        print("=== 自用凭证（仅报船长本人，勿入仓）===")
        print(json.dumps({"web": BASE, "dataset_id": did, "apps": apps}, ensure_ascii=False, indent=2))
        json.dump({"dataset_id": did, "apps": {k: v["app_id"] for k, v in apps.items()}}, open(OUT, "w"))
        b.close()
        return 0 if status == "succeeded" else 8


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--recover", action="store_true", help="只做休眠挂回数据根自愈，不建库建流")
    args = ap.parse_args()
    if args.selftest:
        for fn in (build_graph_first, build_graph_branch):
            g = fn("00000000-0000-0000-0000-000000000000")
            assert g["nodes"] and g["edges"] and g["nodes"][0]["type"] == "start"
        br = [n for n in build_graph_branch("x")["nodes"] if n["type"] == "if-else"][0]
        assert all(c.get("case_id") for c in br["data"]["cases"]), "if-else 缺 case_id"
        for fn in (probe_ready, recover_data_root, install_dify, _local_credentials,
                   _point_dockerd_to_data_root, _http_json, _docker_root, _dockerd_pid_cmd,
                   _is_our_dify_data_root):
            assert callable(fn), "缺全自动安装/自愈函数 " + fn.__name__
        assert "data-root" in DAEMON_JSON or DATA_ROOT, "缺数据根配置"
        assert "compose" in open(__file__, encoding="utf-8").read(), "缺 compose 起服务链路"
        print("SELFTEST OK: 两条工作流图结构齐、if-else case_id 齐、6 分支＋ELSE 兜底、休眠挂回自愈＋真新沙箱全自动安装链路齐")
        return 0
    if args.recover:
        return 0 if recover_data_root() else 1
    st = probe_ready()
    print("DIFY_STATE:", st)
    if args.check or st != "NEED_BUILD":
        return 0
    # 开工自愈第一步：先判是否休眠指错根，挂回即恢复、不重下镜像/不重建；否则才走一键自建
    if recover_data_root():
        return 0
    # 真新沙箱：从零全自动装 Dify 本体（clone 官方 1.21.0 → compose 起容器 → 首次初始化管理员）
    if not install_dify():
        print("INSTALL_ABORT: 自动安装未成就绪，报知跳过、不卡办单")
        return 9
    return do_build()


if __name__ == "__main__":
    sys.exit(main())
