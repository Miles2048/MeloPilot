#!/bin/zsh
set -eu
exe="$HOME/Library/Application Support/MeloPilot/0.10.0/MeloPilot"
if [[ ! -x "$exe" ]]; then
  echo "请先双击 01-安装.command。"
  exit 1
fi
echo "请在专用 Chrome 窗口里登录 Apple Music。窗口关闭后，可通过 get_status 核对登录状态。"
"$exe" --login
