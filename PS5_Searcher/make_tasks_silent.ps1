[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$SearcherDir = $PSScriptRoot
$RepoRoot = Split-Path -Parent $SearcherDir
$JarvisDir = Join-Path $RepoRoot "Jarvis_System"
$VbsPath = Join-Path $RepoRoot "run_silent.vbs"
$SsdDir = Join-Path $SearcherDir "ssd_watcher"
$GtaDir = Join-Path $SearcherDir "gta6_watcher"

if (-not (Test-Path $VbsPath)) {
    throw "Could not find run_silent.vbs at: $VbsPath"
}

$tasks = @(
    @{
        Name    = "PS5_Monitor_Hourly"
        Arg     = "//B //Nologo `"$VbsPath`" `"$(Join-Path $SearcherDir 'run_local_check.ps1')`" -TriggerReason Hourly"
        WorkDir = $RepoRoot
    },
    @{
        Name    = "PS5_Monitor_OnUnlock"
        Arg     = "//B //Nologo `"$VbsPath`" `"$(Join-Path $SearcherDir 'run_local_check.ps1')`" -TriggerReason OnUnlock"
        WorkDir = $RepoRoot
    },
    @{
        Name    = "PS5_Monitor_Retry_Watchdog"
        Arg     = "//B //Nologo `"$VbsPath`" `"$(Join-Path $SearcherDir 'retry_if_interrupted.ps1')`""
        WorkDir = $RepoRoot
    },
    @{
        Name    = "PS5_SSD_Cash_Watcher"
        Arg     = "//B //Nologo `"$VbsPath`" `"$(Join-Path $SsdDir 'run_ssd_check.ps1')`""
        WorkDir = $SsdDir
    },
    @{
        Name    = "PS5_GTA6_Watcher"
        Arg     = "//B //Nologo `"$VbsPath`" `"$(Join-Path $GtaDir 'run_gta6_check.ps1')`""
        WorkDir = $GtaDir
    },
    @{
        Name    = "PS5_Jarvis_Inbound_Listener"
        Arg     = "//B //Nologo `"$VbsPath`" `"$(Join-Path $JarvisDir 'jarvis_inbound_listener.ps1')`""
        WorkDir = $RepoRoot
    }
)

$failures = @()
foreach ($t in $tasks) {
    $taskObj = Get-ScheduledTask -TaskName $t.Name -ErrorAction SilentlyContinue
    if (-not $taskObj) {
        Write-Output "Skipped (not found): $($t.Name)"
        continue
    }
    $wasDisabled = ($taskObj.State -eq "Disabled")
    try {
        $act = New-ScheduledTaskAction -Execute "wscript.exe" -Argument $t.Arg -WorkingDirectory $t.WorkDir
        $taskObj.Settings.Hidden = $true
        Set-ScheduledTask -TaskName $t.Name -Action $act -Settings $taskObj.Settings | Out-Null
        if ($wasDisabled) {
            Disable-ScheduledTask -TaskName $t.Name | Out-Null
        }
        Write-Output "Updated cleanly: $($t.Name) (WorkDir=$($t.WorkDir), State=$($taskObj.State), hidden)"
    } catch {
        $msg = "Failed to update $($t.Name): $($_.Exception.Message)"
        Write-Warning $msg
        $failures += $msg
    }
}

Write-Output ""
if ($failures.Count -gt 0) {
    Write-Warning "Some tasks could not be updated (re-run this script from an Administrator PowerShell window):"
    $failures | ForEach-Object { Write-Warning " - $_" }
    exit 1
}

Write-Output "All 6 background schedules are updated and hidden."
