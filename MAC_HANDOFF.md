# Aero Launcher — macOS 交接说明

这份文件给在 Mac 上接手本项目的人看。换机器后会话记忆是空的，读完这份就能上手。

## 这是什么

Aero Launcher，Minecraft 启动器。Python + PySide6 桌面界面 + Flask 本地后端，PyInstaller 打包成 .app。
源码就在当前目录，版本 **4.0.2**（与官网一致）。

## 依赖

Python 3.11 以上（3.13 已验证）：

```
PySide6  flask  requests  Pillow  numpy  pyinstaller
```

`cv2`、`zxingcpp` 只有 `prepare_qr.py` 生成二维码时才用，打包主程序不需要，不用装。

## macOS 已经适配好的部分（不用重做）

- `server.py` 的 `SYSTEM_NAME = "osx"`，natives 取 `natives-osx`，库扩展名 `.dylib`
- 打包成 .app 后，`sys.executable` 在 `Contents/MacOS` 里，代码会自动把游戏目录定位到 `.app` 同级（不会写进包内，升级不丢存档）
- Java 查找带 `/Library/Java/JavaVirtualMachines`、`/usr/libexec/java_home` 分支
- Adoptium 自动下载会选 `mac` / `mac-aarch64`（Apple 芯片走 arm64）
- 打开目录走 `open`，不是 `xdg-open`
- 启动球检测到游戏窗口出现才结束，逻辑与 Windows 一致

## 直接跑源码（不打包）

```bash
python3 -m venv .venv-mac
.venv-mac/bin/pip install PySide6 flask requests Pillow numpy
.venv-mac/bin/python mc_desktop.py
```

## 打包

```bash
bash build_mac.command
```

脚本会依次做：建虚拟环境装依赖 → 用 `sips`+`iconutil` 从 `icon.png` 生成 `icon.icns` → PyInstaller 打 `.app` → 跑 `--selftest` → 去隔离属性 → ad-hoc 签名 → 输出到上一级的 `AeroLauncher-发布版-mac/`。

产物：

- `AeroLauncher.app` —— 可直接拖进「应用程序」
- `AeroLauncher-mac-<版本>.zip` —— 分发给别人用这个

## 首次打开被拦

没有苹果开发者证书，Gatekeeper 会说「无法验证开发者」。处理方式（任选）：

1. 右键点 app → 打开 → 再点「打开」
2. 或终端执行 `xattr -cr /path/to/AeroLauncher.app`
3. 或「系统设置 → 隐私与安全性」里点「仍要打开」

## 已知限制

- 局域网联机的 playit / easytier 是 Windows 版功能，Mac 上没有，属于已知范围
- 客户端内的自动更新替换在 macOS 上不完整，拿到新版建议直接下载 zip 覆盖旧 app，游戏数据在 app 同级不受影响
- 未做 arm64 / x86_64 双架构合并打包，Intel 机器和 Apple 芯片各打一次即可（脚本会自动识别当前架构）

## 如果要发 mac 版上线

1. 官网 `../update-server/index.html` 加 Mac 下载入口，版本号与 Windows 对齐
2. `update.json` / `beta.json` 加 `mac_url`、`mac_sha256` 字段（绝对地址）
3. 把 zip 传到 R2 桶 `mclauncher-dl`
4. 在 `update-server` 根目录执行 `npx --yes wrangler@3.114.0 pages deploy --project-name mclauncher-update`

注意：R2 上传需要 Cloudflare API Token，只在命令环境变量里传，不写进文件；同时要设 `CLOUDFLARE_ACCOUNT_ID`，否则多账户会报权限错。
