$ErrorActionPreference = "SilentlyContinue"
$RepoRoot = $PSScriptRoot
$FlagFile = Join-Path $RepoRoot "SYSTEM_PAUSED.flag"
$env:PATH = "$env:LOCALAPPDATA\Programs\MinGit\cmd;$env:LOCALAPPDATA\Programs\gh\bin;$env:PATH"

$wfState = ""
try {
    $wfState = (gh api /repos/alyelshaeb/ps5-qnb-hybrid-monitor/actions/workflows/ps5_monitor.yml --jq .state 2>$null | Out-String).Trim()
} catch {
    $wfState = ""
}

if ($wfState -eq "active") {
    if (Test-Path $FlagFile) {
        Remove-Item -Path $FlagFile -Force -ErrorAction SilentlyContinue
    }
    Write-Output "ON"
    exit 0
} elseif ($wfState) {
    $ts = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    [System.IO.File]::WriteAllText($FlagFile, "Synced OFF ($wfState) on $ts`n", (New-Object System.Text.UTF8Encoding($false)))
    Write-Output "OFF"
    exit 0
}

if (Test-Path $FlagFile) {
    Write-Output "OFF"
} else {
    Write-Output "ON"
}
exit 0
