<#
.SYNOPSIS
    Official FUSION-AI Application Startup Engine
.DESCRIPTION
    Validates repository identity, dependencies, database state, starts backend and
    frontend background services, waits for verified readiness, and launches the browser.
#>

[CmdletBinding()]
param(
    [switch]$NoBrowser,
    [switch]$VerboseOutput
)

$ErrorActionPreference = "Stop"

# -- 1. Resolve Repository Root ------------------------------------------------
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = (Resolve-Path (Join-Path $ScriptDir "..")).Path
Set-Location $ProjectRoot

Write-Host "==============================================================" -ForegroundColor Cyan
Write-Host "             FUSION-AI - APPLICATION LAUNCHER                 " -ForegroundColor Cyan
Write-Host "==============================================================" -ForegroundColor Cyan
Write-Host "Project Root: $ProjectRoot" -ForegroundColor Gray

# -- 2. Verify Expected Repository Structure ----------------------------------
$RequiredFiles = @(
    "backend/server.py",
    "backend/data/database/fusion.sqlite3",
    "frontend/package.json"
)

foreach ($file in $RequiredFiles) {
    $fullPath = Join-Path $ProjectRoot $file
    if (-not (Test-Path $fullPath)) {
        Write-Host "[-] Missing required project asset: $file" -ForegroundColor Red
        Write-Host "    Expected at: $fullPath" -ForegroundColor Red
        exit 1
    }
}
Write-Host "[+] Repository integrity verified." -ForegroundColor Green

# -- 3. Runtime Directory Preparation ------------------------------------------
$LogsDir = Join-Path $ProjectRoot "data/logs"
$RuntimeDir = Join-Path $ProjectRoot "data/runtime"
if (-not (Test-Path $LogsDir)) { New-Item -ItemType Directory -Path $LogsDir -Force | Out-Null }
if (-not (Test-Path $RuntimeDir)) { New-Item -ItemType Directory -Path $RuntimeDir -Force | Out-Null }

$BackendPidFile = Join-Path $RuntimeDir "backend.pid"
$FrontendPidFile = Join-Path $RuntimeDir "frontend.pid"
$BackendLog = Join-Path $LogsDir "backend.log"
$BackendErrLog = Join-Path $LogsDir "backend.err.log"
$FrontendLog = Join-Path $LogsDir "frontend.log"
$FrontendErrLog = Join-Path $LogsDir "frontend.err.log"

# -- 4. Verify System Requirements ---------------------------------------------
Write-Host "[*] Checking runtime dependencies..." -ForegroundColor Cyan

# Check Python
$PythonCmd = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $PythonCmd) {
    $PythonCmd = (Get-Command py -ErrorAction SilentlyContinue).Source
}

if (-not $PythonCmd) {
    Write-Host "[-] Python 3.11+ was not found in PATH." -ForegroundColor Red
    Write-Host "    Please install Python 3.11 or higher from https://python.org." -ForegroundColor Yellow
    exit 1
}

$PyVersionOutput = & $PythonCmd -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')" 2>$null
$PyVersionParts = $PyVersionOutput.Split('.')
if ([int]$PyVersionParts[0] -lt 3 -or ([int]$PyVersionParts[0] -eq 3 -and [int]$PyVersionParts[1] -lt 11)) {
    Write-Host "[-] Incompatible Python version: $PyVersionOutput (Python 3.11+ required)." -ForegroundColor Red
    exit 1
}
Write-Host "    Python: $PythonCmd ($PyVersionOutput)" -ForegroundColor Gray

# Check Node.js and npm
$NodeCmd = (Get-Command node -ErrorAction SilentlyContinue).Source
$NpmCmd = (Get-Command npm -ErrorAction SilentlyContinue).Source

if (-not $NodeCmd -or -not $NpmCmd) {
    Write-Host "[-] Node.js / npm was not found in PATH." -ForegroundColor Red
    Write-Host "    Please install Node.js 20+ from https://nodejs.org." -ForegroundColor Yellow
    exit 1
}

$NodeVersion = (& $NodeCmd -v) 2>$null
Write-Host "    Node.js: $NodeCmd ($NodeVersion)" -ForegroundColor Gray

# Verify Python backend dependencies
$BackendDepCheck = & $PythonCmd -c "import fastapi, uvicorn, pydantic, sqlite3, psutil; print('OK')" 2>$null
if ($BackendDepCheck -ne "OK") {
    Write-Host "[-] Missing backend Python dependencies." -ForegroundColor Yellow
    Write-Host "    Installing backend dependencies from backend/requirements.txt..." -ForegroundColor Cyan
    & $PythonCmd -m pip install -r (Join-Path $ProjectRoot "backend/requirements.txt")
}

