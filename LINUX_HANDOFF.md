# Aero Launcher — Linux 版交接说明

这份文件给在 Ubuntu VM 里接手本项目的 WorkBuddy 看。换机器后会话记忆是空的，读完这份就能上手。

## 项目是什么

Aero Launcher，Minecraft 启动器。Python + PySide6 桌面界面 + Flask 本地后端，PyInstaller 打包。
源码就在这个目录（mc-launcher/），官网/更新服务在同级 `../update-server/`。

## 当前状态

- Windows 版最新 v4.0.13，已上线 https://mclauncher-update.pages.dev；本目录源码已同步到 4.0.13
- 打包脚本：Windows 用 `build_win.ps1`；Linux 用本目录 `build_linux.sh`
- Python 3.11 以上（3.13 已验证），依赖：PySide6 / flask / requests / Pillow / numpy / pyinstaller
  （cv2、zxingcpp 只用于 `prepare_qr.py` 生成二维码，打包主程序不需要）
- 4.0 起皮肤库模块 `skin_catalog.py` / `skin_render.py` 已在目录里（贴图内嵌 base64，无外部数据文件），
  `mc_desktop.py` 顶层 import，PyInstaller 会自动打进包，不用额外 `--add-data`
- 4.0.13 新增存档管理：版本行有「存档管理」「模组管理」入口，存档页每世界一张卡片（打开文件夹 / 备份 / 回收站），
  后端接口在 `server.py` 的 `/api/saves/list|delete|backup|open`，NBT 解析为自写只读实现，无额外依赖

## Linux 已有的适配（不用重做）

后端 `server.py` 里这些都有 Linux 分支：
- `SYSTEM_NAME = "linux"`，natives 目录 `natives-linux`、库扩展名 `.so`
- Java 查找 `/usr/lib/jvm`、`~/.jdks`，用 `java` 不是 `javaw`
- Adoptium 下载自动选 `linux-x64` / `linux-arm64` / `linux-i386`
- 打开目录用 `xdg-open`（存档页的打开文件夹同样走这里）
- 启动球窗口检测在 Linux 走日志兜底（"Sound engine started" 等）
- 自动更新安装在 Linux 走 shell 脚本替换二进制（mc_desktop.py `_install_new_exe`）

Windows 独有的功能（局域网联机 playit / easytier）在 Linux 上会缺失，属于已知范围，先不管。

## 在 VM 里怎么跑

```bash
cd <源码目录>
# 首次建环境
python3 -m venv .venv
.venv/bin/pip install PySide6 flask requests Pillow numpy pyinstaller
sudo apt install -y libxcb-cursor0 libxkbcommon-x11-0 libegl1 libgl1

# 直接跑源码（不打包）
QT_QPA_PLATFORM=xcb .venv/bin/python mc_desktop.py

# 打包
bash build_linux.sh
# 产物 dist/AeroLauncher-linux-<版本>
```

打包后自检：`dist/AeroLauncher --selftest`

产物命名 `AeroLauncher-linux-<版本>`（无扩展名），由 Linux 侧打包后交给 Windows 侧上传 R2 并部署 Pages；
加 Linux 渠道不升版本号，版本号与 Windows 对齐。

## 上线流程（在 Windows 侧做）

1. 把产物放到 `update-server/dl/` 与 `_stage/`，并上传 R2 桶 `mclauncher-dl`
2. `update.json` / `beta.json` 写 `linux_url`（走 `/dl/AeroLauncher-linux-<版本>?src=web`）、`linux_sha256`、`linux_size`
3. 从 `update-server` 根目录执行 `npx --yes wrangler@3.114.0 pages deploy --project-name mclauncher-update`
   （不要写成 `pages deploy _stage`，会跳过 functions 导致 `/dl/` 下载跳转和看板 404）
4. 线上核对版本清单、官网链接、文件 sha256、首尾 64KB、`/dl/` 302、看板
