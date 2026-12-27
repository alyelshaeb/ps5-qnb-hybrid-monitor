[CmdletBinding()]
param(
    [ValidateSet("On", "Off", "Toggle", "Status")]
    [string]$Action = "Toggle"
)

$ErrorActionPreference = "Continue"
$JarvisDir = $PSScriptRoot
$RepoRoot = Split-Path -Parent $JarvisDir
$FlagFile = Join-Path $RepoRoot "SYSTEM_PAUSED.flag"
$PowerScript = Join-Path $JarvisDir "check_power_state.ps1"
$EnvFile = Join-Path $RepoRoot ".env"
$LogDir = Join-Path $RepoRoot "logs"
$StatusLog = Join-Path $LogDir "toggle_status.txt"
$SilentVbs = Join-Path $RepoRoot "run_silent.vbs"
$ListenerScript = Join-Path $JarvisDir "jarvis_inbound_listener.ps1"
$PowerUrl = "https://ps5-qnb-monitor-worker.alyelshaeb.workers.dev/power-status"

if (-not (Test-Path $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
}

function Set-RemotePower {
    param([ValidateSet("ON", "OFF")] [string]$TargetState)
    try {
        if (-not (Test-Path $EnvFile)) { return }
        $callTok = ((Get-Content $EnvFile | Where-Object { $_ -match '^CALL_TRIGGER_TOKEN=' } | Select-Object -First 1) -replace '^CALL_TRIGGER_TOKEN=','').Trim().Trim('"').Trim("'")
        if (-not $callTok) { return }
        Invoke-RestMethod -Uri "${PowerUrl}?state=${TargetState}" -Method Post -Headers @{ "X-Jarvis-Token" = $callTok } -TimeoutSec 10 | Out-Null
    } catch {}
}

if ($Action -eq "Toggle") {
    $cur = if (Test-Path $PowerScript) { (& $PowerScript | Select-Object -Last 1) } elseif (Test-Path $FlagFile) { "OFF" } else { "ON" }
    $Action = if ($cur -eq "OFF") { "On" } else { "Off" }
}

if ($Action -eq "Status") {
    if (Test-Path $PowerScript) {
        $res = (& $PowerScript | Select-Object -Last 1)
        Write-Output $res
    } elseif (Test-Path $FlagFile) {
        Write-Output "OFF"
    } else {
        Write-Output "ON"
    }
    exit 0
}

$ts = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")

if ($Action -eq "Off") {
    $flagMsg = "All JARVIS, PS5, and SSD systems paused on $ts."
    [System.IO.File]::WriteAllText($FlagFile, $flagMsg + "`n", (New-Object System.Text.UTF8Encoding($false)))

    Stop-ScheduledTask -TaskName "PS5_Jarvis_Inbound_Listener" -ErrorAction SilentlyContinue
    Disable-ScheduledTask -TaskName "PS5_Jarvis_Inbound_Listener" -ErrorAction SilentlyContinue | Out-Null

    $parentPid = 0
    try {
        $parentPid = (Get-CimInstance Win32_Process -Filter "ProcessId=$PID" -ErrorAction SilentlyContinue).ParentProcessId
    } catch {}
    $procPattern = '(?:-File\s+["'']?[^"'']*\\(?:jarvis_inbound_listener|run_local_check|run_ssd_check|retry_if_interrupted)\.ps1|(?:monitor|ssd_monitor)\.py)'
    $running = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
        $_.ProcessId -ne $PID -and $_.ProcessId -ne $parentPid -and
        ($_.Name -match '^(powershell|pwsh|python)') -and
        $_.CommandLine -match $procPattern
    }
    foreach ($p in $running) {
        Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
    }

    Set-RemotePower -TargetState "OFF"

    [System.IO.File]::WriteAllText($StatusLog, "[$ts] OFF (Paused)`n", (New-Object System.Text.UTF8Encoding($false)))
    Write-Output "OFF"
    exit 0
}

if ($Action -eq "On") {
    if (Test-Path $FlagFile) {
        Remove-Item -Path $FlagFile -Force -ErrorAction SilentlyContinue
    }

    Set-RemotePower -TargetState "ON"

    Enable-ScheduledTask -TaskName "PS5_Jarvis_Inbound_Listener" -ErrorAction SilentlyContinue | Out-Null
    if ((Test-Path $SilentVbs) -and (Test-Path $ListenerScript)) {
        Start-Process -FilePath "wscript.exe" -ArgumentList "//B //Nologo `"$SilentVbs`" `"$ListenerScript`"" -WindowStyle Hidden
    }

    [System.IO.File]::WriteAllText($StatusLog, "[$ts] ON (Running)`n", (New-Object System.Text.UTF8Encoding($false)))
    Write-Output "ON"
    exit 0
}
