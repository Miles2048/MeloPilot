# 私人音乐手记 2.0 · Personal Music Journal 2.0

[中文说明](https://github.com/Miles2048/MeloPilot/blob/main/README_CN.md) · [English guide](https://github.com/Miles2048/MeloPilot/blob/main/README.md)

**[AI 快速配置 / AI setup](https://github.com/Miles2048/MeloPilot/blob/main/AI_SETUP.md)**

[Windows x64 ZIP](https://github.com/Miles2048/MeloPilot/releases/download/v0.10.0/MeloPilot-0.10.0-Windows-x64.zip) · [Apple silicon ZIP](https://github.com/Miles2048/MeloPilot/releases/download/v0.10.0/MeloPilot-0.10.0-macOS-arm64.zip)

Windows 10/11 x64 预览版已补充至同一版本。解压到固定目录，依次运行 `01-register.cmd`、`02-login.cmd`。便携包未签名。Windows 源码来自 [f45526c](https://github.com/Miles2048/MeloPilot/commit/f45526c)，原 Mac 标签保持不变。

> 给我做一份完整音乐画像，排除测试歌单，写一封音乐来信，附上分享海报。

- 分开统计资料库和歌单。大专辑占比较高时，可以切换视角。
- 离线 HTML 包含专辑封面拼贴、明暗主题、情绪地图和可展开的歌单。可另存 SVG 分享海报。
- 收藏日历保留最近 13 个有同步记录的月份，第一月建立基线。画像依据收藏，不读取播放次数。

在下方 Assets 下载 `MeloPilot-0.10.0-macOS-arm64.zip`，保留完整目录。升级时请将现有 MCP 注册指向个人目录下的 `Library/Application Support/MeloPilot/0.10.0/MeloPilot` 并重启客户端。此 Apple 芯片 Mac 预览版未做 Developer ID 签名和公证。

> Create my full music portrait. Exclude test playlists, write a letter and save a separate poster.

Compare your saved library with your playlists. Explore the mood map, embedded album art, light and dark themes, and an optional SVG poster. The collection calendar compares monthly snapshots, starting with a baseline. Listening history is not used.

For the unsigned Windows x64 preview, extract the ZIP to a permanent folder, run `01-register.cmd`, then `02-login.cmd`. The Windows package was built from commit f45526c after the original tag. On Mac, download the Apple silicon ZIP under Assets. Existing installations need the new executable path shown above. This preview is not Developer ID signed or notarized. Keep system protections enabled.

```sh
shasum -a 256 -c MeloPilot-0.10.0-macOS-arm64.zip.sha256
```
