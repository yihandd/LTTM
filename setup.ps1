# =====================================================================
#  LTTM Studio - one-click installer and launcher
#  Usage: double-click install-and-run.cmd, or run in this folder:
#    powershell -ExecutionPolicy Bypass -File .\setup.ps1
#
#  Steps: detect Python -> create .venv -> install deps -> download and
#         verify model weights -> launch the app
#  Notes: safe to re-run; finished steps are skipped automatically.
#  Params: -NoLaunch  install only, do not start the GUI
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
Write-Host "  LTTM Studio - setup and run" -ForegroundColor Green
Write-Host "  Folder: $PSScriptRoot" -ForegroundColor DarkGray
Write-Host ""

# ---------------- 1. Locate a supported Python ----------------
Info "Looking for Python 3.9 - 3.13"

$candidates = @(
    @{ Command = 'py'; Args = @('-3.12') },
    @{ Command = 'py'; Args = @('-3.11') },
    @{ Command = 'py'; Args = @('-3.10') },
    @{ Command = 'py'; Args = @('-3.13') },
    @{ Command = 'python'; Args = @() },
    @{ Command = 'python3'; Args = @() }
)

$existingPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (Test-Path -LiteralPath $existingPython) {
    $candidates = @(@{ Command = $existingPython; Args = @() }) + $candidates
}
$pyExe  = $null
$pyArgs = @()
$pyVer  = $null

foreach ($c in $candidates) {
    $exe = Get-Command $c.Command -ErrorAction SilentlyContinue
    if (-not $exe) { continue }
    $extra = @($c.Args)
    $probe = @($extra) + @('-c', 'import sys;print(str(sys.version_info.major)+chr(46)+str(sys.version_info.minor))')
    try {
        $v = (& $exe.Source @probe 2>$null | Select-Object -First 1)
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
        Warn "Skipping $($c -join ' ') -> Python $maj.$min (unsupported)"
    }
}

if (-not $pyExe) {
    Err "No usable Python 3.9 - 3.13 found"
    Write-Host ""
    Write-Host "  Please install Python 3.12 (recommended):" -ForegroundColor Yellow
    Write-Host "    https://www.python.org/downloads/" -ForegroundColor Yellow
    Write-Host "  Make sure to tick 'Add python.exe to PATH' during setup." -ForegroundColor Yellow
    Write-Host ""
    Write-Host "  Or install via winget:" -ForegroundColor Yellow
    Write-Host "    winget install -e --id Python.Python.3.12" -ForegroundColor Yellow
    Write-Host ""
    exit 1
}
Ok "Using Python $pyVer ($pyExe)"

# ---------------- 2. Create the virtual environment ----------------
$venvPy = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $venvPy)) {
    Info "Creating virtual environment .venv"
    $venvArgs = @($pyArgs) + @('-m', 'venv', '.venv')
    & $pyExe @venvArgs
    if (-not (Test-Path $venvPy)) {
        Err "Failed to create the virtual environment"
        exit 1
    }
    Ok "Virtual environment created"
} else {
    Ok "Virtual environment already exists"
}

# ---------------- 3. Install dependencies ----------------
Info "Checking Python dependencies (first install takes 5-15 min)"

$needInstall = $false
& $venvPy -c "import torch, ultralytics, PyQt6, numpy, cv2, PIL" 2>$null
if ($LASTEXITCODE -ne 0) { $needInstall = $true }

if ($needInstall) {
    Info "Installing requirements.txt ..."
    & $venvPy -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) {
        Warn "Default index failed, retrying with a mirror"
        & $venvPy -m pip install -r requirements.txt -i $Mirror
    }
    & $venvPy -c "import torch, ultralytics, PyQt6, numpy, cv2, PIL" 2>$null
    if ($LASTEXITCODE -ne 0) {
        Err "Dependency installation incomplete. Check your network and re-run this script."
        exit 1
    }
    Ok "Dependencies installed"
} else {
    Ok "Dependencies already satisfied"
}

# ---------------- 4. Check model weights ----------------
Info "Checking model weights"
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

