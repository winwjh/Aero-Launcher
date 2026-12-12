# ============================================================
#  Aero Launcher Windows 打包脚本
#  用法：powershell -ExecutionPolicy Bypass -File build_win.ps1
#        指定解释器：-Python "C:\path\to\python.exe"
#  作用：PyInstaller 打包（带图标）-> 复制到根目录；若同级存在
#        update-server\dl 与 AeroLauncher-发布版 也一并更新
#  版本号直接读 mc_desktop.py 里的 APP_VERSION，避免手工填错
# ============================================================
param(
    [string]$Python = ""
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

# 没指定解释器时按顺序找：项目内 venv -> PATH 里的 python
if (-not $Python) {
    foreach ($cand in @("$PSScriptRoot\.venv\Scripts\python.exe", "$PSScriptRoot\venv\Scripts\python.exe")) {
        if (Test-Path $cand) { $Python = $cand; break }
    }
    if (-not $Python) { $Python = "python" }
}
Write-Output "==> Python: $Python"

$m = Select-String -Path "mc_desktop.py" -Pattern '^APP_VERSION = "([^"]+)"'
if (-not $m) { throw "没找到 APP_VERSION" }
$ver = $m.Matches[0].Groups[1].Value
Write-Output "==> 打包 v$ver"

# 每次都按母版重建图标（assets/icon-glyph.png -> icon.png / icon.ico），避免用到旧图标
& $Python make_icon.py
if ($LASTEXITCODE -ne 0) { throw "生成图标失败" }

& $Python -m PyInstaller --noconfirm --onefile --windowed --name AeroLauncher `
    --icon "icon.ico" --add-data "icon.ico;." `
    --add-data "assets/wechat-reward.png;assets" --add-data "assets/brand.png;assets" mc_desktop.py server.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 打包失败" }

Copy-Item -Force "dist\AeroLauncher.exe" ".\AeroLauncher.exe"

# 发布目录是可选的，开源仓库里通常没有这两层
$dlDir = "..\update-server\dl"
if (Test-Path $dlDir) {
    Copy-Item -Force "dist\AeroLauncher.exe" "$dlDir\AeroLauncher-$ver.exe"
    Write-Output "==> 已复制到 update-server\dl\AeroLauncher-$ver.exe"
}
$pubDir = "..\AeroLauncher-发布版"
if (Test-Path $pubDir) {
    # 发布版里的 exe 可能正在运行，占用时只提示不中断
    try {
        Copy-Item -Force "dist\AeroLauncher.exe" "$pubDir\AeroLauncher.exe"
        Write-Output "==> 已更新发布版目录"
    } catch {
        Write-Warning "发布版目录 exe 正在运行，未覆盖"
    }
}

$hash = (Get-FileHash "dist\AeroLauncher.exe" -Algorithm SHA256).Hash.ToLower()
$size = [math]::Round((Get-Item "dist\AeroLauncher.exe").Length / 1MB, 1)
Write-Output "OK  v$ver  $size MB  sha256=$($hash.Substring(0,12))"
