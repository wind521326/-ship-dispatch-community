# 现行参数卡（由 rules-source.json 自动生成，勿手改）

> 唯一真相源：`skills/ship-platform-guide/scripts/rules-source.json`。改参数只改该文件 + 跑 `sync_rules.sh`，本卡与闸门口径自动联动。

## 单条任务耗时阈值（超时强制深挖+整改）

- 航次计划：**8 分钟**
- 开航前自查：**5 分钟**
- 航次会议：**3 分钟**

## 复盘文末三单全景格式

- 标题格式：`【复盘行动 · <任务名>·航次<号>】`
- 航次号写在标题：是；写在每条任务行前：是
- 航次号加粗：是；日期时间加粗：是
- 航次会议两时间：会议结束jlsj, 确认栏chj_optime_2；航次计划：预计离泊时间；自查：不适勾选N项(真读checked且value=3)

## 航次计划三按钮授权

- 船长确认：mode=auto_delegate，需询问=False，日期=同岸基审核日期(zdy_rq_003)，顺序=按航次号升序(如223→223B→224→224B)
- 参与人确认：mode=auto_delegate，需询问=False，日期=None，顺序=按航次号升序
    - 时机：仅巡查时点，办单过程中不点
- 船长审批：mode=ask_then_delegate，需询问=True，日期=同预计离泊时间的日期，顺序=—
    - 询问前先报：航次号, 该航次预离时间

## 积分使用优先顺位（机器参数 points_priority）

- 主原则：能使用 Loomy 积分的地方一律优先使用 Loomy（RG-LOOMY-FIRST-EVERYWHERE）
- Loomy 内部顺序：Loomy每日赠送剩余（当日到期先扣） → Loomy永久积分（不过期，每日赠送尽后用）
- 首选模型：deepseek-v4.1-flash-1214, GLM-5.3-Flash
- Loomy 不可用时补位：3YZ今日额度（当日到期；助手侧直调受403场景校验限制，未通时如实跳过） → WorkBuddy每日免费额度（当日到期） → WorkBuddy每月到期积分（每月到期） → 3YZ长期额度（不过期）
- 平台边界：网页版 WorkBuddy 主对话模型由平台服务端路由扣费，沙箱不能改模型下拉路由；主对话负责编排与工具操作，能拆出的文本/分析/代码/研判活优先交 Loomy 执行，不谎称平台主对话已走 Loomy
- 沙箱桌面版通道：网页版 WorkBuddy 主对话由平台服务端路由扣费改不了；用户为 Win7（官方不支持装 Windows 客户端），可在沙箱安装官方 Linux .deb 桌面版，通过 noVNC+publish.js 网页远程给用户在 Win7 浏览器使用，主模型选 Loomy 自定义模型扣 Loomy 积分


## 上传节奏

- 每 **7 日**上传一次；入库：脱敏包, 跨平台通用包；仅本地：实名规则包, 一键接手包(含明文口令)
