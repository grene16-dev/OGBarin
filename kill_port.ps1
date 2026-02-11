<#
Usage:
  .\kill_port.ps1
  .\kill_port.ps1 -Port 8011 -ConfirmText "KILL-8011"

Description:
  Frees a TCP port by stopping any process currently listening on it.
  Safety check requires -ConfirmText to exactly match "KILL-<Port>".
#>

[CmdletBinding()]
param(
    [int]$Port = 8010,
    [string]$ConfirmText
)

$required = "KILL-$Port"
if ([string]::IsNullOrWhiteSpace($ConfirmText) -or $ConfirmText -ne $required) {
    Write-Host "Safety check failed." -ForegroundColor Yellow
    Write-Host "Re-run with: -ConfirmText \"$required\"" -ForegroundColor Yellow
    exit 1
}

Write-Host "Checking listeners on port $Port..." -ForegroundColor Cyan

$listeners = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if (-not $listeners) {
    Write-Host "No listening process found on port $Port. Nothing to stop." -ForegroundColor Green
    exit 0
}

$pids = $listeners | Select-Object -ExpandProperty OwningProcess -Unique

foreach ($pid in $pids) {
    try {
        $proc = Get-Process -Id $pid -ErrorAction Stop
        Write-Host "Stopping PID $pid ($($proc.ProcessName))..." -ForegroundColor Cyan
        Stop-Process -Id $pid -Force -ErrorAction Stop
        Write-Host "Stopped PID $pid." -ForegroundColor Green
    }
    catch {
        Write-Host "Failed to stop PID $pid: $($_.Exception.Message)" -ForegroundColor Red
    }
}

Start-Sleep -Milliseconds 300
$remaining = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($remaining) {
    Write-Host "Port $Port is still in use." -ForegroundColor Red
    exit 1
}

Write-Host "Port $Port is now free." -ForegroundColor Green
