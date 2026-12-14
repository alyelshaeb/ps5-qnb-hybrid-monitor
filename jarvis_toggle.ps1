[CmdletBinding()]
param(
    [ValidateSet("On", "Off", "Toggle", "Status")]
    [string]$Action = "Toggle"
)

$ErrorActionPreference = "Continue"
$RepoRoot = $PSScriptRoot
$FlagFile = Join-Path $RepoRoot "SYSTEM_PAUSED.flag"
$StateFile = Join-Path $RepoRoot "state.json"
$LogDir = Join-Path $RepoRoot "logs"
$StatusLog = Join-Path $LogDir "toggle_status.txt"
$SilentVbs = Join-Path $RepoRoot "run_silent.vbs"
$ListenerScript = Join-Path $RepoRoot "jarvis_inbound_listener.ps1"

$env:PATH = "$env:LOCALAPPDATA\Programs\MinGit\cmd;$env:LOCALAPPDATA\Programs\gh\bin;$env:PATH"

if (-not (Test-Path $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
}

function Set-PausedStateInJson {
    param([bool]$IsPaused)
    try {
        if (-not (Test-Path $StateFile)) { return }
        $raw = [System.IO.File]::ReadAllText($StateFile, [System.Text.Encoding]::UTF8)
        $obj = $raw | ConvertFrom-Json
        if ($null -eq $obj.PSObject.Properties["system_paused"]) {
            $obj | Add-Member -NotePropertyName "system_paused" -NotePropertyValue $IsPaused
        } else {
            $obj.system_paused = $IsPaused
        }
        $json = $obj | ConvertTo-Json -Depth 15
        [System.IO.File]::WriteAllText($StateFile, $json + "`n", (New-Object System.Text.UTF8Encoding($false)))

        Push-Location $RepoRoot
        try {
            git add state.json | Out-Null
            $diffCheck = git diff --cached --name-only -- state.json
            if ($diffCheck) {
                $label = if ($IsPaused) { "Pause" } else { "Resume" }
                git commit -m "${label}: Set system_paused=$IsPaused" | Out-Null
                git pull --rebase --autostash origin main | Out-Null
                git push origin main | Out-Null
            }
        } finally {
            Pop-Location
        }
    } catch {}
}

if ($Action -eq "Toggle") {
    $Action = if (Test-Path $FlagFile) { "On" } else { "Off" }
}

if ($Action -eq "Status") {
    if (Test-Path $FlagFile) {
        Write-Output "OFF"
    } else {
        Write-Output "ON"
    }
    exit 0
}

$ts = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")

if ($Action -eq "Off") {
    $flagMsg = "All JARVIS, PS5, and SSD systems paused via ON/OFF button on $ts."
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

    try { gh workflow disable 434752403 | Out-Null } catch {}
    Set-PausedStateInJson -IsPaused $true

    [System.IO.File]::WriteAllText($StatusLog, "[$ts] OFF (Paused)`n", (New-Object System.Text.UTF8Encoding($false)))
    Write-Output "OFF"
    exit 0
}

if ($Action -eq "On") {
    if (Test-Path $FlagFile) {
        Remove-Item -Path $FlagFile -Force -ErrorAction SilentlyContinue
    }

    Enable-ScheduledTask -TaskName "PS5_Jarvis_Inbound_Listener" -ErrorAction SilentlyContinue | Out-Null
    if ((Test-Path $SilentVbs) -and (Test-Path $ListenerScript)) {
        Start-Process -FilePath "wscript.exe" -ArgumentList "//B //Nologo `"$SilentVbs`" `"$ListenerScript`"" -WindowStyle Hidden
    }

    try { gh workflow enable 434752403 | Out-Null } catch {}
    Set-PausedStateInJson -IsPaused $false

    [System.IO.File]::WriteAllText($StatusLog, "[$ts] ON (Running)`n", (New-Object System.Text.UTF8Encoding($false)))
    Write-Output "ON"
    exit 0
}
