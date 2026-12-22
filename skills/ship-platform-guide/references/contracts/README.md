# 契约快照目录（2026-12-21 立）

平台控件契约的**落地快照**。填表单前先跑 `scripts/contract_probe.js` 取回 JSON，
存成 `<航次号>-<页面名>.json` 放这里；同页面第二次办单**直接读快照，不重跑探针**。
> **样例数据声明**：本目录 JSON 为平台控件契约快照样例，仅含控件结构/时间戳/字段 id，不含真实人名、港名或凭证；积累较多后按年份分子目录（如 `2026/`、`2027/`）归档。


为什么要存：227 去程实测 browser_eval 175 次、唯一表达式仅 39 种、重复多余 136 次（78%），
读取:写入 11:1——返工的大头是"不先问清控件契约就盲填"。快照就是那个"先问清"的结果。

快照里每项都对应一个历史坑，warnings 里的每条都照做：
- do=edit 帧精确定位（坑⑮）  - knxselects/xmselects 两组实例（坑⑫）
- select 真实 option 值域（坑⑩） - 五态可见性分开记（坑⑨⑬⑭）
- lay-submit 隐藏按钮（坑⑭） - 页面弹层（坑④） - 窗口 API 存在性（坑⑪）

命名：`<航次号>-<页面>.json`，例：`227-plan_form.json`

## 已有快照

| 文件 | 场景 | 关键结论 |
|---|---|---|
| `227B-selfcheck_add_form.json` | 2026-12-22 227B 返程开航前自查（`dopage.html?do=add`） | `ok=true`；**selects 44＝`zcsel_` 43 项岗位下拉 + `sel_cbid` 船舶下拉**；textareas 2＝`tex_zgms` 整改描述 + `tx_czqryj` 条件栏；buttons 9＝`btn_submit`「发起自查」**可见**（非隐藏 layui 按钮）+ `btn_save` + `cancel_dlg`；inputs 49；**xmSelects 0／riskRows 0**（自查无风险评估）；**layers 0**（无弹层）；**无 `calcFxz` 属正常**（自查不填风险值，不算坑⑪）；探针锚点已扩为 `tx_zhc`/`tx_czqryj`/`dqgk`/`zcsel_`/`rdo_` |
| `226B-plan_form.json` | 2026-12-21 补代点 226B「船长确认」 | `ok=true`；**无弹层**；`btn_submit` 可见（text=确认，**不是隐藏 layui 按钮**）；船长确认栏 `zdy_yj_004`（textarea，空）、签名日期 `zdy_rq_004`（默认 2026-12-21）、岸基 `zdy_rq_003`=2026-12-21（**日期相同、无需改**）；岸基确认人 `zdy_xm_003`={{海务}}；表单帧 URL 含 `do=edit&hjbm=004`（**无 do=see 双帧歧义**）；风险行 7 行、`windowApi` 齐全（calcFxz/onDel/syncRowFromDom/reloadZxyzSelect） |
