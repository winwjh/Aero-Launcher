#!/usr/bin/env bash
# ============================================================
#  Aero Launcher Linux 打包脚本
#  用法：bash build_linux.sh
#  作用：PyInstaller 打包 -> 产物 dist/AeroLauncher（可执行文件）
#  版本号直接读 mc_desktop.py 里的 APP_VERSION，不手工填
#
#  首次使用先装依赖（Ubuntu）：
#    sudo apt update
#    sudo apt install -y python3-venv python3-pip libxcb-cursor0 libxkbcommon-x11-0 \
#        libegl1 libgl1 libglib2.0-0 libdbus-1-3 libfontconfig1
#    python3 -m venv .venv
#    .venv/bin/pip install PySide6 flask requests Pillow numpy pyinstaller
# ============================================================
set -euo pipefail
cd "$(dirname "$0")"

PY="${PY:-.venv/bin/python}"
if [ ! -x "$PY" ]; then
  echo "找不到 Python：$PY（先按文件头装依赖建 .venv）" >&2
  exit 1
fi

ver="$(sed -n 's/^APP_VERSION = "\([^"]*\)".*/\1/p' mc_desktop.py | head -1)"
[ -n "$ver" ] || { echo "没找到 APP_VERSION" >&2; exit 1; }
echo "==> 打包 Linux v$ver"

# 图标：Linux 用 PNG（ico 用不上），但 brand.png 界面要用到，仍重建一遍
"$PY" make_icon.py

# Linux 下 --add-data 分隔符是冒号，不是 Windows 的分号；不指定 --icon（.ico 在 Linux 无意义）
"$PY" -m PyInstaller --noconfirm --onefile --name AeroLauncher \
  --add-data "icon.png:." \
  --add-data "assets/wechat-reward.png:assets" \
  --add-data "assets/brand.png:assets" \
  mc_desktop.py server.py

chmod +x dist/AeroLauncher
echo "==> 产物 dist/AeroLauncher（$(du -h dist/AeroLauncher | cut -f1)）"

# 版本化副本，方便上传
cp -f dist/AeroLauncher "dist/AeroLauncher-linux-$ver"
sha256sum "dist/AeroLauncher-linux-$ver"
echo "OK  v$ver  linux-x64"