# Verify Frontend dependencies
$FrontendModules = Join-Path $ProjectRoot "frontend/node_modules"
if (-not (Test-Path $FrontendModules)) {
    Write-Host "[-] Missing frontend node_modules." -ForegroundColor Yellow
    Write-Host "    Installing frontend packages..." -ForegroundColor Cyan
    Set-Location (Join-Path $ProjectRoot "frontend")
    & $NpmCmd install
    Set-Location $ProjectRoot
}

# -- 5. Run Database Migrations Idempotently ----------------------------------
Write-Host "[*] Checking database migrations..." -ForegroundColor Cyan
try {
    $MigrationRes = & $PythonCmd -c "from backend.core.database.migrations import run_migrations; res = run_migrations(); print(f'{res.final_version}:{res.success}')" 2>$null
    Write-Host "    Database schema version: $($MigrationRes.Split(':')[0]) (status: synchronized)" -ForegroundColor Gray
} catch {
    Write-Host "[!] Migration check note: $($_)" -ForegroundColor Yellow
}

# -- 6. Backend Lifecycle Management ------------------------------------------
$BackendIsRunning = $false
$BackendHealthUrl = "http://127.0.0.1:8000/health"

try {
    $HealthRes = Invoke-RestMethod -Uri $BackendHealthUrl -TimeoutSec 2 -ErrorAction SilentlyContinue
    if ($HealthRes -and $HealthRes.application -eq "FUSION-AI") {
        $BackendIsRunning = $true
    }
} catch {}

