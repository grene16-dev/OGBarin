param(
    [int[]]$Ports = @(8010, 8020, 8030, 8040)
)

$ErrorActionPreference = "SilentlyContinue"

$killed = 0
foreach ($p in $Ports) {
    $conns = Get-NetTCPConnection -LocalPort $p -State Listen
    if (-not $conns) { continue }
    $pids = $conns | Select-Object -ExpandProperty OwningProcess -Unique
    foreach ($pid in $pids) {
        Stop-Process -Id $pid -Force
        Write-Host "Stopped PID $pid on port $p"
        $killed++
    }
}

if ($killed -eq 0) {
    Write-Host "No listening OGBarin process found on ports: $($Ports -join ', ')"
}
