[CmdletBinding()]
param(
    [ValidateSet("Hourly", "OnUnlock", "Manual")]
    [string]$TriggerReason = "Manual"
)

$ErrorActionPreference = "Stop"
$RepoRoot = $PSScriptRoot
$LogDir = Join-Path $RepoRoot "logs"
$LogFile = Join-Path $LogDir "local_check.log"
$PromptFile = Join-Path $RepoRoot "local_check_prompt.txt"
$StateFile = Join-Path $RepoRoot "state.json"

if (-not (Test-Path $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
}

function Write-Log {
    param([string]$Message)
    $ts = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    $line = "[$ts] [$TriggerReason] $Message"
    Add-Content -Path $LogFile -Value $line -Encoding UTF8
    Write-Output $line
}

function Resolve-Tool {
    param(
        [string]$CommandName,
        [string[]]$FallbackPaths
    )
    $cmd = Get-Command $CommandName -ErrorAction SilentlyContinue
    if ($cmd) {
        return $cmd.Source
    }
    foreach ($candidate in $FallbackPaths) {
        if ($candidate -and (Test-Path $candidate)) {
            return $candidate
        }
    }
    return $null
}

$GitExe = Resolve-Tool -CommandName "git" -FallbackPaths @(
    "$env:LOCALAPPDATA\Programs\MinGit\cmd\git.exe",
    "C:\Program Files\Git\cmd\git.exe",
    "C:\Program Files (x86)\Git\cmd\git.exe"
)

if (-not $GitExe) {
    Write-Log "ERROR: git.exe not found. Install Git or MinGit and retry."
    exit 1
}

$AgyExe = Resolve-Tool -CommandName "agy" -FallbackPaths @(
    "$env:LOCALAPPDATA\agy\bin\agy.exe",
    "$env:LOCALAPPDATA\agy\bin\agy.cmd",
    "$env:USERPROFILE\.local\bin\agy.exe"
)

if ($TriggerReason -eq "OnUnlock") {
    Write-Log "Wake/unlock trigger detected; waiting for network connectivity (up to 30s)..."
    $connected = $false
    for ($i = 0; $i -lt 10; $i++) {
        try {
            $null = [System.Net.Dns]::GetHostAddresses("github.com")
            $connected = $true
            break
        } catch {
            Start-Sleep -Seconds 3
        }
    }
    if (-not $connected) {
        Write-Log "WARNING: Network did not resolve github.com within 30s; proceeding anyway."
    }
}

Push-Location $RepoRoot
try {
    Write-Log "Step 1: Syncing latest state.json from GitHub..."
    & $GitExe pull --rebase --autostash origin main 2>&1 | ForEach-Object { Write-Log "git pull: $_" }
    if ($LASTEXITCODE -ne 0) {
        Write-Log "WARNING: git pull returned exit code $LASTEXITCODE; continuing with local state."
    }

    if (-not $AgyExe) {
        Write-Log "ERROR: Antigravity CLI ('agy') is not installed. Run: irm https://antigravity.google/cli/install.ps1 | iex"
        exit 1
    }

    if (-not (Test-Path $PromptFile)) {
        Write-Log "ERROR: Missing prompt file at $PromptFile"
        exit 1
    }

    Write-Log "Step 2: Running full Antigravity AI verification immediately..."
    $PromptContent = Get-Content -Path $PromptFile -Raw -Encoding UTF8
    $FullPrompt = "[Trigger: $TriggerReason] Please execute the full live verification immediately.`n`n$PromptContent"

    & $AgyExe -p $FullPrompt 2>&1 | ForEach-Object { Write-Log "agy: $_" }
    $AgyExit = $LASTEXITCODE
    if ($AgyExit -ne 0) {
        Write-Log "ERROR: agy exited with code $AgyExit; skipping heartbeat push so GitHub Actions stays active."
        exit $AgyExit
    }

    Write-Log "Step 3: Ensuring fresh laptop heartbeat in state.json..."
    if (Test-Path $StateFile) {
        $StateObj = Get-Content -Path $StateFile -Raw -Encoding UTF8 | ConvertFrom-Json
        $UtcNow = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
        $StateObj.last_laptop_heartbeat = $UtcNow
        $StateObj.last_run_source = "laptop"
        $StateObj.last_run_timestamp = $UtcNow
        $StateObj | ConvertTo-Json -Depth 10 | Set-Content -Path $StateFile -Encoding UTF8
    }

    & $GitExe add state.json
    $DiffCheck = & $GitExe diff --cached --name-only
    if ($DiffCheck) {
        & $GitExe commit -m "heartbeat: laptop check ($TriggerReason)" 2>&1 | ForEach-Object { Write-Log "git commit: $_" }
        & $GitExe push origin main 2>&1 | ForEach-Object { Write-Log "git push: $_" }
        if ($LASTEXITCODE -ne 0) {
            Write-Log "Push rejected; pulling with rebase and retrying once..."
            & $GitExe pull --rebase --autostash origin main 2>&1 | ForEach-Object { Write-Log "git pull retry: $_" }
            & $GitExe push origin main 2>&1 | ForEach-Object { Write-Log "git push retry: $_" }
            if ($LASTEXITCODE -ne 0) {
                Write-Log "ERROR: git push failed after retry."
                exit $LASTEXITCODE
            }
        }
        Write-Log "Heartbeat pushed to GitHub; cloud fallback paused for 70 minutes."
    } else {
        Write-Log "No state.json changes to push."
    }
} finally {
    Pop-Location
}
