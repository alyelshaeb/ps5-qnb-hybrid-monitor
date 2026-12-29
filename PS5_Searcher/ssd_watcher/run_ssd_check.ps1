$ErrorActionPreference = "Stop"
$SsdDir = $PSScriptRoot
$RepoRoot = Split-Path -Parent (Split-Path -Parent $SsdDir)
$powerCheckScript = Join-Path $RepoRoot "Jarvis_System\check_power_state.ps1"
if ((Test-Path $powerCheckScript) -and ((& $powerCheckScript | Select-Object -Last 1) -eq "OFF")) { exit 0 }
$PythonExe = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$HubScript = Join-Path $RepoRoot "PS5_Searcher\missions_hub.py"
if ((Test-Path $HubScript) -and (Test-Path $PythonExe)) {
    $ssdEnabled = (& $PythonExe $HubScript --is-enabled ssd 2>$null | Select-Object -Last 1)
    if ($ssdEnabled -eq "OFF") { exit 0 }
}
$MonitorScript = Join-Path $SsdDir "ssd_monitor.py"
$LogFile = Join-Path $SsdDir "ssd_watcher.log"

$tsStart = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
if ((Test-Path $LogFile) -and ((Get-Item $LogFile).Length -gt 262144)) {
    $tail = Get-Content -Path $LogFile -Tail 150 -Encoding UTF8 -ErrorAction SilentlyContinue
    [System.IO.File]::WriteAllLines($LogFile, $tail, (New-Object System.Text.UTF8Encoding($false)))
}

$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = $PythonExe
$psi.Arguments = "`"$MonitorScript`" --notify"
$psi.WorkingDirectory = $SsdDir
$psi.UseShellExecute = $false
$psi.CreateNoWindow = $true
$psi.WindowStyle = [System.Diagnostics.ProcessWindowStyle]::Hidden
$psi.RedirectStandardOutput = $true
$psi.RedirectStandardError = $true
$psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
$psi.StandardErrorEncoding = [System.Text.Encoding]::UTF8

$proc = New-Object System.Diagnostics.Process
$proc.StartInfo = $psi
$null = $proc.Start()
$stdout = $proc.StandardOutput.ReadToEnd()
$stderr = $proc.StandardError.ReadToEnd()
$proc.WaitForExit()

Add-Content -Path $LogFile -Value "[$tsStart] Exit=$($proc.ExitCode) | $($stdout.Trim())" -Encoding UTF8
if ($stderr -and $stderr.Trim()) {
    Add-Content -Path $LogFile -Value "[$tsStart] STDERR: $($stderr.Trim())" -Encoding UTF8
}
exit $proc.ExitCode
