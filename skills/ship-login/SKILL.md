---
display_name: "平台快速登录与验证码读码"
name: ship-login
description: 航运公司安全管理数字化平台（hytx.cjris.com.cn:8085）的登录与验证码读码专用技能：一次登录成功的标准动作（agent-browser 现行工具）、验证码原色 5~6 倍放大读码固定动作、假活 token 判活、切号按次重登、登录按钮 CheckUserDataValid、密码保存弹窗点 Never、无浏览器 HTTP 直连双层编码兜底、登录次数闸门与登录环节全部坑（GP-17/19/20/21/23/32/34/36、GF-44/47）。当用户说登录、登账号、切号、换账号、验证码、读码、读不出验证码、验证码过期、登录超时、token 失效、mainpage 空白、快速登录时使用。办单业务步骤不在本技能，按对应单据 SKILL.md 走。
---

> **收令第一句固定回应（最高优先级）**：用户每次发指令，回复第一句必须固定为 **「收到，{{船名}}轮，我这就办。」**，随后才做回答/复盘/动手。纯格式硬要求，不改变任何红线口径。

> **新会话接手**：本领全在文件里，不依赖会话记忆。开工先读 `/workspace/{{船名}}规则包/00-规则总纲.md`，详见工作区根 `CODEBUDDY.md`。
>
> **本技能定位**：把散在坑库与平台指南各处的**登录环节坑**归集成一处、按快照一次做对，目的＝**以后每次快速登录，不再因验证码读取问题登不上去**。只管「登录 → 拿到有效 token → 判活 → 切号」，**不碰任何单据按钮、不改业务数据**；办单步骤仍以 `ship-platform-guide/SKILL.md` 与各单据 `SKILL.md` 为准。
>
> **登录类坑正式落点**：`community/pitfalls/通用-平台机制坑.md`（`GP-17/19/20/21/23/32/34/36`）、`community/pitfalls/规则与复盘坑.md`（`GF-44/47`）、必列项 `references/checklists/必列项/_通用登录.md`（每单无条件置顶）。**读码动作以本技能为唯一快查入口，坑条原文以坑库为准，两处口径一致。**

---

## 一、登录工具总入口（动作前固定动作，禁找工具）

开工门一过、需要登录时，**直接照此入口，禁全盘 `find /` 找工具、禁翻会话历史找工具名**（GF-47 / 平台指南「★登录工具总入口」）：

1. **工具＝`agent-browser`**：先 `export PATH="/root/.nvm/versions/node/v22.22.3/bin:$PATH"`（或用全路径 `/root/.nvm/versions/node/v22.22.3/bin/agent-browser`）。
2. **账号密码**：见 `01-平台与账号.md` 与 `skills/ship-platform-guide/references/platform-tokens.md`（每账号只留最新一条 token，真凭证只进实名仓、绝不进公共仓）。
3. **登录页**：`https://hytx.cjris.com.cn:8085/webpages/ulogin.html`；字段 `#txtUserName`（一律填身份证号）/`#txtUserPwd`/`#txtCode`。
4. **判活终点**：`location.href` 变成 `mainpage.aspx?token=<新值>` 且 `userId/userName` 非空、主导航已加载（见第四节）。

> 旧沙箱 `computer_tool.py`／`browser_goto`／`browser_eval`／`browser_switch_tab` 均为 2026-12-17 前 CDP 工具名，其「跨进程切标签失效」机理通用、命令名按 `agent-browser` 换算，不再逐字找旧工具。

---

## 二、★验证码读码固定动作（一次命中，本技能核心）

> 治 `GP-32`（连填错、滤镜读歪、读旧图）、`GP-34`（captcha_gate 参数序）、`GF-47`（凭印象拼 `/webpages/Verify_code.ashx` 三刷空图）。**一次登录最贵的就是验证码，按下面顺序做，不试错。**

