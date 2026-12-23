# MeloPilot

在 Codex 或 Claude Code 里用自然语言管理 Apple Music 歌单。支持搜索、建单、追加、改名、单曲移除和操作回读。

## 快速开始

1. 在 Apple 芯片 Mac 上从源码运行 `packaging/macos/build.sh` 生成独立包。构建需要 Python 3.13 和 uv。已获得安装包的用户可直接解压。
2. 打开 `01-安装.command`，选择要注册的客户端。首次使用请通过 `02-登录.command` 在专用浏览器窗口登录。
3. 重启客户端，输入“用 melopilot 的 get_status 检查登录状态”。需要切换权限时可使用 `03-权限模式.command`。

## 项目来源

基于 [davenadkarni/apple-music-mcp 的固定版本 db7d89f](https://github.com/davenadkarni/apple-music-mcp/tree/db7d89fc70978fc3851b50f08336fe423b0e78bb) 二次开发，沿用 [MIT 许可](LICENSE)。主入口为 `server.py`，默认使用离线曲库。单独使用 `--web` 开放四个只读工具，`--web --manage` 开放 13 个工具，含登录与按权限管理歌单。当前工作树不依赖另一个上游仓库。

## Mac 独立版与歌单管理

普通用户可使用 `dist/MeloPilot-0.5.2-macOS-arm64.zip`，无需自行安装服务所需的 Python、uv、Node 或 Playwright。需要 Chrome、可用的 Apple Music 账号和支持本地 MCP 的客户端。当前为 Apple 芯片 Mac 本地测试版，未做分发签名和公证。详见[历史安装与歌单实测记录](docs/management-round-4.md)。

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

## 0.5.1 操作历史与中断恢复

管理模式新增两项工具。可以说“用 melopilot 查看最近十次操作”或“核查上次中断的操作，不要重复写入”。

- `list_operations` 按最后一次状态变化从新到旧返回计划编号、名称、类型、数量和状态。默认返回最近 10 条已提交或取消的记录，单页上限 50 条。传 `pending_only=true` 只查待核查记录，`include_previews=true` 可包含预览。把 `next_before` 用作下一页的 `before`。
- `recover_operations` 逐项回读当前范围内待核查的操作，每次默认 3 条，最多 5 条。仅更新本地记录。原请求已经生效时会标记为 `verified`。未变化、部分写入、顺序异常、同名冲突或暂时无法读取时保留待核查状态及目标锁。不会重发、补写或撤销云端操作。
- `get_operation(plan_id)` 查看具体差异与状态时间线。时间采用 Unix 秒。旧版本迁移的记录仅有迁移前的最后状态，未知变更时间为 null。计划创建时间由原有的 10 分钟有效期推算。

历史保存在本机操作数据库中，按浏览器、登录代次和地区区分。重新登录后旧代次的历史不会出现在当前范围内。查询仍需有效的网页连接。不要分享数据库或将其加入版本库。

## 0.5.0 状态与登录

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
