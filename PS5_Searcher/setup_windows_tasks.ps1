[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$SearcherDir = $PSScriptRoot
$RepoRoot = Split-Path -Parent $SearcherDir
$JarvisDir = Join-Path $RepoRoot "Jarvis_System"
$VbsPath = Join-Path $RepoRoot "run_silent.vbs"
$LocalCheckPath = Join-Path $SearcherDir "run_local_check.ps1"
$RetryPath = Join-Path $SearcherDir "retry_if_interrupted.ps1"
$SsdDir = Join-Path $SearcherDir "ssd_watcher"
$SsdCheckPath = Join-Path $SsdDir "run_ssd_check.ps1"
$GtaDir = Join-Path $SearcherDir "gta6_watcher"
$GtaCheckPath = Join-Path $GtaDir "run_gta6_check.ps1"
$InboundPath = Join-Path $JarvisDir "jarvis_inbound_listener.ps1"

foreach ($req in @($VbsPath, $LocalCheckPath, $RetryPath, $SsdCheckPath, $GtaCheckPath, $InboundPath)) {
    if (-not (Test-Path $req)) {
        throw "Required monitor script missing: $req"
    }
}

$CurrentUser = "$env:USERDOMAIN\$env:USERNAME"
$Principal = New-ScheduledTaskPrincipal -UserId $CurrentUser -LogonType Interactive -RunLevel Limited

# Preserve PS5_Jarvis_Inbound_Listener's Disabled state unless explicitly enabled
$inboundWasEnabled = $false
$existingInbound = Get-ScheduledTask -TaskName "PS5_Jarvis_Inbound_Listener" -ErrorAction SilentlyContinue
if ($existingInbound -and $existingInbound.State -ne "Disabled") {
    $inboundWasEnabled = $true
}

# 1. PS5_Monitor_Hourly: Runs every 1 hour silently via run_silent.vbs
$HourlyAction = New-ScheduledTaskAction -Execute "wscript.exe" -Argument "//B //Nologo `"$VbsPath`" `"$LocalCheckPath`" -TriggerReason Hourly" -WorkingDirectory $RepoRoot
$HourlyTrigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Hours 1)
$HourlySettings = New-ScheduledTaskSettingsSet -RunOnlyIfNetworkAvailable -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -Hidden

Register-ScheduledTask `
    -TaskName "PS5_Monitor_Hourly" `
    -Action $HourlyAction `
    -Trigger $HourlyTrigger `
    -Principal $Principal `
    -Settings $HourlySettings `
    -Description "Runs local Antigravity PS5 & QNB monitor every hour and pushes laptop heartbeat." `
    -Force | Out-Null

# 2. PS5_Monitor_OnUnlock: Triggers on workstation unlock (SessionUnlock) and system wake with 15s delay
$UnlockAction = New-ScheduledTaskAction -Execute "wscript.exe" -Argument "//B //Nologo `"$VbsPath`" `"$LocalCheckPath`" -TriggerReason OnUnlock" -WorkingDirectory $RepoRoot

$SessionTriggerClass = Get-CimClass -ClassName MSFT_TaskSessionStateChangeTrigger -Namespace Root/Microsoft/Windows/TaskScheduler
$SessionUnlockTrigger = New-CimInstance -CimClass $SessionTriggerClass -Property @{
    StateChange = 8
    UserId      = $CurrentUser
    Delay       = "PT15S"
    Enabled     = $true
} -ClientOnly

$EventTriggerClass = Get-CimClass -ClassName MSFT_TaskEventTrigger -Namespace Root/Microsoft/Windows/TaskScheduler
$WakeEventQuery = "<QueryList><Query Id='0' Path='System'><Select Path='System'>*[System[Provider[@Name='Microsoft-Windows-Power-Troubleshooter'] and EventID=1]]</Select></Query></QueryList>"
$SystemWakeTrigger = New-CimInstance -CimClass $EventTriggerClass -Property @{
    Subscription = $WakeEventQuery
    Delay        = "PT15S"
    Enabled      = $true
} -ClientOnly

$UnlockSettings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -Hidden

Register-ScheduledTask `
    -TaskName "PS5_Monitor_OnUnlock" `
    -Action $UnlockAction `
    -Trigger @($SessionUnlockTrigger, $SystemWakeTrigger) `
    -Principal $Principal `
    -Settings $UnlockSettings `
    -Description "Runs immediate Antigravity PS5 & QNB verification 15 seconds after workstation unlock or wake." `
    -Force | Out-Null

# 3. PS5_Monitor_Retry_Watchdog: Runs every 10 minutes silently
$WatchdogAction = New-ScheduledTaskAction -Execute "wscript.exe" -Argument "//B //Nologo `"$VbsPath`" `"$RetryPath`"" -WorkingDirectory $RepoRoot
$WatchdogTrigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 10) -RepetitionDuration (New-TimeSpan -Days 3650)
$WatchdogSettings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 1) -Hidden

