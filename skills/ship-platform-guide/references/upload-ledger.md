# 资产上传台账（每7天同步用）

> **★入库白名单（2026-12-27 船长定，硬规矩）**：本人私有资料库只放 **火种包／完整包／船长点名的资产交付／落点台账** 四类；
> 书签脚本、诊断稿、复盘草稿、截图、临时 txt/js 一律**不入库**，留会话或项目目录。
> 判据：不是"换沙箱／灾难恢复必须靠它恢复"的东西，就别往里放。出处：总纲〔锚点:RG-LIBRARY-WHITELIST〕。

> 用户 2026-12-17 第3条定：每隔7天把相关内容全部上传到"合理的地方"。
> 上传通道＝**WorkBuddy 资料库（drive）**（本会话唯一可用通道；此前项目资产根目录 netdrive 工具在本会话不可用）。
> 每次上传后追加一行；下次会话开工/或距上次≥7天时，按此表核对并重新打包上传最新版。

## 上传记录

| 日期 | 通道 | 接手包 | 实名规则包 | 脱敏包 | 跨平台包 | 备注 |
|---|---|---|---|---|---|---|
| 2026-12-17 16:14 | 资料库drive | [接手包20261217](https://www.workbuddy.cn/space/d/BzrbFINsK9XYLXQ9vYc43K) | [实名包20261217](https://www.workbuddy.cn/space/d/r3vLgAKmCQHG97HzNA5Qnp) | [脱敏包20261217](https://www.workbuddy.cn/space/d/pR6UuDVUsO47Ukyng8bTZc) | [跨平台包20261217](https://www.workbuddy.cn/space/d/NwFAVkwbP9m18fxmmdplQ0) | 首次上传，四套齐全；版本20261217 |
| 2026-12-17 22:13 | 资料库drive | [接手包20261217](https://www.workbuddy.cn/space/d/BzrbFINsK9XYLXQ9vYc43K) | [实名包20261217](https://www.workbuddy.cn/space/d/r3vLgAKmCQHG97HzNA5Qnp) | [脱敏包20261217](https://www.workbuddy.cn/space/d/pR6UuDVUsO47Ukyng8bTZc) | [跨平台包20261217](https://www.workbuddy.cn/space/d/NwFAVkwbP9m18fxmmdplQ0) | 对齐仓库master（zip同步充分条件硬规矩+修.git误打）；UPLOAD接手包/实名包updated:true字节916361/888013；DEFER两分享包距上次2天<7天跳过。修.git后接手包/.git条目0、体积3.8MB→916KB |
| 2026-12-21 21:12 | 资料库drive | [{{新成员船名}}-火种包](https://www.workbuddy.cn/space/d/Xv1sGVLSD6rHI2RSjPMhN1) | — | — | — | **{{新成员船名}}第4助手火种包同名覆盖**（首建于20:52，node=Xv1sGVLSD6rHI2RSjPMhN1）；21:12 因第35条整改**重新出包并同名覆盖**：4495字节（原3536）、md5 {{会话token}}（回下载与本地一致）；新唤醒卡增「技能归属澄清」段与「两样本领边界表」；隔离实测16项全过；私钥指纹 SHA256:ivavkgGA40... 与12-18交付一致；后续7天保鲜**同名覆盖**用 node_id=Xv1sGVLSD6rHI2RSjPMhN1，禁重复建条目 |

## 火种包落点速查（同名覆盖用 file_id，禁重复建条目）

| 落点 | node_id（file_id） | 用途 | 出包口径 |
|---|---|---|---|
| {{船名}}-火种包 | https://aka.doubaocdn.com/s/jcS3LSTMhs （2026-12-27 20:36 助手交付即入资料库，船长已在库中确认看到；条目名 {{船名}}-火种包.zip，4416B，md5 5a120bf2…） | 本环境换沙箱点火 |
| {{新成员船名}}-火种包 | `Xv1sGVLSD6rHI2RSjPMhN1` | {{新成员船名}}第4助手换沙箱点火 | `gen_handover.py --mode fireseed`（用 haiyang118_ed25519，skill_prefix=changhui688，vault_remote=ship-vault） |

> **★{{新成员船名}} 无独立私有仓**（2026-12-18 设计口径"新成员不建私有仓"硬规矩）——火种包的两仓口径＝**{{船名}}私有仓（含{{新成员船名}}相关规则条目）＋共有仓**，不是"{{新成员船名}}自己的私有仓"。实测 `git ls-remote` 三个候选私有仓名均 404，已按此口径出包。

## 7天检查规则

- **触发**：距上次上传日期 ≥7 天，或新沙箱新会话需要接手包时。
- **动作**：跑 `bash publish_assets.sh` 重打包四套 → 用 LibraryUpload 上传四套到资料库 drive → 把新链接/日期追加本表 → `update.sh mark` 更新版本标记。
- **新沙箱取用**：从本表最近一行四个链接下载对应包，接手包 `setup.sh` 一键安装。
- **通道说明**：资料库 drive 是本会话已验证可用通道；若将来项目资产 netdrive 工具恢复，以项目资产根目录 `ATHyerdcCudl` 为主、资料库为辅。

## 本端（QwenWork 沙箱）私有云落点速查（2026-12-22 228B 自查轮首建，同名覆盖用此路径，禁重复建条目）

| 落点 | 路径 | 用途 | 出包命令 |
|---|---|---|---|
| {{船名}}-火种包-QW.zip | `/{{船名}}-备份/{{船名}}-火种包-QW.zip` | 本沙箱系新环境点火（防换沙箱/丢失） | `auto_config.py --mode fireseed --build`（隔离实测16项全过；2026-12-22 18:59 首传 4210B，回下载 md5 ef04d883f8f4 一致，私钥指纹 N0QiAhjc… 逐字核） |
| {{船名}}-完整包-QW.zip | `/{{船名}}-备份/{{船名}}-完整包-QW.zip` | 灾难兜底（私有仓不可用时） | `auto_config.py --mode full --key-mode bundle --build`（2026-12-22 首传 7759774B，回下载 md5 db328ea25cea 一致） |

> 保鲜节律（本端等价实现）：火种包每 7 天定时重出**同名覆盖**上述路径；完整包每月 1 号定时重出同名覆盖（与总纲§531 WorkBuddy 侧同口径，落点用本端私有云）。
# 资产上传台账（每7天同步用）

> 用户 2026-12-17 第3条定：每隔7天把相关内容全部上传到"合理的地方"。
> 上传通道＝**WorkBuddy 资料库（drive）**（本会话唯一可用通道；此前项目资产根目录 netdrive 工具在本会话不可用）。
> 每次上传后追加一行；下次会话开工/或距上次≥7天时，按此表核对并重新打包上传最新版。

## 上传记录

| 日期 | 通道 | 接手包 | 实名规则包 | 脱敏包 | 跨平台包 | 备注 |
|---|---|---|---|---|---|---|
| 2026-12-17 16:14 | 资料库drive | [接手包20261217](https://www.workbuddy.cn/space/d/BzrbFINsK9XYLXQ9vYc43K) | [实名包20261217](https://www.workbuddy.cn/space/d/r3vLgAKmCQHG97HzNA5Qnp) | [脱敏包20261217](https://www.workbuddy.cn/space/d/pR6UuDVUsO47Ukyng8bTZc) | [跨平台包20261217](https://www.workbuddy.cn/space/d/NwFAVkwbP9m18fxmmdplQ0) | 首次上传，四套齐全；版本20261217 |
| 2026-12-17 22:13 | 资料库drive | [接手包20261217](https://www.workbuddy.cn/space/d/BzrbFINsK9XYLXQ9vYc43K) | [实名包20261217](https://www.workbuddy.cn/space/d/r3vLgAKmCQHG97HzNA5Qnp) | [脱敏包20261217](https://www.workbuddy.cn/space/d/pR6UuDVUsO47Ukyng8bTZc) | [跨平台包20261217](https://www.workbuddy.cn/space/d/NwFAVkwbP9m18fxmmdplQ0) | 对齐仓库master（zip同步充分条件硬规矩+修.git误打）；UPLOAD接手包/实名包updated:true字节916361/888013；DEFER两分享包距上次2天<7天跳过。修.git后接手包/.git条目0、体积3.8MB→916KB |
| 2026-12-21 21:12 | 资料库drive | [{{新成员船名}}-火种包](https://www.workbuddy.cn/space/d/Xv1sGVLSD6rHI2RSjPMhN1) | — | — | — | **{{新成员船名}}第4助手火种包同名覆盖**（首建于20:52，node=Xv1sGVLSD6rHI2RSjPMhN1）；21:12 因第35条整改**重新出包并同名覆盖**：4495字节（原3536）、md5 {{会话token}}（回下载与本地一致）；新唤醒卡增「技能归属澄清」段与「两样本领边界表」；隔离实测16项全过；私钥指纹 SHA256:ivavkgGA40... 与12-18交付一致；后续7天保鲜**同名覆盖**用 node_id=Xv1sGVLSD6rHI2RSjPMhN1，禁重复建条目 |

## 火种包落点速查（同名覆盖用 file_id，禁重复建条目）

| 落点 | node_id（file_id） | 用途 | 出包口径 |
|---|---|---|---|
| {{船名}}-火种包 | `IJMCHXhtGSXNiYosrhztK6` | 本船换沙箱点火 | `auto_config.py --mode fireseed --build`（用 gitee_ed25519） |
| {{新成员船名}}-火种包 | `Xv1sGVLSD6rHI2RSjPMhN1` | {{新成员船名}}第4助手换沙箱点火 | `gen_handover.py --mode fireseed`（用 haiyang118_ed25519，skill_prefix=changhui688，vault_remote=ship-vault） |

> **★{{新成员船名}} 无独立私有仓**（2026-12-18 设计口径"新成员不建私有仓"硬规矩）——火种包的两仓口径＝**{{船名}}私有仓（含{{新成员船名}}相关规则条目）＋共有仓**，不是"{{新成员船名}}自己的私有仓"。实测 `git ls-remote` 三个候选私有仓名均 404，已按此口径出包。

## 7天检查规则

- **触发**：距上次上传日期 ≥7 天，或新沙箱新会话需要接手包时。
- **动作**：跑 `bash publish_assets.sh` 重打包四套 → 用 LibraryUpload 上传四套到资料库 drive → 把新链接/日期追加本表 → `update.sh mark` 更新版本标记。
- **新沙箱取用**：从本表最近一行四个链接下载对应包，接手包 `setup.sh` 一键安装。
- **通道说明**：资料库 drive 是本会话已验证可用通道；若将来项目资产 netdrive 工具恢复，以项目资产根目录 `ATHyerdcCudl` 为主、资料库为辅。

## 本端（QwenWork 沙箱）私有云落点速查（2026-12-22 228B 自查轮首建，同名覆盖用此路径，禁重复建条目）

| 落点 | 路径 | 用途 | 出包命令 |
|---|---|---|---|
| {{船名}}-火种包-QW.zip | `/{{船名}}-备份/{{船名}}-火种包-QW.zip` | 本沙箱系新环境点火（防换沙箱/丢失） | `auto_config.py --mode fireseed --build`（隔离实测16项全过；2026-12-22 18:59 首传 4210B，回下载 md5 ef04d883f8f4 一致，私钥指纹 N0QiAhjc… 逐字核） |
| {{船名}}-完整包-QW.zip | `/{{船名}}-备份/{{船名}}-完整包-QW.zip` | 灾难兜底（私有仓不可用时） | `auto_config.py --mode full --key-mode bundle --build`（2026-12-22 首传 7759774B，回下载 md5 db328ea25cea 一致） |

> 保鲜节律（本端等价实现）：火种包每 7 天定时重出**同名覆盖**上述路径；完整包每月 1 号定时重出同名覆盖（与总纲§531 WorkBuddy 侧同口径，落点用本端私有云）。

## 本端（豆包工作台）资料库落点速查（2026-12-27 建立；★口径订正：助手交付会话文件即入资料库，船长 20:36 已实测在库中看到，不需要船长手动上传）

> **★本端上传口径（2026-12-27 船长实测「无法存到资料库 只能下载到本地电脑」后定，硬规矩）**：豆包**资料库上传入口只在「豆包工作客户端」**——左侧导航「资料库」→ 右上角「上传」→「上传文件」→ 选本地文件 → 确定；网页版/云端会话**只有下载，没有存到资料库**。故本端流程固定为：**助手出包＋以会话文件交付＋提示客户端上传，船长下载后自己传**；助手**不代传、不预填资料库条目号**，台账只记「会话交付链＋md5＋待回填」。7 天保鲜的“同名覆盖”＝船长在客户端用同名文件再传一次覆盖。出处：豆包官方帮助《上传或导入文件、文件夹至资料库》(https://www.doubao.com/work/docs/zh-cn/articles/860902495869-library-upload)。

| 落点 | 链接（本人私有资料库） | 用途 | 出包命令 |
|---|---|---|---|
| {{船名}}-火种包 | **资料库条目：待船长点“存到资料库”后回填**（会话交付链 https://aka.doubaocdn.com/s/jcS3LSTMhs ；先前的直传短链 https://aka.doubaocdn.com/s/Vkpp2pdmYa 为同一文件 4416B／md5 5a120bf2…） | 本环境换沙箱点火 | `auto_config.py --home "$HOME" --mode fireseed --build --zip /workspace/{{船名}}-火种包.zip` |

> 2026-12-27 20:25 首传：4416 字节、md5 `{{会话token}}`（回下载与本地一致）、隔离实测 16 项成功 0 失败、私钥指纹 `SHA256:N0QiAhjcpYQZHQbMfl0B+vtUHwtzZ1bgz/Eg6mQiAh8`（gitee-second）。
> 本端踩坑：`auto_config.py` 默认 `--home /root`，非 root 沙箱读 `/root/.ssh/config` 报 Permission denied 直接崩，必须显式 `--home "$HOME"`（已写回，属脚本默认值口径问题）。
