[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$SearcherDir = $PSScriptRoot
$RepoRoot = Split-Path -Parent $SearcherDir
$powerCheckScript = Join-Path $RepoRoot "Jarvis_System\check_power_state.ps1"
if ((Test-Path $powerCheckScript) -and ((& $powerCheckScript | Select-Object -Last 1) -eq "OFF")) { exit 0 }
$LogDir = Join-Path $RepoRoot "logs"
$LogFile = Join-Path $LogDir "local_check.log"
$LockFile = Join-Path $LogDir "local_check.lock"
$RunMarkerFile = Join-Path $LogDir "run_marker.json"
$HealthFile = Join-Path $LogDir "health.json"
$RetryStateFile = Join-Path $LogDir "retry_state.json"
$StateFile = Join-Path $RepoRoot "state.json"
$MainScript = Join-Path $SearcherDir "run_local_check.ps1"

if (-not (Test-Path $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
}

# 1. Never overlap with an active run_local_check.ps1 instance.
$hasStaleLock = $false
if (Test-Path $LockFile) {
    try {
        $lockItem = Get-Item -Path $LockFile -ErrorAction Stop
        $lockAgeMinutes = ((Get-Date) - $lockItem.LastWriteTime).TotalMinutes
        $existingPidRaw = (Get-Content -Path $LockFile -Raw -Encoding UTF8).Trim()
        $existingPid = 0
        if ([int]::TryParse($existingPidRaw, [ref]$existingPid)) {
            $existingProc = Get-Process -Id $existingPid -ErrorAction SilentlyContinue
            if ($existingProc -and ($existingProc.ProcessName -match '^(powershell|pwsh)$') -and ($lockAgeMinutes -lt 25)) {
                exit 0
            }
        }
        $hasStaleLock = $true
    } catch {
        $hasStaleLock = $true
    }
}

# 2. Check whether a retry is actually needed.
$retryReason = ""
if ((Test-Path $RunMarkerFile) -or $hasStaleLock) {
    $retryReason = "previous check was interrupted mid-run"
} elseif (Test-Path $HealthFile) {
    try {
        $h = Get-Content -Path $HealthFile -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($h -and [int]$h.consecutive_local_failures -gt 0 -and $h.last_updated_utc) {
            $hDt = [datetime]::Parse([string]$h.last_updated_utc, [System.Globalization.CultureInfo]::InvariantCulture, [System.Globalization.DateTimeStyles]::AdjustToUniversal)
            $hAgeMin = ((Get-Date).ToUniversalTime() - $hDt).TotalMinutes
            if ($hAgeMin -lt 55) {
                $retryReason = "previous check failed ($([int]$h.consecutive_local_failures) error)"
            }
        }
    } catch {}
}

if (-not $retryReason -and (Test-Path $StateFile)) {
    try {
        $st = Get-Content -Path $StateFile -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($st -and $st.last_laptop_heartbeat) {
            $hbDt = [datetime]::Parse([string]$st.last_laptop_heartbeat, [System.Globalization.CultureInfo]::InvariantCulture, [System.Globalization.DateTimeStyles]::AdjustToUniversal)
            $hbAgeMin = ((Get-Date).ToUniversalTime() - $hbDt).TotalMinutes
            if ($hbAgeMin -ge 68) {
                $retryReason = "last laptop check is $([int][math]::Round($hbAgeMin))m old"
            }
        }
    } catch {}
}

if (-not $retryReason) {
    exit 0
}

# 3. Rate limit: at most 2 automatic retries in any 60-minute rolling window.
$nowUtc = (Get-Date).ToUniversalTime()
$cutoffUtc = $nowUtc.AddMinutes(-60)
$recentRetries = New-Object System.Collections.Generic.List[string]
if (Test-Path $RetryStateFile) {
    try {
        $rawList = Get-Content -Path $RetryStateFile -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($tsItem in @($rawList)) {
            if (-not $tsItem) { continue }
            try {
                $dtItem = [datetime]::Parse([string]$tsItem, [System.Globalization.CultureInfo]::InvariantCulture, [System.Globalization.DateTimeStyles]::AdjustToUniversal)
                if ($dtItem -ge $cutoffUtc) {
                    $recentRetries.Add($dtItem.ToString("yyyy-MM-ddTHH:mm:ssZ"))
                }
            } catch {}
        }
    } catch {}
}

if ($recentRetries.Count -ge 2) {
    exit 0
}

$recentRetries.Add($nowUtc.ToString("yyyy-MM-ddTHH:mm:ssZ"))
try {
    $retryJson = ConvertTo-Json -InputObject @($recentRetries.ToArray()) -Compress
    [System.IO.File]::WriteAllText($RetryStateFile, $retryJson, (New-Object System.Text.UTF8Encoding($false)))
} catch {}

$localTs = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
Add-Content -Path $LogFile -Value "[$localTs] [RetryWatchdog] Triggering automatic retry ($retryReason)..." -Encoding UTF8

& $MainScript -TriggerReason Hourly
exit $LASTEXITCODE
