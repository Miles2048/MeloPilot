# 第四轮 · 歌单管理与 Mac 安装验收

文中路径和注册名已统一为当前名称。本文记录 0.3.0 的历史验收。0.4.0 已增加安全、智能和全自动三种模式，默认智能。安装包版本、确认条件及设置方式请以[当前版说明](../README.md#权限模式)为准。

## 普通用户需要准备什么

| 项目 | 独立版 | 源码开发 |
|---|---|---|
| 操作系统 | 已测试 macOS 15.0.1、Apple 芯片 arm64 | 本轮在同一台 Mac 开发 |
| Python | 随包提供 CPython 3.13.5 | 使用 Python 3.13 和 uv |
| Playwright、Node.js | 服务已自带 Playwright 及其 Node 驱动 | uv 按锁文件安装 Playwright |
| Chrome | 需要桌面版 Google Chrome，需用户本人登录 | 网页模式相同 |
| Apple Music | 联网且账号有相应曲库和资料库权限 | 离线测试可不登录 |
| AI 客户端 | 任选一个支持本地 STDIO MCP 的客户端 | 可直接使用独立 Python 测试客户端 |
| 注册 | 安装脚本可调用 Codex CLI 或 Claude Code，任选已安装的客户端。其他客户端手填命令和参数 | 使用服务绝对路径 |

当前包约 56 MiB，安装约 157 MiB，另需为 Chrome 配置和缓存预留空间。独立包自行携带服务所需运行时，客户端本身仍有各自的安装要求。本包使用 [PyInstaller 目录模式](https://pyinstaller.org/en/stable/operating-mode.html)。没有 Apple Developer ID 分发签名和公证，适合本地测试。未验证 Intel Mac、Windows、长期授权、全新系统或下载隔离条件下首次启动。不能保证在其他 Mac 上直接双击就能运行，不建议关闭系统保护。

### 安装与首次使用

1. 完整解压 `对应版本的 macOS arm64 压缩包`，保留 `_internal`。双击 `01-安装.command`，按提示选择客户端。已存在同名服务时保留原配置。
2. 双击 `02-登录.command`，在独立 Chrome 窗口自行登录。使用原有项目专用登录资料且已授权的用户可直接使用。重新登录会使旧计划失效。
3. 重新打开客户端，先试“用 melopilot 只读查找名为 test 的歌单，告诉我有几张”。要试预览可以说“预览给 test 追加 Kavinsky 的 Nightcall，先不要执行”。
4. 确认修改时，核对 Mac 本机弹窗。取消、超时或不能显示弹窗时不会发送写请求。任何聊天文字都不能代替本机弹窗的确认。

当前安装路径见安装包中的使用说明。手动注册时展开主目录并使用绝对路径，启动参数为 `--web` 和 `--manage`。仅传 `--web` 为只读模式。使用 `--doctor` 可检查内置驱动和浏览器，不能证明账号已授权。参考 [Codex MCP](https://developers.openai.com/codex/mcp/) 和 [Claude Code MCP](https://code.claude.com/docs/en/mcp)。

## 9 个 MCP 工具

保留三个查询工具 `search_songs`、`get_my_playlists`、`get_playlist_tracks`。以下四个调用只生成计划，参数都是明确对象，不用名称模糊选择已有歌单。

| 预览工具 | 需要的参数 | 约束 |
|---|---|---|
| `create_playlist` | name、catalog_ids，可选 source_storefront | 同名、缺曲或重复时停止 |
| `add_songs_to_playlist` | playlist_id、catalog_ids，可选 source_storefront | 保留已有顺序，与原列表或本批 ID 重复时停止 |
| `rename_playlist` | playlist_id、name | 保留歌单 ID，核对新名和完整曲序 |
| `remove_song_from_playlist` | playlist_id、position、catalog_id | 从 1 开始按位置和目录 ID 核对。目标有重复出现时拒绝，不移除资料库歌曲 |

`apply_playlist_change(plan_id, request_id)` 读取 10 分钟有效的计划，触发本地确认，复查目标快照、同名冲突与地区。客户端对同一执行意图必须复用相同 request_id。服务在发送请求前用 SQLite 记录提交状态，后续按歌单身份、名称、目录 ID、顺序和重复次数回读。不会因超时而再次提交。只有验证成功才报告 `verified`。

`get_operation(plan_id)` 查询结果。若看到 `outcome_unknown`，只用原编号继续核对。系统无法排除远端已生效时会保留目标占用，避免重复变更。相同浏览器配置忙时返回 `PROFILE_BUSY`。本地锁不能阻止其他设备同时修改。服务按专用浏览器、登录代次和地区隔离记录，未获得可验证的 Apple 永久账号标识。请勿在专用浏览器中途切换账号。

计划和操作快照保存在 `~/.config/melopilot/operations.sqlite`，包含私人歌单 ID、曲序和变更信息，不应提交或分享。计划过期不会自动删除历史记录。专用浏览器配置也保存在这一目录下。移除客户端注册不会清理云端数据。需要卸载时先退出相关客户端，分别运行以下已安装客户端对应的命令，再移除安装目录。保留仍待核查的操作记录。

```sh
codex mcp remove melopilot
claude mcp remove --scope user melopilot
```

## 本轮验证证据

- 源码自动化用例 59 项通过，原有 36 项、新增 23 项。包含通过 FastMCP 调用四类变更、模拟读回、实际 JavaScript 请求路径、客户端重复提交、响应丢失、确认中途发生外部改动、取消、超时、弹窗异常、过期、重复曲目拒绝、错序识别及单次移除恢复。离线 GTA VI 仍为 18/18。
- 在临时主目录解压并执行安装脚本，验证两个客户端的隔离注册。空运行时搜索路径下，独立版成功启动、完成 MCP 握手并读取离线数据。检查 6 个 Mach-O 文件，未发现指向系统外部绝对路径的动态库依赖。未卸载开发机原有 Python。
- 预览阶段，独立版使用专用 Chrome 真实读取 test，完成创建、追加、重命名和移除四种预览，预计条数分别为 3、4、3、2。此阶段未调用 apply。安装后再次读取，原三首曲目及顺序未变。
- 两个客户端均已注册用户级 `melopilot`。Codex app-server 返回 9 个工具。Claude Code 显示连接成功，按其持久配置中的启动命令独立握手也得到同样的 9 个工具。
- 第三轮已用独立脚本完成一次真实建单。正式 MCP 的建单功能仍只验证了预览和模拟提交。未提供删除整张歌单、删除资料库歌曲或自动回滚。

### 已安装的 0.3.0 独立版真实写入

用 Codex 注册的 `melopilot` 命令建立 STDIO 连接，发现 9 个工具。使用第三轮留存的歌单 ID 核对唯一的 `test`，原三首的目录 ID、ISRC 和曲序全部相符。开始前没有同名的 `test Updated`。

| 步骤 | MCP 结果 | 独立回读 |
|---|---|---|
| 追加 Kavinsky 的《Nightcall》 | `verified` | 同一歌单 3 → 4 首，原三首不变，新曲位于第 4 位 |
| 首次尝试改名为 `test Updated` | `cancelled`，未提交 | 原歌单仍名为 `test`，有 4 首 |
| 重新预览并确认改名 | `verified` | 新名唯一、ID 相同、4 首顺序不变，原名匹配 0 张 |
| 仅移除第 4 首《Nightcall》 | 首次提交后为 `outcome_unknown` | 重启 MCP 后仍为 4 首，原三首全部匹配，只多出《Nightcall》 |
| 用户手动从歌单移除《Nightcall》后查询原操作 | `get_operation` 返回 `verified` | ID 相同，恢复到原 3 首，目录 ID、ISRC 和顺序全部匹配 |
| 用已安装的 MCP 将 `test Updated` 改回 `test` | `verified` | `test` 唯一且 ID 与第三轮相同，原 3 首及顺序一致，`test Updated` 匹配 0 张 |

四步实测中，追加、改名、恢复原名通过。自动移除未通过，最终由用户手动完成。操作记录中的 `verified` 只说明回读结果与计划一致，不能证明这次移除由 MCP 完成。最终歌单已恢复到测试前的名称、曲目和顺序。

0.3.0 的 `cancelled` 无法区分取消、超时和弹窗不可用。后续源码保留该状态，分别增加 `USER_CANCELLED`、`CONFIRMATION_TIMEOUT`、`CONFIRMATION_UNAVAILABLE` 原因码。三种情况都不写入。修改后的 AppleScript 已在 Mac 编译通过，超时原因已实测，尚未部署到已注册的独立版。

### 源码中的受限恢复

首次移除结果不明确时，优先调用 `get_operation`。在原计划仍有效、独立核对后仍未生效且用户明确同意再尝试一次的情况下，可用原 `plan_id` 和原 `request_id` 调用 `apply_playlist_change`，显式指定 `retry_unverified_removal=true`。普通重试请省略此参数。此功能只适用于移除单个唯一成员。恢复弹窗前后分别检查地区、歌单 ID、名称、目录 ID、成员 ID 及顺序。若原请求已生效，只回读验证。再次提交前以同一事务记录恢复次数并保留原目标锁。即使重启后也最多允许一次受限重试。

恢复确认超时、取消或弹窗不可用时，`recovery_declined` 返回原因，原移除仍待核查。此时不消耗恢复写入次数。源码版的移除计划通过 `recovery_used` 指示是否已占用唯一一次恢复提交。不要直接清理数据库或解除目标锁。

本轮用源码版 MCP 完成两次确认超时测试，均未占用恢复次数。用户在第三次弹窗确认后，服务针对原计划执行了一次受限重试。回读仍有 4 首，未验证自动移除成功。测试共向同一歌单的同一成员发起两次移除，没有尝试删除资料库歌曲或重建歌单。现有证据不足以确定失败原因。后续建议只记录请求的状态码和已过滤的错误类别，区分服务拒绝、响应异常和同步延迟。

## 0.4.0 权限模式复测

- 66 项自动化测试通过。模拟 MCP 覆盖三种模式下四类写入的弹窗决策、只预览、重复调用、计划过期及模式变化。离线回归 18/18。
- 独立包使用空白用户目录时默认为智能模式。解压后用权限脚本依次切换为安全、全自动、智能，每次重新启动程序均读到相应设置。
- 真实测试使用全自动模式。按 Codex 注册命令建立 STDIO 连接，识别出 9 个工具。原 `test` 唯一，ID 与第三轮记录一致。尝试为已有曲目生成追加计划，收到 `DUPLICATE_TRACK`，未提交。
- 通过 MCP 将 `test` 改为 `test - Auto Check`，独立回读后恢复为 `test`。两次计划都返回 `ready_to_apply`、`confirmation_required=false`，两次提交均为 `verified`。
- 按 Claude Code 注册命令另起 STDIO 连接只读核验。最终 `test` 唯一，临时名称匹配 0 张，原 ID、三首曲目的目录 ID、ISRC 和顺序未变。此次未新增或移除歌曲，未测试 AI 客户端自身的确认界面。

## 0.4.1 自动移除修复与实测

旧实现沿用上游重排逻辑中的单曲移除请求，直接调用 `DELETE …/playlists/{id}/tracks/{library_song_id}`。旧脚本丢弃了响应并返回本地歌单 ID。旧日志证明目标选对且回读未生效，无法确定当时的 HTTP 状态码或服务端拒绝原因。本轮观察到网页版成功移除时使用 `DELETE …/playlists/{id}/tracks`，返回 HTTP 204。两者的请求路径不同。未保存请求体、完整网址或认证信息。

新版使用 [Apple Music 网页版的播放列表编辑功能](https://support.apple.com/zh-cn/guide/music-web/apdmc7b0b200/web)。程序在专用 Chrome 中核对歌单地址、标题、列表内每一行的曲库 ID 和目标曲名，打开目标行的“更多”菜单，定位唯一的“从播放列表移除”按钮。再次读取服务端快照并检查权限后，仅点击一次。没有通用删除按钮或旧请求路径作为备用。菜单无法识别、列表未完整显示或曲序发生变化时停止。仅记录响应方法、路径类别和状态码，最终通过歌单回读判断结果。

本轮使用 0.4.1 独立版，模式为 `auto`，通过 Codex 的注册命令建立真实 STDIO 连接。

| 步骤 | 结果 |
|---|---|
| 初始读取 | 唯一的 `test` 与第三轮 ID 一致，原 3 首目录 ID、ISRC 和顺序匹配 |
| 追加 | Kavinsky 的《Nightcall》只追加一次，3 → 4 首，`verified` |
| 移除前独立回读 | 第 4 位为唯一的《Nightcall》，目录 ID 为 `1442447970`，前 3 首未变 |
| 只移除第 4 首 | 4 → 3 首，`verified`，`recovery_used=false`，两次写入均为 `confirmation_required=false` |
| 按 Claude Code 的注册命令另起连接 | 同一张 `test`，恢复原 3 首，目录 ID、ISRC、曲序全部一致 |

72 项自动化用例通过。真实写入验证覆盖中国区简体中文网页、小型可编辑歌单和唯一的末尾曲目。未验证长歌单、协作歌单及其他界面语言。Apple 网页结构变化可能使菜单定位失效。