**唯一真相地址**：登录页 `ulogin.html` 里 `img#Verify_codeImag` 的 `src`＝`../DataOperate/Verify_code.ashx`（绝对 `https://hytx.cjris.com.cn:8085/DataOperate/Verify_code.ashx`）。**禁凭印象拼 `/webpages/Verify_code.ashx`**——那样回 200 但 0 字节、`img.complete=true` 而 `naturalWidth=0`，页面不报错也不出图，连刷 3 次全白白耗约 2 分钟。有登录页 HTML 时先跑机器闸核地址：

```bash
python3 skills/ship-platform-guide/scripts/captcha_gate.py probe <ulogin.html>
python3 skills/ship-platform-guide/scripts/captcha_gate.py verify <验证码截图.png>
```

**固定动作（每一步都不可跳）**：

1. **先填账号密码**（原生 setter，按 tagName 选原型）：`INPUT→HTMLInputElement.prototype.value`，`Object.getOwnPropertyDescriptor(P,'value').set.call(el, v)` 后派发 `input`+`change` 一次写入立即读回；填 `#txtUserName`、`#txtUserPwd`。
2. **强制刷新当前 session 新图**：`img.src='https://hytx.cjris.com.cn:8085/DataOperate/Verify_code.ashx?t='+Date.now()`，等 `naturalWidth>0` 才继续。**禁读登录失败后被平台自动作废的旧图**——连报"验证码过期"的真因不是读得慢，是读了失败后的旧图（`GP-32`）。
3. **原色 5~6 倍放大**：canvas `imageSmoothingEnabled=false` 原色放大到 **400×150 以上**，截图肉眼读算式（如 `9+7=16`）。**首选原色放大，不要一上来就连试黑白二值化／颜色分离／字符图／OCR**——通用 OCR 与滤镜会把粘连数字读歪（225 去程两次白耗、229B 连错两次），颜色分离只作原色放大读不清时的一次后备、一次不中立刻退回原色（`GP-32`）。
4. **肉眼读算式后，同一次 eval 填 `#txtCode` 并点登录**：用原生 setter 写 `#txtCode` 并派发 `input`+`change`、读回核对，随后**直接调 `CheckUserDataValid()`**（或精确点 `input[onclick*="CheckUserDataValid"]`）。
5. **登录按钮禁宽泛文本匹配**：禁 `Array.from(document.querySelectorAll('a,button,input,div')).find(x=>/登录/.test(x.innerText))`——登录页顶部公司名 DIV 含"登录"字样会误命中、白耗一轮（226B 自查实测）。
6. **连错 2 次立即转人工接管，不做第 3 次猜**（`GP-32` 硬阈值，替换旧"连填 3 次"）：接管前把账号密码代填好、光标置 `#txtCode`（`c.focus();c.select();`，否则默认焦点在密码栏会把验证码敲进密码框）、放大图 `position:fixed;left:0;top:0` 贴左上、页面 `zoom='1.5'`。**默认动作仍是助手代填代登，不弹接管**（用户已授权密码与验证码代填），只有连错 2 次／反复辨认读不出／环境层强制人机验证才接管。
7. **密码保存弹窗一律当场点 `Never`**（以后不会/绝不保存），不留着挡画面、更不保存密码（`SKILL.md` 硬规矩）。

**复杂 JS 传参铁律**（验证码放大导出几乎都算）：凡表达式含双引号、反斜杠、正则、`\n`、模板字符串，**禁命令行内联**，一律写 `/tmp/*.js` 或 `/tmp/*.py` 文件、在文件里用 Python 三引号原文写 JS 再 `json.dumps` 传；JS 里要换行用 `out.join(' || ')` 或 `String.fromCharCode(10)`，**禁在 JS 字符串里写 `\n` 字面量**（Python 三引号会变真换行报 `Invalid or unexpected token`）。递归扫 iframe 用带路径参数 `function s(w,p)` 写法，禁单参数 `function s(w)`。

---

## 三、判活：假活 token 一眼识破（`GP-36`）

