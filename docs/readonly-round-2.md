# 第 17.2 节 · Mac 真实账号只读验收

2026-12-23 · macOS arm64 · Google Chrome 158.0.8127.108 · 项目工作树基于 db7d89f

**结果**　用户在项目专用 Chrome 窗口登录后，关闭授权窗口，再启动浏览器和 MCP 服务。两次独立核对的结果一致。MusicKit 和账号商店地区查询均返回 `cn`，精确同名歌单 GTA VI 只有一张，18 首曲目的中国区目录 ID 与手册第 6 节逐项吻合。无缺失、多余、错序或目录 ID 不明项。

## 曲目比对

通过 Python MCP 客户端连接 `server.py --web`，先按名称筛选，唯一匹配后才按返回的资料库歌单标识读取。按原序比较公开目录 ID、曲名和艺人。18 首均返回 ISRC，手册提供可比对的两首均相符。其余 16 首以目录 ID 为核验依据。

| 序号 | 实际曲名 | 实际艺人 | 中国区目录 ID | 结论 |
|---|---|---|---|---|
| 1 | Love Is A Long Road | Tom Petty | 1807108572 | 一致 |
| 5 | Crockett's Theme | Jan Hammer | 1604292352 | 一致 |
| 15 | Danza Kuduro (feat. Lucenzo) | Don Omar | 1582910596 | 合作艺人列在曲名中，ISRC 为 USUM71020778 |
| 18 | Conga | Miami Sound Machine & Gloria Estefan & Miami Sound Machine | 254813665 | 署名顺序不同且乐队名重复，ISRC 为 USSM18500167 |

两处差异只涉及显示文字。此次未执行实时跨区重新选曲，也未验证其他设备的同步情况。没有调用创建、追加、修改、移除或删除操作。记录不保存私人歌单 ID、无关歌单、账户标识或登录材料。

## 两个客户端的工具发现

- Codex CLI 0.179.0 的 app-server 返回三个工具名称。
- Claude Code 2.0.76 报告已连接。其状态响应未列出工具名，另在本地 STDIO 传输中核对了该客户端请求的工具列表响应，只记录工具名。
- 两者均收到 `search_songs`、`get_my_playlists`、`get_playlist_tracks`。两个产品客户端仅做工具发现，真实资料库核对由独立 MCP 客户端完成。

## 配置与后续使用

- 项目专用 Chrome 配置保存在 `~/.config/melopilot/chrome/`，只在本机使用。已验证本轮关闭并重启后可读，未验证长期有效期、撤销和系统重启。
- Chrome 通道变量仅对验证进程生效。两个客户端使用临时目录或启动参数，没有向日常配置注册服务器。验证进程已退出，普通客户端之后不会因此自动获得此服务。
- 默认运行 `server.py` 仍使用离线数据。网页只读服务需要显式传入 `--web`。见 [README](../README.md)。
