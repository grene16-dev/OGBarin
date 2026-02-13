param(
    [int[]]$PortCandidates = @(8010, 8020, 8030, 8040)
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $repoRoot

function Test-PortFree {
    param([int]$Port)
    $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Port)
    try {
        $listener.Start()
        return $true
    }
    catch {
        return $false
    }
    finally {
        try { $listener.Stop() } catch {}
    }
}

function Ensure-Venv {
    $venvPython = Join-Path $repoRoot ".venv\Scripts\python.exe"
    if (-not (Test-Path $venvPython)) {
        Write-Host "[setup] Creating .venv..."
        python -m venv .venv
    }
    . (Join-Path $repoRoot ".venv\Scripts\Activate.ps1")
}

function Ensure-Requirements {
    $req = Join-Path $repoRoot "requirements.txt"
    if (-not (Test-Path $req)) { return }
    $stamp = Join-Path $repoRoot ".venv\.requirements.sha256"
    $hash = (Get-FileHash -Algorithm SHA256 -Path $req).Hash
    $prev = ""
    if (Test-Path $stamp) { $prev = (Get-Content $stamp -Raw).Trim() }
    if ($hash -ne $prev) {
        Write-Host "[setup] Installing requirements..."
        python -m pip install -r $req
        Set-Content -Path $stamp -Value $hash -Encoding ASCII
    }
}

Ensure-Venv
Ensure-Requirements

$port = $null
foreach ($candidate in $PortCandidates) {
    if (Test-PortFree -Port $candidate) {
        $port = $candidate
        break
    }
}
if (-not $port) {
    throw "No free port found in candidates: $($PortCandidates -join ', ')"
}

$logsDir = Join-Path $repoRoot "logs"
New-Item -ItemType Directory -Path $logsDir -Force | Out-Null
$logPath = Join-Path $logsDir "server.log"
if (Test-Path $logPath) {
    $maxBytes = 5MB
    $size = (Get-Item $logPath).Length
    if ($size -ge $maxBytes) {
        $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
        Move-Item -Force $logPath (Join-Path $logsDir ("server-$stamp.log"))
    }
}

$env:OGBARIN_PORT = "$port"
$env:OGBARIN_LOG_PATH = $logPath

Write-Host "[run] OGBarin starting on http://127.0.0.1:$port/"
Write-Host "[run] Logs: $logPath"
Write-Host "[run] Close this window to stop."

Add-Content -Path $logPath -Value ("`n=== START {0} port={1} ===" -f (Get-Date -Format o), $port)
Start-Process "http://127.0.0.1:$port/"

python -m uvicorn backend.main:app --host 127.0.0.1 --port $port 2>&1 | Tee-Object -FilePath $logPath -Append
