$ErrorActionPreference = "SilentlyContinue"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$FlagFile = Join-Path $RepoRoot "SYSTEM_PAUSED.flag"
$PowerUrl = "https://ps5-qnb-monitor-worker.alyelshaeb.workers.dev/power-status"

$remotePower = ""
try {
    $resp = Invoke-RestMethod -Uri $PowerUrl -Method Get -TimeoutSec 6
    if ($resp -and $resp.ok -and $resp.power) {
        $remotePower = ([string]$resp.power).ToUpper()
    }
} catch {
    $remotePower = ""
}

if ($remotePower -eq "ON") {
    if (Test-Path $FlagFile) {
        Remove-Item -Path $FlagFile -Force -ErrorAction SilentlyContinue
    }
    Write-Output "ON"
    exit 0
} elseif ($remotePower -eq "OFF") {
    $ts = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    [System.IO.File]::WriteAllText($FlagFile, "Synced OFF on $ts`n", (New-Object System.Text.UTF8Encoding($false)))
    Write-Output "OFF"
    exit 0
}

if (Test-Path $FlagFile) {
    Write-Output "OFF"
} else {
    Write-Output "ON"
}
exit 0
