# =====================================================================
#  LTTM Studio 一键安装与启动
#  用法：双击 安装并启动.cmd，或在本目录运行：
#    powershell -ExecutionPolicy Bypass -File .\setup.ps1
#
#  流程：检测 Python -> 创建 .venv -> 安装依赖 -> 下载并校验模型权重 -> 启动
#  说明：本脚本可重复运行，已完成的步骤会自动跳过。
#  参数：-NoLaunch  只安装不启动（用于验证或静默部署）
# =====================================================================

param([switch]$NoLaunch)

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
Set-Location -LiteralPath $PSScriptRoot
$ProgressPreference = 'SilentlyContinue'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}

$RepoOwner = '7mmpyrfcc4-web'
$RepoName  = 'LTTM'
$Tag       = 'v2.0.0-preview'
$ModelsZip = 'models.zip'
$Mirror    = 'https://pypi.tuna.tsinghua.edu.cn/simple'

function Info($m) { Write-Host "==> $m" -ForegroundColor Cyan }
function Ok($m)   { Write-Host "[OK] $m" -ForegroundColor Green }
function Warn($m) { Write-Host "[!] $m" -ForegroundColor Yellow }
function Err($m)  { Write-Host "[X] $m" -ForegroundColor Red }

Write-Host ""
Write-Host "  LTTM Studio 安装与启动" -ForegroundColor Green
Write-Host "  目录: $PSScriptRoot" -ForegroundColor DarkGray
Write-Host ""

# ---------------- 1. 查找合适的 Python ----------------
Info "检测 Python 环境（需要 3.9 - 3.13）"

$candidates = @(
    @('py', '-3.12'), @('py', '-3.11'), @('py', '-3.10'), @('py', '-3.13'), @('py', '-3'),
    @('python'), @('python3')
)

$pyExe  = $null
$pyArgs = @()
$pyVer  = $null

foreach ($c in $candidates) {
    $exe = Get-Command $c[0] -ErrorAction SilentlyContinue
    if (-not $exe) { continue }
    $extra = @()
    if ($c.Count -gt 1) { $extra = @($c[1]) }
    $probe = @($extra) + @('-c', 'import sys;print("%d.%d"%sys.version_info[:2])')
    try {
        $v = (& $c[0] @probe 2>$null | Select-Object -First 1)
    } catch { continue }
    if (-not $v) { continue }
    $parts = $v.Trim().Split('.')
    if ($parts.Count -ne 2) { continue }
    $maj = [int]$parts[0]; $min = [int]$parts[1]
    if ($maj -eq 3 -and $min -ge 9 -and $min -le 13) {
        $pyExe = $exe.Source
        $pyArgs = $extra
        $pyVer = "$maj.$min"
        break
    } else {
        Warn "跳过 $($c -join ' ') -> Python $maj.$min（不受支持）"
    }
}

if (-not $pyExe) {
    Err "未找到可用的 Python 3.9 - 3.13"
    Write-Host ""
    Write-Host "  请先安装 Python 3.12（推荐）：" -ForegroundColor Yellow
    Write-Host "    https://www.python.org/downloads/release/python-3127/" -ForegroundColor Yellow
    Write-Host "  安装时务必勾选 'Add python.exe to PATH'。" -ForegroundColor Yellow
    Write-Host ""
    Write-Host "  或用 winget 安装：" -ForegroundColor Yellow
    Write-Host "    winget install -e --id Python.Python.3.12" -ForegroundColor Yellow
    Write-Host ""
    exit 1
}
Ok "使用 Python $pyVer ($pyExe)"

# ---------------- 2. 创建虚拟环境 ----------------
$venvPy = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $venvPy)) {
    Info "创建虚拟环境 .venv"
    $venvArgs = @($pyArgs) + @('-m', 'venv', '.venv')
    & $pyExe @venvArgs
    if (-not (Test-Path $venvPy)) {
        Err "虚拟环境创建失败"
        exit 1
    }
    Ok "虚拟环境已创建"
} else {
    Ok "虚拟环境已存在"
}

# ---------------- 3. 安装依赖 ----------------
Info "检查 Python 依赖（首次安装约需 5-15 分钟）"
& $venvPy -m pip install --upgrade pip --quiet 2>$null | Out-Null

$needInstall = $false
& $venvPy -c "import torch, ultralytics, PyQt6, numpy, cv2, PIL" 2>$null
if ($LASTEXITCODE -ne 0) { $needInstall = $true }

if ($needInstall) {
    Info "安装 requirements.txt ..."
    & $venvPy -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) {
        Warn "默认源安装失败，改用国内镜像重试"
        & $venvPy -m pip install -r requirements.txt -i $Mirror
    }
    & $venvPy -c "import torch, ultralytics, PyQt6, numpy, cv2, PIL" 2>$null
    if ($LASTEXITCODE -ne 0) {
        Err "依赖安装未完成，请检查网络后重新运行本脚本"
        exit 1
    }
    Ok "依赖安装完成"
} else {
    Ok "依赖已就绪"
}

