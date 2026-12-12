# Aero Launcher — Linux 版交接说明

这份文件给在 Ubuntu VM 里接手本项目的 WorkBuddy 看。换机器后会话记忆是空的，读完这份就能上手。

## 项目是什么

Aero Launcher，Minecraft 启动器。Python + PySide6 桌面界面 + Flask 本地后端，PyInstaller 打包。
源码就在这个目录（mc-launcher/），官网/更新服务在同级 `../update-server/`。

## 当前状态

- Windows 版最新 v3.4.67，已上线 https://mclauncher-update.pages.dev
- 打包脚本：Windows 用 `build_win.ps1`；Linux 用本目录 `build_linux.sh`（新写的）
- Python 3.13，依赖：PySide6 / flask / requests / Pillow / numpy / pyinstaller
  （cv2、zxingcpp 只用于 `prepare_qr.py` 生成二维码，打包主程序不需要）

## Linux 已有的适配（不用重做）

后端 `server.py` 里这些都有 Linux 分支：
- `SYSTEM_NAME = "linux"`，natives 目录 `natives-linux`、库扩展名 `.so`
- Java 查找 `/usr/lib/jvm`、`~/.jdks`，用 `java` 不是 `javaw`
- Adoptium 下载自动选 `linux-x64` / `linux-arm64` / `linux-i386`
- 打开目录用 `xdg-open`
- 启动球窗口检测在 Linux 走日志兜底（"Sound engine started" 等）
- 自动更新安装在 Linux 走 shell 脚本替换二进制（mc_desktop.py `_install_new_exe`）

Windows 独有的功能（局域网联机 playit / easytier）在 Linux 上会缺失，属于已知范围，先不管。

## 在 VM 里怎么跑

```bash
cd <源码目录>/mc-launcher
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

## 上线流程（如果要发 Linux 版）

1. 官网 `../update-server/index.html` 加 Linux 下载入口，版本号与 Windows 对齐
2. 更新清单 `update.json`/`beta.json` 加 `linux_url` / `linux_sha256` 字段
3. 客户端 `mc_desktop.py` 更新检查处读这两个字段（现在只认 osx / 默认 Windows）
4. 上传二进制到 R2 桶 `mclauncher-dl`，部署 Pages：
   ```bash
   CLOUDFLARE_ACCOUNT_ID=49044e73e82804e13275526a445992a3 \
   CLOUDFLARE_API_TOKEN=<用户提供的 token> \
   npx wrangler@3.114.0 r2 object put mclauncher-dl/AeroLauncher-linux-<版本> --file dist/AeroLauncher-linux-<版本>
   ```
   部署：`npx wrangler@3.114.0 pages deploy ../update-server/_stage --project-name mclauncher-update`
5. 线上核对版本清单、官网链接、文件 sha256

注意：token 不落盘，只在命令里临时传给环境变量；账号 ID 必须同时设置，否则报权限错。
