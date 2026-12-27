# 闸门拦截对象盘点（总纲第 50 条）

> 机器生成：`python3 gates_inventory_guard.py --report`。必经＝挂办单必经路径；备查＝纯工程/工具件，不挂办单必经路径。

| 闸门 | 层级 | 拦截哪类办单错误 / 备查用途 |
|---|---|---|
| `actual_time_guard.py` | 必经 | 台账实算超红线却靠草稿回避『超时』字样绕过三件套（豆包230 P0-①） |
| `checklist_gap_gate.py` | 必经 | 复盘点了漏点却没补进对应单据必列项清单（只写下次注意） |
| `consistency_guard.py` | 必经 | 复盘草稿引用坑库条数/未落地项与真相源已落地事实自相矛盾（豆包230 P0-③） |
| `dify_checklist_gate.sh` | 必经 | 开工门只探活不调用工作流出办单前清单＋坑库命中 |
| `dify_ready_gate.sh` | 必经 | 开工不报 Dify 核对工具三态（NEED_BUILD/NO_DOCKER 静默漏报） |
| `dify_report_gate.py` | 必经 | 复盘漏报 Dify 三态或与开工门留痕不一致 |
| `dispatch_guard.py` | 必经 | 办单收尾漏答必答核对项（口述规则进硬规矩等） |
| `draft_dir_guard.py` | 备查 | 复盘草稿双目录并存致成对校验只扫一处、漏记难查（豆包230 P2-⑦） |
| `exec_gate.py` | 必经 | 开工门清单的机器执行段：JS语法/三引号换行、按钮白名单(按表单上下文判btn_submit，禁同名A空壳)、跨frame结果fail空、三账号标签在册check-tabs（229B五坑+230GF-42/44中段拦截） |
| `captcha_gate.py` | 必经 | 登录验证码地址唯一真相：probe实读ulogin.html img#Verify_codeImag的src、assert-url核路径前缀、verify核非空图（治GP-32重犯三刷空图） |
| `fix_guard.py` | 必经 | 汇报声称已落地 N 项整改但 fixes.json 无对应 key 真在真相源 |
| `gates_inventory_guard.py` | 备查 | 本盘点闸：守住第50条，未登记拦截对象/备查件混入必经路径即红 |
| `ledger_guard.sh` | 必经 | 时间台账两仓追加黏行、放错位置、字段残缺 |
| `login_count_gate.py` | 必经 | 同一标签连登多账号互顶 token、登录往返次数失真 |
| `overtime_guard.py` | 必经 | 办单超红线却漏做强制三件套（耗时去向表+台账超时标注+脚本出表） |
| `panorama_gate.sh` | 必经 | 开工不报三单全景、收尾缺未完结状态卡 |
| `pitfall_add_gate.py` | 必经 | 写坑库没先拉后推、重复写坑、规则打架未点名覆盖 |
| `pitfall_index_guard.py` | 必经 | 坑库编号撞车/三要素缺/落点空/开工门读坑被删/两仓版本漂移 |
| `pitfall_visit_gate.py` | 必经 | 开工门读坑后无回访留痕、坑库写了却答不出本单命中哪几条 |
| `pitfall_writeback_guard.py` | 必经 | 复盘第2段点了坑却没真落进坑库篇目或坑台账（新坑白踩） |
| `preflight_gate.sh` | 必经 | 动单前没先拉两仓、先读共有后私有、漏读本单坑、业务范围误把备查当待办 |
| `prepush_gate.sh` | 必经 | 推仓前用查落后=0冒充真拉、远端已领先仍硬推 |
| `prework_gate.sh` | 必经 | 改共享文件前没真拉两仓就动手（先改后拉覆盖对方条款） |
| `probe_budget_gate.py` | 必经 | 控件契约没前置探测就逐控件试探、重复探测占比超线 |
| `read_order_gate.sh` | 必经 | 开工读文件顺序颠倒（先共有后私有） |
| `redline_gate.sh` | 必经 | 停在红线报请示却没先交四段复盘与必列项（GF-32） |
| `report_gate.sh` | 必经 | 复盘第3段把办单流水账当整改、声称已落地却无写回证据 |
| `review_guard.py` | 必经 | 四段段名自造/第3段写无/第2段坑被概括/待办清单夹带取证细节/耗时编造 |
| `review_wrapup_gate.sh` | 必经 | 复盘草稿没落文件、没过机械闸门就发出（发前强制执行点） |
| `rule_guard.sh` | 必经 | 改规则后旧口径残留、同一规则多处并存 |
| `shared_guard.py` | 必经 | 公共仓路径写死单名、换端改名即断链或推错旧仓 |
| `time_budget_guard.py` | 必经 | 办单超红线仍主观判断快不快、无返工当高效 |
| `wrapup_required_gate.sh` | 必经 | 只报状态、压根没写复盘就停手；台账漏记整单/缺整份草稿（按航次·单据名逐单成对） |
| `auto_push.sh` | 备查（本沙箱无此件） | 开工补推未推改动（全绿才推） |
| `collab_check.sh` | 备查（本沙箱无此件） | 第二账号接入核验 |
| `contract_probe.js` | 备查（本沙箱无此件） | 表单控件契约前置探针 |
| `crosscheck.py` | 备查（本沙箱无此件） | 改规则后跨文件口径一致性校验（sync_rules D 段，规则维护路径） |
| `doubao_route.sh` | 备查（本沙箱无此件） | 豆包专用路线判定（不改他助手 /root 口径） |
| `dual_write_parity.py` | 备查（本沙箱无此件） | 私有仓与公开仓对应文件双写一致性（含内容级，规则维护路径） |
| `gen_crossplatform.py` | 备查（本沙箱无此件） | 一键生成跨平台通用包（改规则联动） |
| `gen_desens.py` | 备查（本沙箱无此件） | 从实名包机械生成脱敏包（改规则联动） |
| `gen_rules.py` | 备查（本沙箱无此件） | 从 rules-source.json 生成现行参数卡 |
| `handoff_check.sh` | 备查（本沙箱无此件） | 新会话接手自检（五层保险＋钩子在位） |
| `history_leak_scan.py` | 备查（本沙箱无此件） | 公开前历史实名/token 泄露扫描（发布路径） |
| `history_rewrite.sh` | 备查（本沙箱无此件） | 共享仓历史去敏重写（发布路径） |
| `lib_path.sh` | 备查（本沙箱无此件） | 统一路径解析库（换克隆路径不假红灯） |
| `local_checklist.py` | 备查（本沙箱无此件） | Dify 不可用时本地兜底出办单前清单 |
| `manual_lookup.py` | 备查（本沙箱无此件） | 按页码/章节检索平台操作手册纯文本 |
| `memory_union.py` | 备查（本沙箱无此件） | 启动记忆按条款取并集合并器（防反向抹除） |
| `prepare_public_repo.sh` | 备查（本沙箱无此件） | 共享仓改公开准备干净仓（方案A） |
| `publish_assets.sh` | 备查（本沙箱无此件） | 纯双仓发布（脱敏包→shared、实名仓→vault） |
| `rules_loader.py` | 备查（本沙箱无此件） | 参数规则加载器（单点修改架构） |
| `session_timing.py` | 备查（本沙箱无此件） | 会话真实耗时与登录次数取证 |
| `sync_rules.sh` | 备查（本沙箱无此件） | 改规则一键联动与全套自检 |

合计 33 道闸：必经 31、备查 2；校验 通过。