# ---------------- 4. 检查模型权重 ----------------
Info "检查模型权重"
$modelsDir = Join-Path $PSScriptRoot 'models'
if (-not (Test-Path $modelsDir)) { New-Item -ItemType Directory -Path $modelsDir | Out-Null }

function Test-IsLfsPointer($path) {
    try {
        $fi = Get-Item $path
        if ($fi.Length -gt 1MB) { return $false }
        $head = Get-Content -LiteralPath $path -TotalCount 1 -ErrorAction SilentlyContinue
        return ($head -like 'version https://git-lfs*')
    } catch { return $false }
}

$needModels = $false
$ptFiles = Get-ChildItem $modelsDir -Filter '*.pt' -ErrorAction SilentlyContinue
if (-not $ptFiles -or $ptFiles.Count -eq 0) {
    $needModels = $true
} else {
    foreach ($f in $ptFiles) {
        if (Test-IsLfsPointer $f.FullName) { $needModels = $true; break }
    }
}

if ($needModels) {
    Warn "未找到可用的模型权重（可能是 Git LFS 指针文件），开始下载"

    # 代理自动检测
    $curlArgs = @('-L', '--fail', '--connect-timeout', '30', '--retry', '2')
    $direct = $false
    try {
        $direct = (Test-NetConnection -ComputerName 'github.com' -Port 443 -WarningAction SilentlyContinue).TcpTestSucceeded
    } catch {}
    if (-not $direct) {
        $reg = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -ErrorAction SilentlyContinue
        if ($reg.ProxyEnable -eq 1 -and $reg.ProxyServer) {
            Warn "github.com 直连不可用，使用系统代理 $($reg.ProxyServer)"
            $curlArgs += @('--proxy', "http://$($reg.ProxyServer)")
        }
    }

    $url = "https://github.com/$RepoOwner/$RepoName/releases/download/$Tag/$ModelsZip"
    $tmp = Join-Path $env:TEMP $ModelsZip
    Info "下载 $url"
    $hasCurl = Get-Command curl.exe -ErrorAction SilentlyContinue
    if ($hasCurl) {
        & curl.exe @curlArgs -o $tmp $url
        $dlOk = ($LASTEXITCODE -eq 0)
    } else {
        try { Invoke-WebRequest -Uri $url -OutFile $tmp -UseBasicParsing -TimeoutSec 1800; $dlOk = $true }
        catch { $dlOk = $false }
    }

    if (-not $dlOk -or -not (Test-Path $tmp)) {
        Err "权重下载失败"
        Write-Host "  请手动下载后解压到 models/ 目录：" -ForegroundColor Yellow
        Write-Host "  $url" -ForegroundColor Yellow
        exit 1
    }

    Info "解压权重到 models/"
    Expand-Archive -LiteralPath $tmp -DestinationPath $modelsDir -Force
    Remove-Item $tmp -Force -ErrorAction SilentlyContinue
    Ok "权重已解压"
} else {
    Ok "模型权重已就绪"
}

# ---------------- 5. 校验 SHA-256 ----------------
$manifestPath = Join-Path $PSScriptRoot 'models\manifest.json'
if (Test-Path $manifestPath) {
    Info "校验权重 SHA-256"
    try {
        $json = [System.IO.File]::ReadAllText($manifestPath, [System.Text.Encoding]::UTF8)
        $manifest = ($json | ConvertFrom-Json).models
        $bad = 0; $checked = 0
        foreach ($entry in $manifest) {
            $f = Join-Path $modelsDir $entry.file
            if (-not (Test-Path $f)) { Warn "缺少 $($entry.name).pt"; $bad++; continue }
            $h = (Get-FileHash -LiteralPath $f -Algorithm SHA256).Hash.ToLower()
            if ($h -eq $entry.sha256.ToLower()) { $checked++ }
            else { Warn "$($entry.name).pt 校验不通过"; $bad++ }
        }
        if ($bad -eq 0) { Ok "全部 $checked 个权重校验通过" }
        else { Warn "$checked 个通过，$bad 个异常（软件仍可运行，但结果可能不可信）" }
    } catch {
        Warn "校验过程出错: $($_.Exception.Message)"
    }
}

# ---------------- 6. 启动 ----------------
if ($NoLaunch) {
    Ok "安装完成（-NoLaunch 已跳过启动）"
    exit 0
}

Info "启动 LTTM Studio"
& $venvPy (Join-Path $PSScriptRoot 'studio_app.py')
$code = $LASTEXITCODE
if ($code -ne 0) {
    Err "程序退出，代码 $code"
    exit $code
}
Ok "程序已正常退出"
exit 0
