[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$ScriptPath = Join-Path $PSScriptRoot "run_local_check.ps1"
$BotScriptPath = Join-Path $PSScriptRoot "telegram_bot_listener.ps1"

if (-not (Test-Path $ScriptPath)) {
    throw "Could not find run_local_check.ps1 at: $ScriptPath"
}
if (-not (Test-Path $BotScriptPath)) {
    throw "Could not find telegram_bot_listener.ps1 at: $BotScriptPath"
}

$CurrentUser = "$env:USERDOMAIN\$env:USERNAME"
$Principal = New-ScheduledTaskPrincipal -UserId $CurrentUser -LogonType Interactive -RunLevel Limited

# 1. PS5_Monitor_Hourly: Runs every 1 hour while the laptop is on
$HourlyAction = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$ScriptPath`" -TriggerReason Hourly"
$HourlyTrigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Hours 1)
$HourlySettings = New-ScheduledTaskSettingsSet -RunOnlyIfNetworkAvailable -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew

Register-ScheduledTask `
    -TaskName "PS5_Monitor_Hourly" `
    -Action $HourlyAction `
    -Trigger $HourlyTrigger `
    -Principal $Principal `
    -Settings $HourlySettings `
    -Description "Runs local Antigravity PS5 & QNB monitor every hour and pushes laptop heartbeat." `
    -Force | Out-Null

# 2. PS5_Monitor_OnUnlock: Triggers on workstation unlock (SessionUnlock) and system wake with 15s delay
$UnlockAction = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$ScriptPath`" -TriggerReason OnUnlock"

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

$UnlockSettings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew

Register-ScheduledTask `
    -TaskName "PS5_Monitor_OnUnlock" `
    -Action $UnlockAction `
    -Trigger @($SessionUnlockTrigger, $SystemWakeTrigger) `
    -Principal $Principal `
    -Settings $UnlockSettings `
    -Description "Runs immediate Antigravity PS5 & QNB verification 15 seconds after workstation unlock or wake." `
    -Force | Out-Null

# 3. PS5_Monitor_TelegramBot: Listens silently for status / check / help messages on Telegram
$BotAction = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$BotScriptPath`""
$BotTrigger = New-ScheduledTaskTrigger -AtLogOn -User $CurrentUser
$BotSettings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew

Register-ScheduledTask `
    -TaskName "PS5_Monitor_TelegramBot" `
    -Action $BotAction `
    -Trigger $BotTrigger `
    -Principal $Principal `
    -Settings $BotSettings `
    -Description "Listens for status/check/help Telegram commands for the PS5 & QNB monitor." `
    -Force | Out-Null

try {
    Start-ScheduledTask -TaskName "PS5_Monitor_TelegramBot" -ErrorAction SilentlyContinue
} catch {}

Write-Output "Registered PS5_Monitor_Hourly, PS5_Monitor_OnUnlock, and PS5_Monitor_TelegramBot successfully."
Get-ScheduledTask -TaskName "PS5_Monitor_*" | Select-Object TaskName, State | Format-Table -AutoSize
Get-ScheduledTask -TaskName "PS5_Monitor_*" | Get-ScheduledTaskInfo | Select-Object TaskName, NextRunTime, LastRunTime, LastTaskResult | Format-Table -AutoSize
