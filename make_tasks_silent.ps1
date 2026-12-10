$ErrorActionPreference = "Stop"
$vbs = 'D:\My Files\Work\JARVIS\run_silent.vbs'
$tasks = @(
    @{ Name = 'PS5_Monitor_Hourly'; Arg = "//B //Nologo `"$vbs`" `"D:\My Files\Work\JARVIS\run_local_check.ps1`" -TriggerReason Hourly" },
    @{ Name = 'PS5_Monitor_OnUnlock'; Arg = "//B //Nologo `"$vbs`" `"D:\My Files\Work\JARVIS\run_local_check.ps1`" -TriggerReason OnUnlock" },
    @{ Name = 'PS5_Monitor_Retry_Watchdog'; Arg = "//B //Nologo `"$vbs`" `"D:\My Files\Work\JARVIS\retry_if_interrupted.ps1`"" },
    @{ Name = 'PS5_Jarvis_Inbound_Listener'; Arg = "//B //Nologo `"$vbs`" `"D:\My Files\Work\JARVIS\jarvis_inbound_listener.ps1`"" }
)

foreach ($t in $tasks) {
    $taskObj = Get-ScheduledTask -TaskName $t.Name -ErrorAction SilentlyContinue
    if (-not $taskObj) {
        Write-Output "Skipped (not found): $($t.Name)"
        continue
    }
    $act = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument $t.Arg -WorkingDirectory 'D:\My Files\Work\JARVIS'
    $taskObj.Settings.Hidden = $true
    Set-ScheduledTask -TaskName $t.Name -Action $act -Settings $taskObj.Settings | Out-Null
    Write-Output "Updated cleanly: $($t.Name) (completely hidden now)"
}
Write-Output ""
Write-Output "All background schedules are now completely hidden. You can close this window."
