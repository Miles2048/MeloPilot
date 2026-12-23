# MeloPilot v0.9.0 · 同步、备份与撤销

适用于 Apple 芯片 Mac 的预览版。需要 Chrome、Apple Music 账号，以及 Codex 或 Claude Code 等本地 MCP 客户端。独立包自带运行环境，无需另装 Python。

## 安装与升级

1. 在下方 Assets 下载 `MeloPilot-0.9.0-macOS-arm64.zip`，完整解压，保留 `_internal` 目录。GitHub 自动生成的 Source code 压缩包仅含源码。
2. 双击 `01-安装.command`，按提示选择客户端。若已注册旧版本，请在客户端将程序路径更新到个人目录下的 `Library/Application Support/MeloPilot/0.9.0/MeloPilot`，参数保持 `--web --manage`。
3. 首次使用时双击 `02-登录.command`，在专用 Chrome 窗口自行登录。重启客户端后说“用 MeloPilot 检查登录状态和版本”。使用 `03-权限模式.command` 切换写入权限。

本包未做 Apple Developer ID 签名和公证，macOS 可能阻止运行。请保留系统安全设置。可参阅 [README](https://github.com/Miles2048/MeloPilot/blob/v0.9.0/README.md) 从源码运行。下载同名 .sha256 文件后，可在下载目录执行 `shasum -a 256 -c MeloPilot-0.9.0-macOS-arm64.zip.sha256` 核对文件。

## 可以试试

- “同步歌单和资料库，告诉我这次更新了多少。” 歌单按修改时间复用缓存。资料库同步需检查所有分页，按变化更新本地记录。
- “排除测试歌单，给我写一份 HTML 音乐手记。” 也可以点名单张歌单，要求 AI 推荐新歌。
- “备份我的通勤歌单，导出 JSON 或 CSV。” 保存曲目顺序与歌曲信息，不包含音频。
- “预览撤销上次追加，先别执行。” 追加、改名和移除前自动备份，撤销继续使用权限确认和回读验证。

## 使用边界

支持撤销本版核验过的最近一次改名、追加或尾曲移除。批量追加从尾部逐首撤销。移除中间歌曲后，可选择补到末尾或按原顺序新建副本。新建副本要求曲目非空、目录 ID 唯一且完整。无法撤销新建歌单。备份与登录代次绑定，重新登录前建议导出重要清单。暂不支持从导出文件导入。

默认智能权限下创建、追加和改名无需本机弹窗，移除需要确认。请只连接信任的客户端。

## 维护者发布说明

大文件上传中断时，可将已验证的 ZIP 按顺序切分为后缀为 `.part00`、`.part01` 等的分段，连同原始 `.zip.sha256` 上传到相同版本。手动运行 Assemble verified macOS release，输入不含 v 的版本号及本地 SHA-256。工作流仅拼接文件和核对摘要，不执行包内代码，也不覆盖已有安装包。确认 GitHub 返回的完整文件摘要后可移除临时分段。
