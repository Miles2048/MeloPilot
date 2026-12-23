#!/bin/zsh
set -eu
exe="$HOME/Library/Application Support/MeloPilot/0.10.0/MeloPilot"
if [[ ! -x "$exe" ]]; then
  echo "请先双击 01-安装.command。"
  exit 1
fi
echo "当前模式 $("$exe" --show-mode)"
echo "1  安全 safe   每次写入均需本机确认"
echo "2  智能 smart  默认模式，仅移除歌曲时需本机确认"
echo "3  全自动 auto 所有已开放的写入均免本机确认，包括移除歌曲"
echo "此设置对当前用户的所有 MeloPilot 管理客户端生效。"
printf '请输入 1、2 或 3，直接回车保持原设置 '
read -r choice
case "$choice" in
  1) mode=safe ;;
  2) mode=smart ;;
  3) mode=auto ;;
  *) echo "未更改。"; exit 0 ;;
esac
"$exe" --set-mode "$mode"