Register-ScheduledTask `
    -TaskName "PS5_Monitor_Retry_Watchdog" `
    -Action $WatchdogAction `
    -Trigger $WatchdogTrigger `
    -Principal $Principal `
    -Settings $WatchdogSettings `
    -Description "Checks every 10 minutes for interrupted PS5 monitor runs and retries safely." `
    -Force | Out-Null

# 4. PS5_SSD_Cash_Watcher: Daily 10:00 AM and 10:00 PM in ssd_watcher working directory
$SsdAction = New-ScheduledTaskAction -Execute "wscript.exe" -Argument "//B //Nologo `"$VbsPath`" `"$SsdCheckPath`"" -WorkingDirectory $SsdDir
$SsdTrigger1 = New-ScheduledTaskTrigger -Daily -At "10:00"
$SsdTrigger2 = New-ScheduledTaskTrigger -Daily -At "22:00"
$SsdSettings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -Hidden

Register-ScheduledTask `
    -TaskName "PS5_SSD_Cash_Watcher" `
    -Action $SsdAction `
    -Trigger @($SsdTrigger1, $SsdTrigger2) `
    -Principal $Principal `
    -Settings $SsdSettings `
    -Description "Runs daily PS5 internal NVMe SSD cash watcher." `
    -Force | Out-Null

# 5. PS5_GTA6_Watcher: Every 4 hours silently in gta6_watcher working directory
$GtaAction = New-ScheduledTaskAction -Execute "wscript.exe" -Argument "//B //Nologo `"$VbsPath`" `"$GtaCheckPath`"" -WorkingDirectory $GtaDir
$GtaTrigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5) -RepetitionInterval (New-TimeSpan -Hours 4)
$GtaSettings = New-ScheduledTaskSettingsSet -RunOnlyIfNetworkAvailable -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -Hidden

Register-ScheduledTask `
    -TaskName "PS5_GTA6_Watcher" `
    -Action $GtaAction `
    -Trigger $GtaTrigger `
    -Principal $Principal `
    -Settings $GtaSettings `
    -Description "Checks trusted Egypt digital stores every 4 hours for GTA 6 PS5 Standard Primary under 2,000 EGP." `
    -Force | Out-Null

# 6. PS5_Jarvis_Inbound_Listener: Logon + 10-minute watchdog, preserving Disabled state
$InboundAction = New-ScheduledTaskAction -Execute "wscript.exe" -Argument "//B //Nologo `"$VbsPath`" `"$InboundPath`"" -WorkingDirectory $RepoRoot
$InboundLogonTrigger = New-ScheduledTaskTrigger -AtLogOn -User $CurrentUser
$InboundRepeatTrigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 10)
$InboundSettings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) -Hidden

Register-ScheduledTask `
    -TaskName "PS5_Jarvis_Inbound_Listener" `
    -Action $InboundAction `
    -Trigger @($InboundLogonTrigger, $InboundRepeatTrigger) `
    -Principal $Principal `
    -Settings $InboundSettings `
    -Description "Runs Jarvis inbound SIP/Gemini voice bridge listener." `
    -Force | Out-Null

if (-not $inboundWasEnabled) {
    Disable-ScheduledTask -TaskName "PS5_Jarvis_Inbound_Listener" | Out-Null
}

# 6. Remove legacy local Telegram polling task (now handled 24/7 by Cloudflare Worker webhook)
try {
    $legacyBot = Get-ScheduledTask -TaskName "PS5_Monitor_TelegramBot" -ErrorAction SilentlyContinue
    if ($legacyBot) {
        Stop-ScheduledTask -TaskName "PS5_Monitor_TelegramBot" -ErrorAction SilentlyContinue
        Unregister-ScheduledTask -TaskName "PS5_Monitor_TelegramBot" -Confirm:$false -ErrorAction SilentlyContinue
    }
} catch {}

Write-Output "Registered all 6 PS5_* scheduled tasks under: $RepoRoot"
Get-ScheduledTask -TaskName "PS5_*" | Select-Object TaskName, State | Format-Table -AutoSize
Get-ScheduledTask -TaskName "PS5_*" | Get-ScheduledTaskInfo | Select-Object TaskName, NextRunTime, LastRunTime, LastTaskResult | Format-Table -AutoSize
