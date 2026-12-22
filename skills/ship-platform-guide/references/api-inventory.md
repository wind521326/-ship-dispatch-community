# 平台接口清单（2026-11-26 实测，供 Cookie+token 直调）

## 认证
- 站点 `https://hytx.cjris.com.cn:8085`（IIS 10 / ASP.NET，证书自签，须 `verify=False`）
- **两个凭证都要**：`Cookie: ASP.NET_SessionId=<...>` **＋** 地址栏的 `token=<32位十六进制>`
- 只给 Cookie 一律 `timeout`；只给 token 也 `timeout`；两者同源才通。
- 探活（最省流量）：`GET DataOperate/DataHandler.ashx?action=getSysConfig&keyname=isloadmap&token=<TK>`
  - 返回 `1` = 会话可用；返回 `timeout`（7 字节）= 过期，请用户重新登录后复制地址栏 token。

## 已验证可用（`DataOperate/DataHandler.ashx`）
| action | 参数 | 返回 |
|---|---|---|
| `getSysConfig` | `keyname=isloadmap` | `1` |
| `getyhxx` | — | JSON：`mc`姓名、`uid`人员id、`dwmc`公司、`bmmc`部门、`bmid`、`yhlx`、`inship`、`cbmc`船名、`cbid`船舶id、`cblx`、`cbnhorhc` |

实测身份：`mc={{船长}}`、`uid={{人员id}}`、`cbmc={{船名}}`、`cbid={{人员id}}`。

## 调不通（返回 0 字节空串，别重复试）
- `DataOperate/CBGLDataHandler.ashx`：`gethyjllist`（会议列表）、`getdictlist`（字典）
  - 试过 GET/POST、带 cbid、换 Referer（mainpage 与 CBJHList）、补 `X-Requested-With`/`Origin`/`Accept`，**一律空**。
  - 推断：该 handler 除 token 外还校验服务端会话里的其它状态（或名单/权限），仅 SessionId+token 过不去。
  - 待办：下午办单时用浏览器 CDP 录一次真实的 `gethyjllist` 请求（全部 header + cookie），比对后再补进本表。

## 前端调用约定（从 js 源码读到的）
- `getAjax(url, "action=xxx&token=" + token)`，`token` 是页面全局变量，来自地址栏。
- 会议列表查询参数：`action=gethyjllist&hynr=&cbid=<cbid>&chr=&lb=cb&bt=&et=&token=&pgidx=1&pgsize=10&yxzt=&hyzt=`
- 会议单打开：`TemplateHtmls/hyjl/def/dopage.html?id=<guid>&hjbm=001&oper=&v=<guid>`
- 自查列表查询接口未取到 action（`khqzclist.js` 用 `CBGLDataHandler`，同上空）。

## 会议单保存/提交接口（2026-11-29 从 `TemplateHtmls/hyjl/def/dopage.js` 源码读实）

- **保存与提交是同一个接口**，靠 `data.type` 区分：
  `GET DataOperate/DataHandler.ashx?action=uphyjlobj&data=<URL编码的JSON>&token=<TK>`
  - `type=save`：仅落库，返回 `{dotype:"yes",msg:...}`；页面收到后调用 `parent.closeInfo` 关表单。
  - `type=submit`：发起/提交，必须带 `nextshr=<接收人人员id>`；{{船长}}自己接单时即 `nextshr={{人员id}}`。
- **payload（= `getSaveJson()` 的 sobj）字段**：`id`（新建为空串）、`lb:"cb"`、`hyzt`、`hylxid`、`cbid`、`cbhc`、`mjsy`、`hydd`、`sj`、`jlsj`、`hynr`、`dbcode:"gscbaqlh"`、`mode`（新建 `add`／修改 `edit`）、`hjbm`（发起环节 `001`）、`zcrid/zcrmc`、`jlrid/jlrmc`、`chrid/chrmc`、`customWF`（`JSON.stringify(getCustomWFInfo(data))`）。
- **结论**：理论上可完全脱离界面直写。但 `hylxid`、`customWF` 依赖页面字典与流程配置，且直连时列表接口在站外/无页面上下文一律 `total:0`，**当前策略是“页面内直调”**：在表单帧里执行 `scripts/hyjl_fast.js`（`ship-pre-voyage-meeting`），由页面自身 `saveData()/submitData()` 出 payload，只跳过点控件那一段——落库结果与手点一致，风险为零。站外纯 HTTP 直写列为待验证，不先用。

## 使用纪律
- 接口只用于**读**（探活、取身份、核对落库）；写操作（saveobj/提交/确认/作废）在验证字段结构一致前一律走页面。
- token 过期就停手请用户重取，不硬试；Cookie 串只落本地脚本，不外传、不进回复。