**用台账旧 token `goto mainpage.html?token=...` 时，页面标题正常、还列出公告/通知两个 iframe，看似登录成功，实则 `userId/userName` 为空、`#mainnav_top` 空、菜单只有「确定」——登录态已失效。** `mainpage.html` 静态壳在 token 失效时仍渲染公告 frame，只有 `mainpage.aspx` 登录成功后才注入 `userId/userName` 与左侧主导航。

**判活只看两条，任一为空即失效、立刻走验证码重登**：
- `window.userId` / `window.userName` 非空；
- 主导航 `#mainnav_top`（或 `Main.html` frame 的「8 应急准备」）已加载。

**不看 title、不看公告 frame 数量**。重登成功后 URL 变成 `mainpage.aspx?token=新值`。其他失效表现：列表点查询恒"正在加载/没有找到数据"、船舶下拉空、console 报 `"err" is not valid JSON` → `getSysConfig&token=` 探活返回空即失效（`GP-17`／跨单据通用坑 7）。

---

## 四、切号与重登预算（`GP-17/19`、`GF-44`）

1. **切号＝按次重登，别指望存状态带过去**：本平台登录态＝URL 携带的短命 token＋服务端会话映射，cookie/session storage 快照带不过去；换号唯一可靠动作是重登（`GP-19`）。
2. **token 短命：`goto` 重载同一个 token 会作废它**（`GP-17`）——刷新列表用页内「查询」按钮；确需重载就整页 navigate 到**带当前有效 token** 的 `mainpage.aspx?token=…`，禁在同一标签连登多账号互相顶掉。
3. **★`tabs.json` 字段口径（2026-12-30 GP-41 立）**：回写必须含 `id`/`account`/`url`，`account` 为空会被 `exec_gate.py check-tabs` 判成 `about:blank` 无账号（看着像标签被顶掉，其实只是字段名写成 `name`）；写完先跑 `check-tabs` 复核再动单。
3. **一号一标签，禁连开多标签切号**（`GF-44`）：`agent-browser` 每次独立进程、CDP 连接恒指最后开的标签，连开登录页会把原账号标签顶成 `about:blank`；需要哪个账号就 `browser_goto` 带其 token 重载当前标签，切号后回读标签列表核对 `about:blank`、期望账号在册。
4. **排登录预算**：单通道环境先归并同一账号的全部操作，一次登录把该账号当前段做完再切；正常预算每账号至少 1 次、船长账号可能 2 次，如实计入台账与复盘「账号切换与重登」，不视为异常返工。
5. **每次登录前先读 `location.href`** 确认当前是哪个账号，已是别的账号就换标签，不在同标签重登。

---

## 五、无浏览器环境：HTTP 直连兜底（`GP-23/24`）

`browser` 通道回 `BROWSER_NOT_READY`、又无 `playwright-cli/agent-browser` 时，直接用现成件 `scripts/qwenwork-env/qw_login_http.py`（`cap`→读图→`login`→`probe`→`selfcheck` 五个子命令）。三条铁律：

1. **登录账号/口令是双层编码**：`base64_urlsafe(base32_lower_rstrip('=', value))`；验证码 `code` 与全部业务查询参数**只走一层 base64**；`action`/`token`/`u` 不编码。只做一层 base64 必回 `{"checkvalue":"error","msg":"系统繁忙"}`——**那是编码错，不是密码错，别当密码错误重试耗掉错误次数**。
2. 列表查询 `bt/et` **不许留空**，空则恒「未获取到数据」；先用 `getyhxx`（返回 `cbmc`＝本船）判会话是否通。
3. token 与会话 cookie 双绑定，换 cookie 罐必 `timeout`；探活用 `getSysConfig` 或 `getyhxx`（`SysConfigHandler` 不存在会误报失效）。成功看返回 `checkvalue=ok` 且 token 非空，token 记进 `platform-tokens.md`（每账号只留最新一条）。

---

## 六、登录次数闸门与取证（收尾必跑）

