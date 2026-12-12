#!/bin/bash
# ============================================================
#  Aero Launcher macOS 一键构建
#  用法：解压后在终端执行
#      bash build_mac.command
#  成品在上一级目录的 AeroLauncher-发布版-mac/
# ============================================================
set -e
cd "$(dirname "$0")"

VER=$(python3 -c "import re; s=open('mc_desktop.py',encoding='utf-8').read(); print(re.search(r'APP_VERSION = \"([^\"]+)\"', s).group(1))" 2>/dev/null || echo "dev")
echo "==> 构建 Aero Launcher v$VER (macOS / $(uname -m))"

echo "==> [1/6] 检查 Python3 ..."
if ! command -v python3 >/dev/null 2>&1; then
  echo "没找到 python3。任选一种安装："
  echo "  https://www.python.org/downloads/   或   xcode-select --install"
  exit 1
fi
python3 -V

echo "==> [2/6] 准备虚拟环境并安装依赖（首次几分钟）..."
if [ ! -x .venv-mac/bin/python ]; then
  python3 -m venv .venv-mac
fi
./.venv-mac/bin/pip install --upgrade pip -q
./.venv-mac/bin/pip install -q PySide6 flask requests Pillow numpy pyinstaller \
  -i https://pypi.tuna.tsinghua.edu.cn/simple \
  || ./.venv-mac/bin/pip install -q PySide6 flask requests Pillow numpy pyinstaller

echo "==> [3/6] 生成 icon.icns ..."
# 仓库里不存 icon.png / icon.ico（生成物），缺了就从 assets/icon-glyph.png 母版重建
if [ ! -f icon.png ] || [ ! -f icon.ico ]; then
  echo "    图标缺失，从 assets/icon-glyph.png 重建 ..."
  ./.venv-mac/bin/python make_icon.py || python3 make_icon.py || echo "    重建失败，将不带图标"
fi
ICON_ARG=""
if command -v sips >/dev/null 2>&1 && [ -f icon.png ]; then
  rm -rf icon.iconset && mkdir -p icon.iconset
  for s in 16 32 128 256 512; do
    sips -z $s $s icon.png --out icon.iconset/icon_${s}x${s}.png >/dev/null 2>&1 || true
    sips -z $((s * 2)) $((s * 2)) icon.png --out icon.iconset/icon_${s}x${s}@2x.png >/dev/null 2>&1 || true
  done
  if iconutil -c icns icon.iconset -o icon.icns 2>/dev/null; then
    ICON_ARG="--icon=icon.icns"
    echo "    icon.icns 已生成"
  else
    echo "    icns 转换失败，跳过图标（不影响功能）"
  fi
  rm -rf icon.iconset
fi

echo "==> [4/6] 打包 AeroLauncher.app ..."
DATA_ARGS=(--add-data "static:static" --add-data "assets:assets")
[ -f icon.png ] && DATA_ARGS+=(--add-data "icon.png:.")
[ -f icon.ico ] && DATA_ARGS+=(--add-data "icon.ico:.")
[ -f icon.icns ] && DATA_ARGS+=(--add-data "icon.icns:.")
rm -rf build dist
./.venv-mac/bin/pyinstaller --noconfirm --clean --windowed \
  $ICON_ARG \
  --name AeroLauncher \
  --osx-bundle-identifier com.aerolauncher.app \
  "${DATA_ARGS[@]}" \
  mc_desktop.py

echo "==> [5/6] 自检 + 去隔离 + ad-hoc 签名 ..."
APP_BIN="dist/AeroLauncher.app/Contents/MacOS/AeroLauncher"
if [ -x "$APP_BIN" ]; then
  if "$APP_BIN" --selftest >/tmp/aero_selftest.log 2>&1; then
    echo "    selftest OK"
  else
    echo "    selftest 失败，末尾日志："
    tail -20 /tmp/aero_selftest.log
  fi
fi
xattr -cr dist/AeroLauncher.app 2>/dev/null || true
codesign --force --deep --sign - dist/AeroLauncher.app >/dev/null 2>&1 \
  && echo "    已做 ad-hoc 签名"

echo "==> [6/6] 整理发布目录 ..."
PUB="../AeroLauncher-发布版-mac"
rm -rf "$PUB"
mkdir -p "$PUB"
cp -R dist/AeroLauncher.app "$PUB/"
(cd "$PUB" && zip -qry "AeroLauncher-mac-$VER.zip" AeroLauncher.app)

echo ""
echo "完成 v$VER"
echo "   $PUB"
echo "     AeroLauncher.app              双击运行（首次请右键 → 打开）"
echo "     AeroLauncher-mac-$VER.zip     发给别人用这个"
echo "游戏数据放在 .app 同级的 .minecraft 里，建议把 app 放在固定文件夹再运行。"