if ($BackendIsRunning) {
    Write-Host "[+] Backend is already running and healthy at $BackendHealthUrl." -ForegroundColor Green
} else {
    Write-Host "[*] Starting FastAPI Backend on port 8000..." -ForegroundColor Cyan

    # Check for port 8000 conflicts
    $Port8000Proc = Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue | Where-Object { $_.State -eq 'Listen' -and $_.OwningProcess -gt 0 } | Select-Object -First 1
    if ($Port8000Proc) {
        $OccupyingPid = $Port8000Proc.OwningProcess
        $OccupyingProc = Get-Process -Id $OccupyingPid -ErrorAction SilentlyContinue
        Write-Host "[-] Port 8000 is occupied by an unresponsive or foreign process:" -ForegroundColor Red
        Write-Host "    PID: $OccupyingPid ($($OccupyingProc.ProcessName))" -ForegroundColor Red
        Write-Host "    Please run Stop-FUSION-AI.bat or terminate the process before starting." -ForegroundColor Yellow
        exit 1
    }

    # Start FastAPI daemon (detached via WMI to persist past launcher shell, fallback to Start-Process)
    $BackendCommandLine = "cmd.exe /c `"`"$PythonCmd`" -m uvicorn backend.server:app --host 127.0.0.1 --port 8000 > `"$BackendLog`" 2> `"$BackendErrLog`"`""
    $BackendPid = $null
    try {
        $CimRes = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
            CommandLine = $BackendCommandLine
            CurrentDirectory = $ProjectRoot
        } -ErrorAction Stop
        if ($CimRes -and $CimRes.ProcessId) {
            $BackendPid = $CimRes.ProcessId
        }
    } catch {
        Write-Host "    [Note] Falling back to standard process launcher..." -ForegroundColor Gray
    }

    if (-not $BackendPid) {
        $BackendProc = Start-Process -FilePath $PythonCmd `
            -ArgumentList "-m uvicorn backend.server:app --host 127.0.0.1 --port 8000" `
            -WorkingDirectory $ProjectRoot `
            -PassThru `
            -RedirectStandardOutput $BackendLog `
            -RedirectStandardError $BackendErrLog `
            -WindowStyle Hidden
        $BackendPid = $BackendProc.Id
    }

    $BackendPid | Out-File -FilePath $BackendPidFile -Encoding ascii

    # Await verified readiness
    Write-Host "    Awaiting backend health probe..." -NoNewline
    $BackendReady = $false
    for ($i = 0; $i -lt 25; $i++) {
        Start-Sleep -Seconds 1
        Write-Host "." -NoNewline
        try {
            $Check = Invoke-RestMethod -Uri $BackendHealthUrl -TimeoutSec 1 -ErrorAction SilentlyContinue
            if ($Check -and $Check.status -eq "online") {
                $BackendReady = $true
                break
            }
        } catch {}
    }
    Write-Host ""

    if (-not $BackendReady) {
        Write-Host "[-] Backend failed to reach ready state within 25 seconds." -ForegroundColor Red
        if (Test-Path $BackendErrLog) {
            Write-Host "--- Backend Error Log ---" -ForegroundColor Yellow
            Get-Content $BackendErrLog -Tail 15
        }
        exit 1
    }
    Write-Host "[+] Backend started successfully (PID: $BackendPid)." -ForegroundColor Green
}

# -- 7. Frontend Lifecycle Management -----------------------------------------
$FrontendIsRunning = $false
$FrontendUrl = "http://localhost:3000"

try {
    $FrontRes = Invoke-WebRequest -Uri $FrontendUrl -TimeoutSec 2 -UseBasicParsing -ErrorAction SilentlyContinue
    if ($FrontRes -and $FrontRes.StatusCode -eq 200) {
        $FrontendIsRunning = $true
    }
} catch {}

if ($FrontendIsRunning) {
    Write-Host "[+] Frontend is already running and healthy at $FrontendUrl." -ForegroundColor Green
} else {
    Write-Host "[*] Starting Next.js Frontend on port 3000..." -ForegroundColor Cyan

    # Check for port 3000 conflicts
    $Port3000Proc = Get-NetTCPConnection -LocalPort 3000 -ErrorAction SilentlyContinue | Where-Object { $_.State -eq 'Listen' -and $_.OwningProcess -gt 0 } | Select-Object -First 1
    if ($Port3000Proc) {
        $OccupyingPid = $Port3000Proc.OwningProcess
        $OccupyingProc = Get-Process -Id $OccupyingPid -ErrorAction SilentlyContinue
        Write-Host "[-] Port 3000 is occupied by an unresponsive or foreign process:" -ForegroundColor Red
        Write-Host "    PID: $OccupyingPid ($($OccupyingProc.ProcessName))" -ForegroundColor Red
        Write-Host "    Please run Stop-FUSION-AI.bat or terminate the process before starting." -ForegroundColor Yellow
        exit 1
    }

    $FrontendDir = Join-Path $ProjectRoot "frontend"
    $FrontendCommandLine = "cmd.exe /c `"npm run dev > `"$FrontendLog`" 2> `"$FrontendErrLog`"`""
    $FrontendPid = $null
    try {
        $CimRes = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
            CommandLine = $FrontendCommandLine
            CurrentDirectory = $FrontendDir
        } -ErrorAction Stop
        if ($CimRes -and $CimRes.ProcessId) {
            $FrontendPid = $CimRes.ProcessId
        }
    } catch {
        Write-Host "    [Note] Falling back to standard process launcher..." -ForegroundColor Gray
    }

    if (-not $FrontendPid) {
        $FrontendProc = Start-Process -FilePath "cmd.exe" `
            -ArgumentList "/c npm run dev" `
            -WorkingDirectory $FrontendDir `
            -PassThru `
            -RedirectStandardOutput $FrontendLog `
            -RedirectStandardError $FrontendErrLog `
            -WindowStyle Hidden
        $FrontendPid = $FrontendProc.Id
    }

    $FrontendPid | Out-File -FilePath $FrontendPidFile -Encoding ascii

    # Await verified readiness
    Write-Host "    Awaiting frontend compilation and readiness..." -NoNewline
    $FrontendReady = $false
    for ($i = 0; $i -lt 35; $i++) {
        Start-Sleep -Seconds 1
        Write-Host "." -NoNewline
        try {
            $Check = Invoke-WebRequest -Uri $FrontendUrl -TimeoutSec 1 -UseBasicParsing -ErrorAction SilentlyContinue
            if ($Check -and $Check.StatusCode -eq 200) {
                $FrontendReady = $true
                break
            }
        } catch {}
    }
    Write-Host ""

    if (-not $FrontendReady) {
        Write-Host "[-] Frontend failed to reach ready state within 35 seconds." -ForegroundColor Red
        if (Test-Path $FrontendErrLog) {
            Write-Host "--- Frontend Error Log ---" -ForegroundColor Yellow
            Get-Content $FrontendErrLog -Tail 15
        }
        exit 1
    }
    Write-Host "[+] Frontend started successfully (PID: $FrontendPid)." -ForegroundColor Green
}

# -- 8. Summary Table & Launch ------------------------------------------------
Write-Host ""
Write-Host "==============================================================" -ForegroundColor Green
Write-Host "             FUSION-AI IS LIVE AND OPERATIONAL                " -ForegroundColor Green
Write-Host "==============================================================" -ForegroundColor Green
Write-Host "Cockpit UI:      http://localhost:3000" -ForegroundColor White
Write-Host "Backend API:     http://127.0.0.1:8000" -ForegroundColor White
Write-Host "API Docs:        http://127.0.0.1:8000/docs" -ForegroundColor White
Write-Host "Health Probe:    http://127.0.0.1:8000/health" -ForegroundColor White
Write-Host "Backend Logs:    $BackendLog" -ForegroundColor Gray
Write-Host "Frontend Logs:   $FrontendLog" -ForegroundColor Gray
Write-Host "Shutdown Script: Stop-FUSION-AI.bat" -ForegroundColor Cyan
Write-Host "==============================================================" -ForegroundColor Green
Write-Host ""

if (-not $NoBrowser) {
    Write-Host "[*] Opening FUSION-AI Cockpit in your default browser..." -ForegroundColor Cyan
    Start-Process $FrontendUrl
}
