<#
.SYNOPSIS
    Official FUSION-AI Application Shutdown Engine
.DESCRIPTION
    Safely terminates tracked FUSION-AI frontend and backend processes,
    ensures port release, and cleans up runtime PID locks without touching
    unrelated system processes.
#>

[CmdletBinding()]
param()

$ErrorActionPreference = "Continue"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = (Resolve-Path (Join-Path $ScriptDir "..")).Path
Set-Location $ProjectRoot

Write-Host "==============================================================" -ForegroundColor Yellow
Write-Host "             FUSION-AI - APPLICATION SHUTDOWN                 " -ForegroundColor Yellow
Write-Host "==============================================================" -ForegroundColor Yellow

$RuntimeDir = Join-Path $ProjectRoot "data/runtime"
$BackendPidFile = Join-Path $RuntimeDir "backend.pid"
$FrontendPidFile = Join-Path $RuntimeDir "frontend.pid"

function Stop-TrackedProcess {
    param(
        [string]$PidFile,
        [string]$ServiceName
    )

    if (Test-Path $PidFile) {
        $ProcId = (Get-Content $PidFile -ErrorAction SilentlyContinue).Trim()
        if ($ProcId -match '^\d+$') {
            $TargetProc = Get-Process -Id $ProcId -ErrorAction SilentlyContinue
            if ($TargetProc) {
                $pName = $TargetProc.ProcessName
                Write-Host "[*] Stopping $ServiceName (PID $ProcId, Name: $pName)..." -ForegroundColor Cyan
                # Terminate process and its children cleanly
                & taskkill.exe /PID $ProcId /T /F 2>$null
                Start-Sleep -Milliseconds 500
            } else {
                Write-Host "[-] $ServiceName PID $ProcId was already stopped." -ForegroundColor Gray
            }
        }
        Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
    }
}

# 1. Stop tracked backend and frontend PIDs
Stop-TrackedProcess -PidFile $BackendPidFile -ServiceName "FastAPI Backend"
Stop-TrackedProcess -PidFile $FrontendPidFile -ServiceName "Next.js Frontend"

# 2. Safety check: Check if FUSION-AI processes are still listening on port 8000 or 3000
function Stop-PortListenerIfFusion {
    param(
        [int]$Port,
        [string]$ExpectedService
    )

    $Conn = Get-NetTCPConnection -LocalPort $Port -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($Conn -and $Conn.OwningProcess -gt 0) {
        $Proc = Get-Process -Id $Conn.OwningProcess -ErrorAction SilentlyContinue
        if ($Proc) {
            # Only terminate if confirmed as python (uvicorn) or node (next)
            if ($Proc.ProcessName -in @("python", "node", "cmd")) {
                $pName = $Proc.ProcessName
                $pId = $Proc.Id
                Write-Host "[*] Releasing port $Port held by FUSION-AI ($pName - PID $pId)..." -ForegroundColor Cyan
                & taskkill.exe /PID $pId /T /F 2>$null
                Start-Sleep -Milliseconds 500
            } else {
                $pName = $Proc.ProcessName
                $pId = $Proc.Id
                Write-Host "[!] Port $Port is occupied by foreign process $pName (PID $pId). Left untouched." -ForegroundColor Yellow
            }
        }
    }
}

Stop-PortListenerIfFusion -Port 8000 -ExpectedService "Backend"
Stop-PortListenerIfFusion -Port 3000 -ExpectedService "Frontend"

# 3. Verify ports are completely released
$Port8000Active = $null
$Port3000Active = $null
for ($i = 0; $i -lt 5; $i++) {
    $Port8000Active = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
    $Port3000Active = Get-NetTCPConnection -LocalPort 3000 -State Listen -ErrorAction SilentlyContinue
    if (-not $Port8000Active -and -not $Port3000Active) { break }
    Start-Sleep -Milliseconds 500
}

Write-Host ""
if (-not $Port8000Active -and -not $Port3000Active) {
    Write-Host "[+] All FUSION-AI services have been cleanly stopped." -ForegroundColor Green
    Write-Host "    Port 8000: FREE" -ForegroundColor Green
    Write-Host "    Port 3000: FREE" -ForegroundColor Green
} else {
    if ($Port8000Active) {
        $pids = ($Port8000Active | Select-Object -ExpandProperty OwningProcess -Unique) -join ', '
        Write-Host "[!] Port 8000 is still listening (PID: $pids)." -ForegroundColor Yellow
    }
    if ($Port3000Active) {
        $pids = ($Port3000Active | Select-Object -ExpandProperty OwningProcess -Unique) -join ', '
        Write-Host "[!] Port 3000 is still listening (PID: $pids)." -ForegroundColor Yellow
    }
}

Write-Host "==============================================================" -ForegroundColor Yellow
