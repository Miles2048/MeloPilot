#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
[ "$(uname -s)" = Darwin ] && [ "$(uname -m)" = arm64 ] || exit 2
export PYINSTALLER_CONFIG_DIR="$PWD/.pyinstaller"
export UV_CACHE_DIR="$PWD/.uv-cache"
uv sync --group build --frozen --python 3.13
mkdir -p build
.venv/bin/python -m PyInstaller --noconfirm --onedir --name MeloPilot \
  --specpath "$PWD/build" --workpath "$PWD/build/pyi" --distpath "$PWD/dist" \
  --add-data "$PWD/music_mcp/*.json:music_mcp" --add-data "$PWD/music_mcp/*.js:music_mcp" \
  --add-data "$PWD/LICENSE:." --copy-metadata mcp --copy-metadata playwright \
  --exclude-module tkinter --exclude-module pytest "$PWD/server.py"
.venv/bin/python packaging/macos/licenses.py
cp packaging/macos/install.command 'dist/MeloPilot/01-安装.command'
cp packaging/macos/login.command 'dist/MeloPilot/02-登录.command'
cp packaging/macos/mode.command 'dist/MeloPilot/03-权限模式.command'
cp packaging/macos/guide.txt 'dist/MeloPilot/使用说明.txt'
.venv/bin/python packaging/macos/check_bundle.py dist/MeloPilot/MeloPilot
cd dist
archive=MeloPilot-0.10.0-macOS-arm64.zip
ditto -c -k --norsrc --keepParent MeloPilot "$archive"
LC_ALL=C shasum -a 256 "$archive" > "$archive.sha256"