```bash
# 取真实耗时与逐次登录明细
python3 skills/ship-platform-guide/scripts/session_timing.py --since "<开工时刻>" --end "<收尾时刻>"
# 登录往返 >6 次或单账号 >2 次或出现失败 → 退出码 1＝不合规
python3 skills/ship-platform-guide/scripts/login_count_gate.py --since "<开工时刻>"
```

**登录往返总次数、失败重刷次数、每账号各登几次**，如实写进复盘第 2 段与 `platform-tokens.md`，禁只写"重登一次"或漏报；第 1 段的账号认证次数一律先用 `session_timing.py` 实测取数，禁凭印象、禁与「往返轮数」混写。

---

## 七、登录环节坑速查表（编号／一句话正解／落点）

| 坑 | 现象一句话 | 正解一句话 | 落点 |
|---|---|---|---|
| `GP-17` | `goto` 重载同一 token 后页面空白 | 不靠 `goto` 重载刷新、用页内查询；要重载就重登 | 本技能四；`platform-guide/SKILL.md` |
| `GP-19` | 恢复浏览器 storage state 仍"登录超时" | 切号＝按次重登，一号一标签、禁点退出登录 | 本技能四；`platform-guide/SKILL.md` |
| `GP-20` | 登录脚本只留 /tmp、沙箱重置归零 | 一次性脚本当轮落进技能并提交私有仓 | 坑库 `通用-平台机制坑.md` |
| `GP-21` | 先登录后读规则＝读了也用不上 | 开工门通过后先读本单 contracts 快照，再登录动单 | 坑库 `通用-平台机制坑.md` |
| `GP-23` | HTTP 直连回"系统繁忙" | 账号口令先 base32 再 base64 双层；验证码一层 | 本技能五；`qw_login_http.py` |
| `GP-32` | 验证码连错、滤镜读歪、读旧图 | 强制刷新新图→原色 6×放大→同次 eval 填+登录；连错 2 次转人工 | 本技能二；`必列项/_通用登录.md` |
| `GP-34` | `captcha_gate assert-url` 误报不一致 | 传 `probe` 读出的相对路径原文，调用序 `assert-url <实际src> <ulogin.html>`；以 probe 为真相、verify 通过即放行 | 本技能二；`captcha_gate.py` |
| `GP-36` | 旧 token 的 mainpage.html 标题正常但空菜单 | 判活只看 `userId/userName`＋主导航 `#mainnav_top`，不看 title/公告 frame | 本技能三；`platform-tokens.md` |
| `GF-44` | 连开登录页把船长标签顶成 `about:blank` | 按 token 台账 `browser_goto` 重载当前标签按需切号，切后回读 `list_tabs()` | 本技能四；`exec_gate.py check-tabs` |
| `GF-47` | 凭印象拼 `/webpages/Verify_code.ashx` 三刷空图 | `captcha_gate.py probe` 实读 `img#Verify_codeImag` 的 `src` 为唯一真相；`verify` 非白像素 <0.5% 即判空图禁再刷 | 本技能二；`captcha_gate.py` |

---

## 八、登录机器闸门一览

| 闸门 | 管什么 | 命令 |
|---|---|---|
| `captcha_gate.py` | 验证码地址唯一真相＋截图非空图（治空图三刷） | `probe`／`assert-url`／`verify`／`--selftest` |
| `login_count_gate.py` | 往返 >6 次／单账号 >2 次／有失败即红 | `--since "<开工时刻>"`／`--selftest` |
| `session_timing.py` | 逐次登录时刻与认证次数实测取数 | `--since` `--end` |
| `exec_gate.py check-tabs` | 切号后无 `about:blank`、期望账号在册 | `check-tabs <tabs.json> [期望账号]` |

> **红线提醒**：登录只做本账号界面上普通操作人员能做的事；真船名、真港口、真人名、证件号、账号、口令、token 一律不进公共仓，本技能正文只写指针不写真凭证。
