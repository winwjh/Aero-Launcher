# Aero Launcher（电脑版）

Aero Launcher 桌面版的完整源代码：一个用 **PySide6（Qt Widgets）+ Flask + PyInstaller** 做的 Minecraft Java 版启动器，界面为纯 Qt 原生绘制，无 WebView。

当前版本 **4.0.13**，与官网发布一致。

> 对应的安卓版源码在 [aero-launcher-mobile](../aero-launcher-mobile)。

## 功能一览

- 下载与启动 Minecraft（原版 / Forge / Fabric / NeoForge / Quilt），BMCLAPI 镜像加速
- 版本隔离：每个版本独立 `saves / mods / config`，与 PCL2 习惯一致；模组加载器版本「实体化」为自包含目录
- 整合包一键安装：Modrinth `.mrpack` 与 CurseForge `manifest` 两种格式，支持本地文件导入
- 资源中心：Modrinth + CurseForge 搜索下载模组 / 整合包 / 资源包 / 光影 / 数据包（CurseForge 需自备免费 API Key）
- 前置依赖可点击：资源详情里的前置 mod 点一下跳到对应下载页
- 多个候选让用户选：同一游戏版本有多个匹配版本时弹窗挑选，不再默认装第一个
- 模组管理：图标、简介、版本检测、一键更新、禁用 / 删除（进回收目录可恢复）
- 存档管理：游戏版本页每个版本行都有「存档管理」入口，一个世界一张大卡片（缩略图 + 名称 + 玩法 / 大小），可打开文件夹、备份、移到回收目录；行内同时提供「模组管理」入口
- 依赖与冲突检查：查出缺少前置、互相冲突、重复 Mod、Fabric/Forge 平台混装、前置被禁用、版本偏低；启动前自动扫描并提示（不拦截启动）
- 皮肤库：20 张 3D 皮肤 + 11 款披风（15 款皮肤自带披风），仅离线账户、游戏版本 1.9～26.3 生效；通过本地 Yggdrasil 服务配合 authlib-injector 注入，进游戏能看到
- 外观：浅色 / 暗黑 / 跟随系统，切换即时生效，跟随系统时会监听系统配色变化
- 自定义壁纸 + 毛玻璃：可设背景图片；开启后壁纸保持清晰，各面板方块内部透出自己背后那块虚化壁纸（压成低对比雾面，壁纸再艳文字也清楚），左侧导航栏也一样虚化，玻璃色跟随主题色，滚动换页都跟随方块；设置 → 外观里开关，关闭恢复清晰壁纸与实色界面
- 关于页：双击左上角 logo 打开，显示版本、可填自定义名称（记住并显示）；长按图标 3 秒触发彩蛋（绿色线条逐笔绘制启动器图标）
- Java 自动管理：全盘扫描（注册表、常见目录、PCL2 / HMCL / 官方启动器 runtime），按「版本最接近」自动选用，缺了自动下载；下载优先走华为云国内镜像整包（分段并发），其次 Mojang 国内运行时，最后官方源
- 联机开服：内置服务端下载 / 启动、UPnP 映射、P2P 连房
- 崩溃黑匣子：会话心跳记录 + 异常退出检测 + 启动时弹窗分析崩溃原因
- 资讯页、赞助页、简体 / 繁體 / English 多语言

## 目录结构

```
mc_desktop.py      桌面界面（PySide6，主入口）
server.py          后端（Flask，本地 HTTP API，所有业务逻辑）
mc_i18n.py         多语言框架（tr()）
i18n_en.py         英文词条
i18n_zh_tw.py      繁體词条
i18n_tool.py       词条覆盖率校验工具（--check）
error_analyzer.py  崩溃日志规则分析
mc_upnp.py         UPnP 端口映射
skin_catalog.py    内置皮肤 / 披风素材（base64 PNG）
skin_render.py     3D 皮肤预览渲染（正交投影 + 分面贴图）
make_icon.py       由 assets/icon-glyph.png 生成 icon.png / icon.ico / brand.png
image_to_icon.py   由 assets/icon-source.jpg 生成图标素材
build_win.ps1      Windows 打包脚本（PyInstaller）
build_mac.command  macOS 打包脚本
build_linux.sh     Linux 打包脚本（PyInstaller，单文件）
AeroLauncher.spec  PyInstaller 配置
static/            网页版界面（桌面版不依赖，保留备用）
assets/            图标与素材
```

## 构建电脑版

依赖：Python 3.11+，`pip install PySide6 flask requests Pillow numpy pyinstaller`

Windows：

```powershell
powershell -ExecutionPolicy Bypass -File build_win.ps1
# 产物：dist/AeroLauncher.exe，可用 --selftest 自检
```

macOS：

```bash
bash build_mac.command
# 产物：上一级目录的 AeroLauncher-发布版-mac/，含 .app 与 zip
```

Linux：

```bash
bash build_linux.sh
# 产物：dist/AeroLauncher-linux-<版本>，无扩展名，chmod +x 后直接运行（需要图形桌面）
```

Linux 首次构建前先装系统库：`sudo apt install -y python3-venv python3-pip libxcb-cursor0 libxkbcommon-x11-0 libegl1 libgl1 libglib2.0-0 libdbus-1-3 libfontconfig1`，再建 `.venv` 并安装上面的依赖。

`icon.png` / `icon.ico` 是生成物、不入库，三个脚本都会先从 `assets/icon-glyph.png` 母版重建，不用手动准备。

直接源码运行：

```bash
python mc_desktop.py
```

## 说明

- 首次运行会在程序目录/用户目录生成 `.minecraft` 与 `launcher/`（配置、缓存、日志都在里面），不写入注册表
- CurseForge 搜索需要在「设置」页填 Core API Key，申请地址 https://console.curseforge.com/#/api-keys （人工审核，通过后邮件发 `$2a$10$` 开头的字符串；作者后台那种 UUID 令牌不能用于搜索）
- 更新检查指向 `mclauncher-update.pages.dev`（自己的发布渠道，可按需修改 `mc_desktop.py` 里的 `DEFAULT_UPDATE_URL`）

## 许可证

[GPL-3.0](LICENSE)
