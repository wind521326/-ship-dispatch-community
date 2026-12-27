# 照公开仓自建一份「Dify 办单前核对工具」（脱敏通用·照着做就能装）

> 给谁用：所有造飞轮伙伴。
> **触发方式（2026-12-23 用户选 A 定）**：伙伴助手**开工自检自动建、不等话术**——`update.sh pull` 挂 `dify_ready_gate.sh` 报三态，`NEED_BUILD` 且环境具备即按 `community/tools/dify_bootstrap.py` 一键建好、实测 succeeded，已 READY 秒退，环境不具备则报知跳过、不卡办单；详见 `community/onboarding-and-backup.md` 四·补节。下面步骤是**装配说明书本体**，供一键工具执行与人工核验/排障对照。
> 解决什么：本仓 `skills/ship-platform-guide/SKILL.md` 的「Dify 沙箱自用工具」一节已给出**图纸**（两条工作流结构、调用模板、三处工具坑），本仓 `community/pitfalls/*.md` 是**弹药**（脱敏坑库）。这份是**装配说明书**，`community/tools/dify_bootstrap.py` 是**一键自动建工具**，四者闭环。
> 定位与边界：**沙箱内自用**，不对外发布、不接外部 LLM、不注册外部账号；知识库只取本公开仓脱敏坑库；管理员账号与 API Key **只报本船船长本人、绝不进仓**。

## 一、装 Dify（成熟开源方案，别自己硬写）

1. **全自动（默认，伙伴零操作）**：办单开工门第⑤步 `dify_bootstrap.py --autobuild` 在真新沙箱会一键走完本节全部步骤——配大数据根(vfs)→clone `langgenius/dify` 1.21.0→生成最小 `.env`→`docker compose up -d` 起 15 容器→本地随机凭据 `POST /console/api/setup` 初始化管理员→建库建流发布实测，全程不需要人工设凭据、不进仓；仅需手工时按下面 2~3 步操作。走 GitHub 连接器搜 `langgenius/dify`（★16 万+，选 `1.21.0` 稳定 tag），按官方 `docker/docker-compose.yaml` 起服务（约 15 个容器，Docker Compose 一键拉起）。
2. **磁盘坑**：默认 Docker 盘常只有几 GB，装完镜像就满。先把 `data-root` 迁到空间大的目录（如 `/workspace/.docker-data`），`daemon.json` 配 `"data-root": "<大数据盘目录>"` 后重启 dockerd；小盘/受限文件系统若 overlay2 异常可改 `"storage-driver": "vfs"`（慢但稳）。**沙箱休眠恢复后 dockerd 可能指回默认根**——`community/tools/dify_bootstrap.py` 的 `recover_data_root()` 已自动处理：严格判「服务不可达＋目标根是装过的旧根＋当前指错根」后，精确停旧 dockerd（禁 `pkill -f` 防自杀）→ 确保 `daemon.json` 指向旧根 → 复用原参数重启 → 容器 `restart=always` 自动起，**秒级挂回、不重下镜像、不重建**；15 容器 Up、`docker-api-1` healthy 为就绪判据。也可单独 `python3 community/tools/dify_bootstrap.py --recover` 只做挂回。
3. 前端登录管理员（自设邮箱/密码）：Dify 登录走 RSA 加密，直接 POST 明文密码会失败；用 Playwright 打开 `/signin` 填表点 Sign in 最省事，登录后从 cookie 取 `csrf_token`。

## 二、建知识库并导入脱敏坑库

1. 控制台 API 用 `X-CSRF-Token: <csrf_token>` 头（**拒绝 `app-` 开头的 Service API Key**）。
2. 新建知识库，检索模式选 **ECO 经济检索**（倒排索引、零外部模型即可中文关键词命中）。
3. 把本公开仓 `community/pitfalls/` 下全部脱敏坑库文档分批上传进去，确认每篇状态 `Available`、中文检索能命中。记下数据集 ID `<DATASET_ID>`。

## 三、建两条已发布工作流

节点图（都只收录成节点、不接 LLM）：

| 应用 | 结构 |
|---|---|
| ① 办单前核对·坑库检索 | `start(query)` → `knowledge-retrieval` → `template-transform` → `end` |
| ② 按单据类型自动出检查清单 | `start(doc_type 单选 + query)` → `knowledge-retrieval` → `if-else` 6 分支＋ELSE 兜底 → 各分支 `template-transform`（本船检查清单＋坑库命中）→ `end` |

② 的 6 类 `doc_type`：`航次会议／航次计划／船舶开航前自查／应急训练与演习／月度维护保养／其他非常规任务`。各分支检查清单正文按**本船真相源**填（本仓只给结构与避坑，不含任何具体船舶口径）。

建流要点（控制台 API：`POST /console/api/apps` 建应用 → `POST /console/api/apps/<APP_ID>/workflows/draft` 存草稿 → `POST .../workflows/publish` 发布 → `POST .../api-keys` 生成 Key）：

- **`if-else` 的 `data.cases[]` 必填 `case_id`**（不是 `id`）；edges 的 `sourceHandle` 用对应 `case_id`，ELSE 分支用 `false`。写成 `id` 时草稿能存、运行报 `validation errors for IfElseNodeData cases.N.case_id Field required`。
- **改已有草稿必带当前 `hash`**（乐观锁，`GET .../workflows/draft` 取）。
- **保存后必须实测运行一次**才算发布成功，不能只看草稿存下。
- `knowledge-retrieval` 用 `multiple` 模式配 `<DATASET_ID>`，别用 `single`（会要求默认 LLM）。

## 四、三处工具坑（照抄避坑）

1. **`case_id` 必填**：见上，`if-else` 分支运行报错多因写成 `id`。
2. **1.21.0 内置节点已插件化**：GitHub 上 `api/core/workflow/nodes/if_else` 路径 404，查源码拿不到结构；直接跑一次工作流读 Pydantic 报错最快定位必填字段。
3. **select 变量在 API 层强制枚举校验**：`start` 变量 `type=select` 时 `doc_type` 必须是 `options` 之一，未知值报 `invalid_param`，ELSE 分支无法经 API 触达（仅前台/DSL 兜底）——新增单据类型须同步更新 `start.options` 与 `cases`。

## 五、调用模板（服务与 Key 各人自管、不进仓）

服务为本机回环地址 `http://127.0.0.1`，`POST /v1/workflows/run`，请求头 `Authorization: Bearer <对应应用 API Key>`、`Content-Type: application/json`，`response_mode: blocking`：

- ① `{"inputs":{"query":"<检索词>"},"response_mode":"blocking","user":"captain"}`
- ② `{"inputs":{"doc_type":"航次会议"},"response_mode":"blocking","user":"captain"}`

返回 `data.outputs` 中的检查清单文本；`data.status` 为 `succeeded` 即跑通。

## 六、验收清单

- [ ] 15 容器 Up、`docker-api-1` healthy，Web 可登录
- [ ] 公开仓脱敏坑库全部 `Available`，中文检索命中
- [ ] 两条工作流已发布、各实测一次 `succeeded`
- [ ] 管理员账号与 API Key 仅报本船船长本人，未写入任何仓/公开资料
