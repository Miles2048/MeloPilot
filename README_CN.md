# MeloPilot

**简体中文** · [English](README.md)

## 让 Codex 或 Claude Code 帮你安装

**[AI 配置指南](https://github.com/Miles2048/MeloPilot/blob/main/AI_SETUP.md)** · 复制下面这段话给 AI。

```text
请阅读以下指南，在这台电脑上为当前 AI 客户端安装并配置 MeloPilot。自动识别平台、校验安装包、复用已有配置。需要登录时打开窗口让我自己登录，最后只读验证，不修改歌单。
https://raw.githubusercontent.com/Miles2048/MeloPilot/main/AI_SETUP.md
```

**[Windows x64](https://github.com/Miles2048/MeloPilot/releases/download/v0.10.0/MeloPilot-0.10.0-Windows-x64.zip)** · **[macOS Apple silicon](https://github.com/Miles2048/MeloPilot/releases/download/v0.10.0/MeloPilot-0.10.0-macOS-arm64.zip)** · [v0.10.0 Release](https://github.com/Miles2048/MeloPilot/releases/tag/v0.10.0)

**用自然语言整理 Apple Music，也给自己的音乐收藏写一封信。**

MeloPilot 是运行在本机的 MCP 服务。连接 Codex 或 Claude Code 后，你可以让 AI 读懂歌单之间的联系，挑选新歌，生成可离线阅读的 HTML 报告，也可以明确要求它创建或修改歌单。

[Windows x64](#windows-x64-预览版) · [Mac 快速开始](#快速开始) · [私人音乐手记](#私人音乐手记) · [按歌单推荐音乐](#按歌单推荐音乐) · [权限模式](#权限模式) · [源码快速复测](#源码快速复测)

## 最近更新

| 版本 | 新能力 | 可以这样说 |
| --- | --- | --- |
| v0.10.0 | 私人音乐手记 2.0，资料库与歌单双视角、情绪地图、专辑拼贴和分享海报 | “给我做一份完整音乐画像，排除测试歌单，附一张分享海报。” |
| v0.9.0 | 增量同步、写入前自动备份、撤销预览、按原曲序恢复副本和 JSON / CSV 导出 | “备份「夜班电台」，再预览撤销上一次追加，先不要执行。” |
| v0.7.0 | 私人音乐手记。按歌曲资料库、全部歌单或自选歌单生成 HTML，附专属封面、音乐来信和可选推荐 | “把「夜班电台」和「周日清晨」放在一起写，看看这两张单子有什么意外的相似之处。” |
| v0.6.0 | 全量分页、模糊搜索、歌单详情、歌曲元数据、偏好统计和跨歌单查重 | “找出我的公路歌单，看看哪些录音也出现在其他歌单里。” |
| v0.6.0 | 批量匹配 AI 推荐曲目，核对所在地区的曲库与录音版本 | “推荐五首新歌，排除已有录音。如果有现场版和录音室版，优先选录音室版。先给我看，不添加。” |

## Windows x64 预览版

面向 Windows 10 和 11 的 x64 电脑。直接下载上方 Windows ZIP，解压到固定的个人目录，保留与 MeloPilot.exe 同级的 _internal 文件夹。便携包内置运行环境，未签名，请保留系统安全设置。

1. 安装 Chrome。双击 `01-register.cmd`，为已安装的 Codex 或 Claude Code 命令行客户端注册。也可以手动配置 MeloPilot.exe 的绝对路径和两个独立参数 `--web`、`--manage`。只读模式仅传 `--web`。
2. 双击 `02-login.cmd`，在专用 Chrome 窗口自行登录，重启客户端后查询 `get_status`。
3. 双击 `03-mode.cmd` 查看或切换权限。默认智能模式移除歌曲时弹窗，Windows 确认框默认选否，45 秒后超时取消。
4. 登录、缓存与操作记录保存在 `%USERPROFILE%\.config\melopilot`。报告与导出文件位于用户目录下的 MeloPilot Reports 和 MeloPilot Backups。

如需从源码构建，在干净的仓库中使用 Python 3.13 x64、uv 和 PowerShell 7 运行 `./packaging/windows/build.ps1`。云端自动测试不登录真实账号。

## 快速开始

需要 Google Chrome、可用的 Apple Music 账号，以及支持本地 MCP 的 Codex 或 Claude Code。读取真实收藏和匹配歌曲需要联网。使用独立包无需另装 Python、uv、Node 或 Playwright。

1. **准备程序。** 已获得 `MeloPilot-0.10.0-macOS-arm64.zip` 的用户直接解压。GitHub 的源码 ZIP 不含独立程序。从源码构建时需安装 Python 3.13 和 uv，在仓库根目录运行 `packaging/macos/build.sh`，生成的安装包位于 `dist/`。当前测试版未做 Apple 分发签名和公证。
2. **安装并登录。** 双击 `01-安装.command` 选择客户端，再用 `02-登录.command` 打开专用浏览器并自行登录。可用 `03-权限模式.command` 更改默认的智能模式。
3. **验证连接。** 重启客户端，说“用 MeloPilot 检查登录状态，再列出我的歌单”。确认 `state` 为 `ready` 且 `library_access` 为 `true`。
4. **试一份报告。** 说“给我的歌单「夜班电台」写一份 HTML 音乐手记，附上本地链接，不修改歌单”。将示例名称替换为自己的歌单名。

**从旧版升级**　安装器会保留已有的同名注册。安装后把客户端中 melopilot 的程序路径更新为 `~/Library/Application Support/MeloPilot/0.10.0/MeloPilot`（把 ~ 展开为个人目录），参数保持 `--web --manage`。重启后用 `get_status` 核对版本。无须特意重新登录。

## 同步、备份和撤销

这些功能在管理模式下提供。你可以直接说“同步歌单和资料库”“把上次备份导出成 CSV”或“预览撤销上次改名”。

| 工具 | 行为 |
| --- | --- |
| `sync_music_cache` | 选 playlists、library 或 both。歌单每次核对列表，重读新增、变更、缺少修改时间或已满 24 小时的歌单。force 可强制刷新。删除的歌单从缓存中移除 |
| `backup_playlist` | 读回当前歌单，按原顺序保存本地快照。已有歌单的追加、改名、移除也会在提交前自动备份。保存失败时停止写入 |
| `list_playlist_backups` / `get_playlist_backup` | 按歌单分页查找备份或读取完整曲目清单。自动备份编号等于原操作的 plan_id |
| `export_playlist_backup` | 在个人目录的 MeloPilot Backups 下生成 JSON 或 CSV，不含音频。导出供查阅，暂不支持从文件导入 |
| `restore_playlist_backup` | 预览按原曲序新建副本，保留原歌单。要求曲目非空、目录映射齐全且没有重复目录 ID。无法精确还原时停止 |
| `undo_playlist_change` | 输入原 plan_id，预览撤销本版本中该歌单最近一次已核验的修改。仍须通过 apply_playlist_change 执行，遵循原有权限与回读流程 |

**撤销边界**　改名可恢复旧名。批量追加从末尾逐首撤销，每次核验后用原计划编号继续，直到 remaining_after_step 为 0。尾曲可补回原位。若移除了中间曲目，可选择新建有序副本，或明确允许补回末尾。遇到曲序、成员或名称变化时会停止。无法自动撤销新建歌单。网页版若无法加载完整曲序或存在无法识别的曲目，移除可能受限。

**数据新鲜度**　歌单报告默认使用增量同步，force_refresh 可绕过缓存。歌曲资料库没有可依赖的增量游标，同步时仍会读取全部分页，只更新本地发生变化的记录。资料库报告默认实时读取，要求使用上次快照时传 use_saved_library，报告会标明时间。同步和读取缓存仍需当前登录有效。备份、写入前核对和结果验证均直接读取云端。

**本地隐私**　缓存、备份与操作日志保存在 `~/.config/melopilot/operations.sqlite`，按浏览器、登录代次和地区隔离。重新登录后旧代次的备份无法在当前会话中使用。重要歌单建议提前导出。清理数据库也会移除备份和未完成的操作记录，请勿分享该文件。

## 私人音乐手记

### 2.0 完整音乐画像

> 给我做一份完整音乐画像。排除测试歌单，写一封音乐来信，选几个适合夜晚的听歌场景，另存一张分享海报。不要修改歌单。

手记 2.0 会把你收藏的整张专辑和亲手选进歌单的曲目放在两个视角里。比如，一张游戏原声可能占了资料库的大半，而你自己挑出的歌里，最常出现的是独立乐队。可以切换统计视角，看看拿开这张专辑后，哪些名字会浮上来。

| 打开手记 | 可以探索什么 |
| --- | --- |
| 专辑拼贴 | 最多九张真实封面，内嵌在 HTML 中，离线也能看 |
| 音乐来信与情绪地图 | 从具体歌曲写起，点场景里的歌单名即可跳到对应选曲 |
| 双视角统计 | 分别查看资料库和歌单中的艺人、曲风与发行年代 |
| 收藏日历 | 比较有同步记录的月份，第一次同步建立基线 |
| 分享海报 | 可选独立 SVG，展示音乐标签和汇总数字，省去私人歌单与曲目清单 |

使用 `prepare_music_report(scope="portrait")` 同步已收藏歌曲和全部歌单。可传 exclude_ids 排除测试歌单。两个来源分开统计，避免把同一首歌重复相加。若一张专辑名占至少四分之一且有至少三首，另有其他作品时，可切换查看移开该专辑后的分布。

`generate_music_report` 支持 personality（简短音乐标签）、moods（最多六组 label、description 和逗号分隔的歌单序号 groups，从 1 开始），以及 share_poster（单独生成不包含歌单及歌曲清单的 SVG 海报）。正文由 AI 根据收藏撰写，分享前请自行检查文字。默认从 Apple 图片服务读取并内嵌最多九张专辑缩略图。可用 include_artwork=false 关闭，图片不可用时回退到程序绘制的封面。报告可离线打开，支持明暗切换。

收藏日历在本机保留最近 13 个有同步记录的月份，按每月最后一次同步的资料库歌曲 ID 比较增减。只记录快照之间的净集合变化，不包含两次同步之间先增后删的歌曲，不推测此前月份或播放量。首次使用只有基线。使用快照或生成完整画像需有效登录。

打开后可以读一封写给你的信，查看常见艺人和发行年代，展开各张歌单浏览代表曲目。还可以让 AI 附上带 Apple Music 链接的推荐歌曲。生成报告不会添加歌曲。

**选对范围**会让画像更贴近你的目的。想看整张专辑和未加入歌单的收藏，选歌曲资料库。想知道哪些歌曲反复出现在不同场景，选全部歌单。想记录一个特定主题，点名一张或几张歌单即可。

- “给我的整个歌曲资料库写一封音乐来信，生成 HTML。”
- “分析所有歌单，排除两张测试歌单，每张附 5 首推荐，别添加。”
- “只写「雨天散步」这张歌单，像唱片内页一样，少写数字。”

**隐私与统计口径**　服务在本机生成文件。歌单名、统计和样本会返回给当前 AI 客户端，处理方式取决于客户端及模型设置。报告按可用的录音编号、目录 ID 或资料库 ID 合并重复收录，保留原始位置总数。整张专辑可能影响艺人排名。收藏数量不能说明播放频率。

<details>
<summary>开发者参考 · 报告工具与参数</summary>

在 `--web --manage` 模式下，客户端先调用 `prepare_music_report`。范围可选 `library`（资料库中保存的歌曲）、`all_playlists`（全部歌单，可用 exclude_ids 排除），或 `selected`（playlist_ids 指定一张或多张）。两种来源的歌曲可能重叠，不能直接相加。准备结果包含统计与每组至多 8 首样本，返回给当前 AI 客户端。大歌单集可能需要较长时间。没有读取播放历史。

AI 根据素材撰写标题、正文和可选的逐单短评，按需核对推荐歌曲。在同一连接中用 `generate_music_report` 输出。可选 recommendation_ids 或按组排列的 group_recommendation_ids，每批最多 10 首。报告素材在进程内保留最近 4 份，编号有效期 30 分钟。仅生成报告无需提交任何歌单操作。

</details>

HTML 保存在个人目录的 `MeloPilot Reports` 文件夹，每次新建文件，仅本人可读写。打开文件即可离线阅读，点击歌曲链接需联网。分享前请检查其中的私人歌单和歌曲信息。

## 按歌单推荐音乐

登录后可说“读完我的全部歌单，按歌单分析偏好，每张推荐五首，只给链接，不添加”。AI 客户端负责挑歌。MeloPilot 提供以下只读工具，歌单与曲目信息会返回给正在调用工具的客户端。

| 工具 | 用法 |
| --- | --- |
| `list_playlists` | 可用 query 模糊搜索名称。按 next_offset 继续读取，直到返回 null |
| `get_playlist_info` | 核对名称、说明、可编辑状态、修改时间和实际曲目数 |
| `get_track_details` | 按输入顺序查最多 100 个目录 ID，返回流派、发行日期、录音编号和链接，缺失项标记 missing |
| `analyze_playlist` | 统计艺人、流派和发行年代。多标签可能重复计数，曲目数量不代表播放频率 |
| `compare_playlists` | 比对 2 至 25 张歌单，按目录 ID 或 ISRC 识别跨单重复录音，另报无法识别的数量 |
| `resolve_tracks` | 每批匹配最多 10 对 title 和 artist，遇到多种录音或非精确匹配时返回候选供核对 |

结合 `get_playlist_tracks` 核对已有歌曲和版本。用户要求添加后，才对可编辑歌单调用 `add_songs_to_playlist` 生成批量追加计划，沿用现有确认与回读流程。只需分析时可用 `--web` 启动，完全关闭写入工具。

## 项目来源

基于 [davenadkarni/apple-music-mcp 的固定版本 db7d89f](https://github.com/davenadkarni/apple-music-mcp/tree/db7d89fc70978fc3851b50f08336fe423b0e78bb) 二次开发，沿用 [MIT 许可](LICENSE)。主入口为 `server.py`，默认使用离线曲库。单独使用 `--web` 开放 10 个只读工具，`--web --manage` 开放 28 个工具，含登录与按权限管理歌单。当前工作树不依赖另一个上游仓库。

## Mac 独立版与歌单管理

支持新建歌单、批量追加、改名和从歌单移除单曲。操作完成后会回读核对。详见[历史安装与歌单实测记录](docs/management-round-4.md)。

### 权限模式

双击安装包中的 `03-权限模式.command` 可以查看或切换模式。设置对本机当前用户的所有新版管理客户端生效。新用户默认使用智能模式。客户端自身的授权设置独立生效。

| 模式 | 新建、追加、改名 | 从歌单移除单曲 |
|---|---|---|
| 安全 `safe` | 弹窗确认 | 弹窗确认 |
| 智能 `smart`（默认） | 自动 | 弹窗确认 |
| 全自动 `auto` | 自动 | 自动 |

三种模式均允许查询。仅使用 `--web` 的只读入口不会获得写入能力。全自动模式下，任何接入本机管理服务的客户端都能直接执行已开放的歌单变更。删除整个歌单和删除资料库歌曲均未开放。

服务把模式保存在 `~/.config/melopilot/permission-mode`。文件不存在时采用智能模式，配置无效或读取出错时采用安全模式。也可运行独立程序的 `--show-mode` 查看当前模式，或单独运行 `--set-mode safe`、`--set-mode smart`、`--set-mode auto`。MCP 工具没有修改权限的参数。

四类变更先生成计划，明确要求只预览时应停在此处。收到执行请求后，客户端用 `apply_playlist_change` 提交计划。`ready_to_apply` 表示免弹窗，`awaiting_confirmation` 表示服务会弹窗。计划创建时的模式与当前设置不一致时需要重新预览。未知结果只用原编号调用 `get_operation` 回读。已安装的程序与工作区分离，改源码后需重新打包部署。

真实账号已验证向现有歌单追加歌曲、改名和从歌单移除单曲。0.4.1 通过网页版的曲目菜单移除歌曲，要求目标唯一、完整曲序与计划相符、能识别明确的移除按钮。未完整加载的长歌单、其他界面语言或缺少目录映射的曲目可能无法操作。遇到 `outcome_unknown` 时请保留原计划编号，只用 `get_operation` 核查。详见[0.4.1 真实验证](docs/management-round-4.md#041-自动移除修复与实测)。

构建独立版时在项目根目录运行 `packaging/macos/build.sh`。脚本使用 uv 的 build 依赖组，构建和验证目录版，并加入安装、登录脚本和许可材料。不要将浏览器配置或 SQLite 数据库打包。

## 源码快速复测

使用 Python 3.13 和 uv。首次准备依赖可能联网，已有缓存可在 sync 命令中加入 `--offline`。测试直接使用 Playwright 包中自带的 Node 运行 MusicKit 代码，无需下载浏览器、登录或注册客户端。

```sh
export UV_CACHE_DIR="$PWD/.uv-cache"
uv sync --frozen --python 3.13
.venv/bin/python -m unittest discover -v
.venv/bin/python regression.py --preview
.venv/bin/python probe.py
```

- 测试故意请求未注册的工具。客户端发出的 `not listed` 警告对应拒绝用例。
- `regression.py` 通过与 MCP 相同的读取和匹配逻辑核对 18 首歌。加 `--preview` 可查看手册第 10.3 节三曲样本的建单请求体。预览没有提交路径。
- `probe.py` 对离线、网页和旧版兼容入口逐个握手并核对工具名称。探针使用临时用户目录，阻止服务进程启动浏览器和访问网络。仅在具有干净的原始 `.upstream` 对照库时，可加 `--compare-upstream` 核对上游 13 项工具。
- 运行 `./run.sh` 或 `.venv/bin/python server.py` 会启动离线 STDIO 服务，等待 MCP 客户端发来请求。`readonly_server.py` 兼容第一轮启动命令。

## 三个歌曲和歌单查询工具

| 工具 | 参数和行为 |
|---|---|
| `search_songs` | `query` 和可选的 `limit`（1–25），返回候选曲目 |
| `get_my_playlists` | 按 `name` 精确匹配，网页模式必填，结果可有多个同名项 |
| `get_playlist_tracks` | 单传 `playlist_id` 读取有序曲目。同时传 `expected_ids` 和 `source_storefront` 时，返回跨区匹配和差异报告 |

离线样本歌单 ID 为 `offline-gta-vi`。预期来源 ID 向量见 [测试夹具](tests/fixtures/gta_vi.json)。比对依据为目录 ID，保留重复次数及顺序。存在未决项或私人曲目缺少目录对应时返回 `incomplete`，禁止使用资料库 ID 冒充目录 ID。18 首离线回归不代表真实资料库已验证。

## 操作历史与中断恢复

管理模式新增两项工具。可以说“用 melopilot 查看最近十次操作”或“核查上次中断的操作，不要重复写入”。

- `list_operations` 按最后一次状态变化从新到旧返回计划编号、名称、类型、数量和状态。默认返回最近 10 条已提交或取消的记录，单页上限 50 条。传 `pending_only=true` 只查待核查记录，`include_previews=true` 可包含预览。把 `next_before` 用作下一页的 `before`。
- `recover_operations` 逐项回读当前范围内待核查的操作，每次默认 3 条，最多 5 条。仅更新本地记录。原请求已经生效时会标记为 `verified`。未变化、部分写入、顺序异常、同名冲突或暂时无法读取时保留待核查状态及目标锁。不会重发、补写或撤销云端操作。
- `get_operation(plan_id)` 查看具体差异与状态时间线。时间采用 Unix 秒。旧版本迁移的记录仅有迁移前的最后状态，未知变更时间为 null。计划创建时间由原有的 10 分钟有效期推算。

历史保存在本机操作数据库中，按浏览器、登录代次和地区区分。重新登录后旧代次的历史不会出现在当前范围内。查询仍需有效的网页连接。不要分享数据库或将其加入版本库。

## 状态与登录

- 在客户端说“用 melopilot 的 get_status 检查登录状态”。网页只读和管理模式都支持。工具检查浏览器、商店地区、权限模式和资料库访问。它最多请求一条歌单记录做检查，不返回私人歌单内容。服务能应答不等于账号可用，请检查 `state` 和 `library_access`。
- `ready` 表示资料库可读。`login_required` 表示需要登录，`login_expired` 表示当前工作进程之前检测到授权，随后发现授权失效。此时可以说“用 melopilot 的 start_login 打开登录窗口”，在专用浏览器自行登录后再查状态。仅管理模式支持此工具。也可以双击 `02-登录.command`。重新登录会使旧计划失效，写入结果不明时不要直接重发。
- `login_in_progress` 表示正在登录。`access_denied` 表示资料库拒绝访问，请检查账号权限。`busy` 表示另一客户端正在使用浏览器。`unavailable` 表示浏览器、网络或读取异常，查看 `reason` 进一步排查。状态查询不会自动弹窗、退出账号或重复执行原来的写入。
- macOS 上每个 MCP 连接按需启动一个串行工作进程。浏览器空闲约 90 秒、连接结束或另一客户端请求交接时释放。正在执行的操作不会被交接打断。移除操作完成后也会关闭浏览器以清理菜单状态。`browser_reused` 标记本次是否复用，`browser_starts` 统计当前工作进程的启动次数。握手和列出工具无需浏览器。

## 网页模式的边界

`--web`（兼容别名 `--upstream`）选择整合后的浏览器后端。仅握手不会启动浏览器。首次使用在专用窗口登录。登录与读取都使用 `APPLE_MUSIC_BROWSER_CHANNEL`，可选 `chrome`（默认）、`msedge` 和 `chromium`，须已安装对应浏览器。macOS Chrome 已完成两次真实只读核验，结果见[第二轮验收记录](docs/readonly-round-2.md)。Edge、Chromium 及长期授权有效性尚待验证。

登录会在 `~/.config/melopilot/<通道>/` 创建专用浏览器配置，内含敏感登录数据。请勿分享、提交或同步此目录。不会加载日常浏览器配置或原项目的授权文件。登录窗口会检查 MusicKit 授权状态，并以一次限量资料库读取验证可用性。同一配置应避免多个浏览器进程同时打开。

## 源码继承关系

| 原实现 | 当前代码与改动 |
|---|---|
| FastMCP、STDIO、工作进程通信 | [server.py](server.py) 保留上游进程结构，源码使用项目 Python，独立版复用内置程序，工作进程按模式限制操作 |
| 登录和 MusicKit 授权检查 | [auth.py](auth.py) 与 [browser_worker.py](browser_worker.py) 共用浏览器选择与专用配置，同一连接连续调用复用页面 |
| 搜索、分页、不同响应格式 | 从上游 server.py 提取到 [musickit.js](music_mcp/musickit.js)，加入地区检查、分页完整性和名称过滤 |
| 移动歌单中的每批 25 首 ID 转换 | 仅提取只读查询，按资料库 ID 建索引并还原每一次出现，保留缺失位置 |
| 创建和追加的请求结构 | [planner.py](music_mcp/planner.py) 按上游格式生成离线预览，使用已匹配的目录 ID，未决项阻止生成请求体 |
| 第一轮模拟、解析、核验 | [library.py](music_mcp/library.py) 连接 [FakeProvider](music_mcp/provider.py)、网页提供者和[同一套匹配器](music_mcp/resolver.py) |

跨区查询参考 Apple 的[按目录 ID 查询](https://developer.apple.com/documentation/applemusicapi/get-multiple-catalog-songs-by-id)与[按 ISRC 查询](https://developer.apple.com/documentation/applemusicapi/get-multiple-catalog-songs-by-isrc)。真实账号已验证按名称筛选、曲目读取和资料库到目录 ID 的映射。实时跨区选曲仍仅有模拟响应测试。

管理模式的[变更流程](music_mcp/operations.py)和[限定写入请求](music_mcp/submit.js)复用上游创建、追加和改名的请求格式。[单曲移除](music_mcp/removal.py)使用 Apple Music 网页版的歌单内菜单。未开放整张歌单删除、重排、文件夹管理、导入和封面。原始源码可从 Git 历史查阅，例如 `git show db7d89f:server.py`。第一轮原始结果保留在[历史验收记录](docs/offline-round-1.md)，其中的独立对照目录和依赖配置只适用于当时版本。