$manifestPath = Join-Path $modelsDir 'manifest.json'
try {
    $manifest = (Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json).models
    if (@($manifest).Count -ne 9) { throw 'Expected nine model records.' }
} catch {
    Err "Invalid model manifest: $($_.Exception.Message)"
    exit 1
}
$needModels = $false
foreach ($entry in $manifest) {
    $weight = Join-Path $modelsDir $entry.file
    if (-not (Test-Path -LiteralPath $weight)) { $needModels = $true; break }
    if ((Get-Item -LiteralPath $weight).Length -ne $entry.bytes) { $needModels = $true; break }
    if ((Get-FileHash -LiteralPath $weight -Algorithm SHA256).Hash -ne $entry.sha256) { $needModels = $true; break }
}
$ptFiles = Get-ChildItem $modelsDir -Filter '*.pt' -ErrorAction SilentlyContinue
if (-not $ptFiles -or $ptFiles.Count -eq 0) {
    $needModels = $true
} else {
    foreach ($f in $ptFiles) {
        if (Test-IsLfsPointer $f.FullName) { $needModels = $true; break }
    }
}

if ($needModels) {
    Warn "No usable weights found (likely Git LFS pointers). Starting download."

    # Auto-detect a proxy if GitHub is unreachable
    $curlArgs = @('-L', '--fail', '--connect-timeout', '30', '--retry', '2')
    $direct = $false
    try {
        $direct = (Test-NetConnection -ComputerName 'github.com' -Port 443 -WarningAction SilentlyContinue).TcpTestSucceeded
    } catch {}
    if (-not $direct) {
        $reg = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -ErrorAction SilentlyContinue
        if ($reg.ProxyEnable -eq 1 -and $reg.ProxyServer) {
            Warn "Direct access to github.com failed, using system proxy $($reg.ProxyServer)"
            $curlArgs += @('--proxy', "http://$($reg.ProxyServer)")
        }
    }

    $url = "https://github.com/$RepoOwner/$RepoName/releases/download/$Tag/$ModelsZip"
    $tmp = Join-Path $env:TEMP $ModelsZip
    Info "Downloading $url"
    $hasCurl = Get-Command curl.exe -ErrorAction SilentlyContinue
    if ($hasCurl) {
        & curl.exe @curlArgs -o $tmp $url
        $dlOk = ($LASTEXITCODE -eq 0)
    } else {
        try { Invoke-WebRequest -Uri $url -OutFile $tmp -UseBasicParsing -TimeoutSec 1800; $dlOk = $true }
        catch { $dlOk = $false }
    }

    if (-not $dlOk -or -not (Test-Path $tmp)) {
        Err "Failed to download model weights"
        Write-Host "  Download manually and extract into models/:" -ForegroundColor Yellow
        Write-Host "  $url" -ForegroundColor Yellow
        exit 1
    }

    Info "Extracting weights into models/"
    Expand-Archive -LiteralPath $tmp -DestinationPath $modelsDir -Force
    Remove-Item $tmp -Force -ErrorAction SilentlyContinue
    Ok "Weights extracted"
} else {
    Ok "Model weights already present"
}

# ---------------- 5. Verify SHA-256 ----------------
$manifestPath = Join-Path $PSScriptRoot 'models\manifest.json'
if (Test-Path $manifestPath) {
    Info "Verifying weight SHA-256"
    try {
        $json = [System.IO.File]::ReadAllText($manifestPath, [System.Text.Encoding]::UTF8)
        $manifest = ($json | ConvertFrom-Json).models
        $bad = 0; $checked = 0
        foreach ($entry in $manifest) {
            $f = Join-Path $modelsDir $entry.file
            if (-not (Test-Path $f)) { Warn "Missing $($entry.file)"; $bad++; continue }
            $h = (Get-FileHash -LiteralPath $f -Algorithm SHA256).Hash.ToLower()
            if ($h -eq $entry.sha256.ToLower()) { $checked++ }
            else { Warn "Checksum mismatch: $($entry.file)"; $bad++ }
        }
        if ($bad -eq 0) { Ok "All $checked weights verified" }
        else { Err "$checked verified, $bad problem(s). Setup stopped. Re-run to download fresh weights."; exit 1 }
    } catch {
        Err "Verification error: $($_.Exception.Message)"
        exit 1
    }
}

# ---------------- 6. Launch ----------------
if ($NoLaunch) {
    Ok "Setup complete (-NoLaunch skipped the GUI)"
    exit 0
}

Info "Starting LTTM Studio"
& $venvPy (Join-Path $PSScriptRoot 'studio_app.py')
$code = $LASTEXITCODE
if ($code -ne 0) {
    Err "Application exited with code $code"
    exit $code
}
Ok "Application exited normally"
exit 0
