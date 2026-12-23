#!/bin/zsh
set -eu
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
base="$HOME/Library/Application Support/MeloPilot/0.10.0"
exe="$base/MeloPilot"
if [[ "$(uname -m)" != "arm64" ]]; then
  echo "本版本需要 Apple 芯片的 Mac。"
  exit 1
fi
if [[ -e "$base" ]]; then
  if [[ ! -x "$exe" ]] || ! /usr/bin/cmp -s ./MeloPilot "$exe"; then
    echo "安装位置已有不同版本，已停止，未覆盖原文件。"
    exit 1
  fi
else
  mkdir -p "$base"
  /usr/bin/ditto ./_internal "$base/_internal"
  /usr/bin/ditto ./MeloPilot "$exe"
  /usr/bin/ditto ./Licenses "$base/Licenses"
fi
"$exe" --doctor
echo "程序已安装在 $base"
if [[ ! -d "/Applications/Google Chrome.app" ]]; then
  echo "请安装 Google Chrome 后再登录 Apple Music。"
fi
registered=0
for client in codex claude; do
  if ! command -v "$client" >/dev/null; then
    echo "未找到 $client 命令，已跳过。"
    continue
  fi
  if "$client" mcp get melopilot >/dev/null 2>&1; then
    echo "$client 中已有名为 melopilot 的服务，已保留原配置。"
    continue
  fi
  printf '为 %s 的当前用户注册 melopilot 服务？输入 y 同意，回车跳过 ' "$client"
  read -r answer
  if [[ "$answer" == [yY] ]]; then
    if [[ "$client" == codex ]]; then
      codex mcp add melopilot -- "$exe" --web --manage
    else
      claude mcp add --transport stdio --scope user melopilot -- "$exe" --web --manage
    fi
    registered=$((registered+1))
  fi
done
echo "本次注册 $registered 个客户端。接下来双击 02-登录.command，登录成功后重启客户端。"
