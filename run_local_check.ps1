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
$EnvFile = Join-Path $RepoRoot ".env"
$HealthFile = Join-Path $LogDir "health.json"

if (-not (Test-Path $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
}

# Ensure child processes can resolve git, gh, and agy even in non-interactive scheduled tasks.
$ExtraPaths = @(
    "$env:LOCALAPPDATA\Programs\MinGit\cmd",
    "$env:LOCALAPPDATA\Programs\gh\bin",
    "$env:LOCALAPPDATA\agy\bin"
) | Where-Object { $_ -and (Test-Path $_) }
if ($ExtraPaths.Count -gt 0) {
    $env:PATH = (($ExtraPaths -join ";") + ";" + $env:PATH)
}

function Write-Log {
    param([string]$Message)
    $ts = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    $line = "[$ts] [$TriggerReason] $Message"
    Add-Content -Path $LogFile -Value $line -Encoding UTF8
    Write-Host $line
}

function Invoke-Native {
    param(
        [string]$FilePath,
        [string[]]$Arguments,
        [string]$LogPrefix
    )
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $output = & $FilePath @Arguments 2>&1
        $exitCode = $LASTEXITCODE
        foreach ($item in $output) {
            $text = if ($item -is [System.Management.Automation.ErrorRecord]) {
                $item.ToString()
            } else {
                [string]$item
            }
            if ($text -and $text.Trim().Length -gt 0) {
                Write-Log "${LogPrefix}: $text"
            }
        }
        return $exitCode
    } finally {
        $ErrorActionPreference = $prevPref
    }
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

function Get-TelegramCreds {
    if (-not (Test-Path $EnvFile)) { return $null }
    $envMap = @{}
    Get-Content $EnvFile -Encoding UTF8 | ForEach-Object {
        if ($_ -match '^([^=]+)=(.*)$') {
            $envMap[$matches[1].Trim()] = $matches[2].Trim()
        }
    }
    if (-not $envMap["TELEGRAM_BOT_TOKEN"] -or -not $envMap["TELEGRAM_CHAT_ID"]) {
        return $null
    }
    return @{ Token = $envMap["TELEGRAM_BOT_TOKEN"]; ChatId = $envMap["TELEGRAM_CHAT_ID"] }
}

function Send-TelegramDirect {
    param([string]$MessageHtml)
    $creds = Get-TelegramCreds
    if (-not $creds) { return $false }
    $body = @{
        chat_id                  = $creds.ChatId
        text                     = $MessageHtml
        parse_mode               = "HTML"
        disable_web_page_preview = $true
    } | ConvertTo-Json -Compress
    try {
        $resp = Invoke-RestMethod -Uri "https://api.telegram.org/bot$($creds.Token)/sendMessage" -Method Post -ContentType "application/json" -Body $body -TimeoutSec 15
        return ($resp.ok -eq $true)
    } catch {
        Write-Log "WARNING: Failed to send Telegram message: $_"
        return $false
    }
}

function Update-LocalHealth {
    param(
        [bool]$Succeeded,
        [string]$Reason = ""
    )
    $failures = 0
    if (Test-Path $HealthFile) {
        try {
            $h = Get-Content -Path $HealthFile -Raw -Encoding UTF8 | ConvertFrom-Json
            $failures = [int]$h.consecutive_local_failures
        } catch {}
    }
    if ($Succeeded) {
        $failures = 0
    } else {
        $failures += 1
        if ($failures -eq 2 -or ($failures -ge 6 -and ($failures % 6 -eq 0))) {
            $null = Send-TelegramDirect "<b>PS5 Watcher Health Alert</b>`nYour laptop check ran into an issue $failures times in a row ($Reason). The online backup will still cover for you when needed."
        }
    }
    @{
        consecutive_local_failures = $failures
        last_updated_utc           = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    } | ConvertTo-Json | ForEach-Object { [System.IO.File]::WriteAllText($HealthFile, $_, (New-Object System.Text.UTF8Encoding($false))) }
}

function Send-DailyCheckInIfDue {
    param([object]$StateObj)
    $cairoNow = (Get-Date).ToUniversalTime().AddHours(2)
    $cairoToday = $cairoNow.ToString("yyyy-MM-dd")
    if ($StateObj.last_daily_ping_date -eq $cairoToday -or $cairoNow.Hour -lt 9) {
        return $false
    }

    $inStockList = @()
    if ($StateObj.seen_stock) {
        foreach ($prop in $StateObj.seen_stock.PSObject.Properties) {
            $st = $prop.Value
            if ($st.in_stock -eq $true -and $st.price_egp) {
                $priceFmt = ([double]$st.price_egp).ToString("N0")
                $inStockList += "$($prop.Name) ($priceFmt EGP)"
            }
        }
    }
    $stockSummary = if ($inStockList.Count -gt 0) { $inStockList -join ", " } else { "None" }

    $msg = "<b>Daily Check-In: PS5 &amp; QNB Watcher is Running</b>`n" +
           "Checked all 9 stores and QNB Egypt from your laptop.`n" +
           "No qualifying 18/24-month zero-fee deal under 3,000 EGP/month yet.`n" +
           "<b>In stock right now (pending QNB 18/24M offer):</b> $stockSummary"

    if (Send-TelegramDirect $msg) {
        $StateObj | Add-Member -NotePropertyName "last_daily_ping_date" -NotePropertyValue $cairoToday -Force
        Write-Log "Sent daily 9:00 AM Cairo check-in message to Telegram."
        return $true
    }
    return $false
}

function Format-OfferExpiryShort {
    param([string]$Expiry)
    if (-not $Expiry -or $Expiry -eq "unknown") { return "Active" }
    try {
        $dt = [datetime]::ParseExact($Expiry, "yyyy-MM-dd", [System.Globalization.CultureInfo]::InvariantCulture)
        return $dt.ToString("MMM d", [System.Globalization.CultureInfo]::InvariantCulture)
    } catch {
        return $Expiry
    }
}

function Get-ActiveQnbMap {
    param(
        [object]$StateObj,
        [string]$TodayCairo
    )
    $map = [ordered]@{}
    if (-not $StateObj -or -not $StateObj.seen_offers) { return $map }
    foreach ($field in @("qnb_nov_2026_18_24m", "qnb_dec_2026_18_24m")) {
        $list = $StateObj.seen_offers.$field
        if (-not $list) { continue }
        foreach ($raw in @($list)) {
            $parts = ([string]$raw).Split(":")
            if ($parts.Count -lt 3) { continue }
            $key = $parts[0].Trim()
            $exp = $parts[1].Trim()
            $tenures = $parts[2].Trim()
            if (-not $key -or -not $tenures) { continue }
            if ($exp -ne "unknown" -and $exp -lt $TodayCairo) { continue }
            if (-not $map.Contains($key) -or ($exp -ne "unknown" -and ($map[$key].Expiry -eq "unknown" -or $exp -ge $map[$key].Expiry))) {
                $map[$key] = @{ Expiry = $exp; Tenures = $tenures }
            }
        }
    }
    return $map
}

function Get-StateChanges {
    param(
        [object]$Prev,
        [object]$Curr,
        [string]$TodayCairo
    )
    $changes = New-Object System.Collections.Generic.List[string]
    if (-not $Prev -or -not $Curr) { return $changes }

    $storeOrder = [ordered]@{
        "btech"          = "B.TECH"
        "amazon_eg"      = "Amazon Egypt"
        "noon_eg"        = "Noon Egypt"
        "dubai_phone"    = "Dubai Phone"
        "vodafone_egypt" = "Vodafone Egypt"
        "2b_egypt"       = "2B Egypt"
        "dream_2000"     = "Dream 2000"
        "raya"           = "Raya Shop"
        "cairo_sales"    = "Cairo Sales"
    }

    foreach ($k in $storeOrder.Keys) {
        $label = $storeOrder[$k]
        $oldEntry = if ($Prev.seen_stock) { $Prev.seen_stock.$k } else { $null }
        $newEntry = if ($Curr.seen_stock) { $Curr.seen_stock.$k } else { $null }
        if (-not $oldEntry -and -not $newEntry) { continue }

        $oldIn = if ($oldEntry) { [bool]$oldEntry.in_stock } else { $false }
        $newIn = if ($newEntry) { [bool]$newEntry.in_stock } else { $false }
        $oldPrice = if ($oldEntry -and $null -ne $oldEntry.price_egp) { [double]$oldEntry.price_egp } else { $null }
        $newPrice = if ($newEntry -and $null -ne $newEntry.price_egp) { [double]$newEntry.price_egp } else { $null }

        if ($oldEntry -and ($oldIn -ne $newIn)) {
            if ($newIn) {
                $pricePart = if ($null -ne $newPrice) { " — " + $newPrice.ToString("N0", [System.Globalization.CultureInfo]::InvariantCulture) + " EGP" } else { "" }
                $changes.Add("${label}: back IN STOCK${pricePart}")
            } else {
                $pricePart = if ($null -ne $newPrice) { " (" + $newPrice.ToString("N0", [System.Globalization.CultureInfo]::InvariantCulture) + " EGP)" } else { "" }
                $changes.Add("${label}: changed from IN STOCK to Out of stock${pricePart}")
            }
        } elseif ($null -ne $oldPrice -and $null -ne $newPrice -and [Math]::Abs($oldPrice - $newPrice) -ge 1.0) {
            $oldFmt = $oldPrice.ToString("N0", [System.Globalization.CultureInfo]::InvariantCulture)
            $newFmt = $newPrice.ToString("N0", [System.Globalization.CultureInfo]::InvariantCulture)
            $changes.Add("${label}: price changed from $oldFmt EGP to $newFmt EGP")
        }
    }

    $qnbOrder = [ordered]@{
        "dubai_phone"    = "Dubai Phone"
        "vodafone_egypt" = "Vodafone Egypt"
        "2b_egypt"       = "2B Egypt"
        "dream_2000"     = "Dream 2000"
        "btech"          = "B.TECH"
        "amazon_eg"      = "Amazon Egypt"
        "noon_eg"        = "Noon Egypt"
        "raya"           = "Raya Shop"
        "cairo_sales"    = "Cairo Sales"
        "switch_plus"    = "Switch Plus"
    }
    $prevQ = Get-ActiveQnbMap -StateObj $Prev -TodayCairo $TodayCairo
    $currQ = Get-ActiveQnbMap -StateObj $Curr -TodayCairo $TodayCairo
    foreach ($k in $qnbOrder.Keys) {
        $label = $qnbOrder[$k]
        $oldOffer = if ($prevQ.Contains($k)) { $prevQ[$k] } else { $null }
        $newOffer = if ($currQ.Contains($k)) { $currQ[$k] } else { $null }
        if ($newOffer -and (-not $oldOffer -or $newOffer.Expiry -ne $oldOffer.Expiry -or $newOffer.Tenures -ne $oldOffer.Tenures)) {
            $tStr = ($newOffer.Tenures -split ",") -join "/"
            $expStr = Format-OfferExpiryShort $newOffer.Expiry
            $untilPart = if ($expStr -eq "Active") { "active" } else { "until $expStr" }
            $changes.Add("QNB ${tStr}M offer active at ${label} (${untilPart})")
        } elseif ($oldOffer -and -not $newOffer) {
            $changes.Add("QNB 18/24M offer ended at ${label}")
        }
    }
    return ,([string[]]$changes.ToArray())
}

$GitExe = Resolve-Tool -CommandName "git" -FallbackPaths @(
    "$env:LOCALAPPDATA\Programs\MinGit\cmd\git.exe",
    "C:\Program Files\Git\cmd\git.exe",
    "C:\Program Files (x86)\Git\cmd\git.exe"
)

if (-not $GitExe) {
    Write-Log "ERROR: git.exe not found. Install Git or MinGit and retry."
    Update-LocalHealth -Succeeded $false -Reason "git.exe missing"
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
    $pullExit = Invoke-Native -FilePath $GitExe -Arguments @("pull", "--rebase", "--autostash", "origin", "main") -LogPrefix "git pull"
    if ($pullExit -ne 0) {
        Write-Log "WARNING: git pull returned exit code $pullExit; continuing with local state."
    }

    $PrevStateObj = $null
    if (Test-Path $StateFile) {
        try {
            $PrevStateObj = Get-Content -Path $StateFile -Raw -Encoding UTF8 | ConvertFrom-Json
        } catch {}
    }

    if (-not $AgyExe) {
        Write-Log "ERROR: Antigravity CLI ('agy') is not installed. Run: irm https://antigravity.google/cli/install.ps1 | iex"
        Update-LocalHealth -Succeeded $false -Reason "agy CLI missing"
        exit 1
    }

    if (-not (Test-Path $PromptFile)) {
        Write-Log "ERROR: Missing prompt file at $PromptFile"
        Update-LocalHealth -Succeeded $false -Reason "local_check_prompt.txt missing"
        exit 1
    }

    Write-Log "Step 2: Capturing live home-IP snapshot of QNB and all 9 stores..."
    $SnapshotScript = Join-Path $RepoRoot "fetch_local_snapshot.ps1"
    if (Test-Path $SnapshotScript) {
        $snapExit = Invoke-Native -FilePath "powershell.exe" -Arguments @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $SnapshotScript) -LogPrefix "snapshot"
        Write-Log "Snapshot capture finished (exit=$snapExit)."
    }

    Write-Log "Step 3: Running fast Antigravity AI verification on snapshot..."
    $ShortPrompt = "Trigger: $TriggerReason. Read state.json and logs/latest_snapshot.txt first, follow local_check_prompt.txt strictly, do NOT take screenshots, and finish within 2 minutes."

    $agyExit = Invoke-Native -FilePath $AgyExe -Arguments @("--model", "gemini-3.8-flash-high", "--dangerously-skip-permissions", "--print-timeout", "5m", "-p", $ShortPrompt) -LogPrefix "agy"
    if ($agyExit -ne 0) {
        Write-Log "ERROR: agy exited with code $agyExit; skipping heartbeat push so GitHub Actions stays active."
        Update-LocalHealth -Succeeded $false -Reason "AI check exited with code $agyExit"
        exit $agyExit
    }

    Write-Log "Step 4: Ensuring fresh laptop heartbeat, V2 change log & daily check-in in state.json..."
    if (Test-Path $StateFile) {
        $StateObj = Get-Content -Path $StateFile -Raw -Encoding UTF8 | ConvertFrom-Json
        $UtcNow = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
        $TodayCairo = (Get-Date).ToUniversalTime().AddHours(2).ToString("yyyy-MM-dd")
        $prevTs = if ($PrevStateObj -and $PrevStateObj.last_run_timestamp) { [string]$PrevStateObj.last_run_timestamp } else { $null }
        $rawChanges = @(Get-StateChanges -Prev $PrevStateObj -Curr $StateObj -TodayCairo $TodayCairo | Where-Object { $_ -and ([string]$_).Trim().Length -gt 0 })
        $changesList = New-Object System.Collections.Generic.List[string]
        foreach ($chItem in $rawChanges) { $changesList.Add([string]$chItem) }
        $hasChanges = ($changesList.Count -gt 0)

        $StateObj | Add-Member -NotePropertyName "previous_check_timestamp" -NotePropertyValue $prevTs -Force
        $StateObj | Add-Member -NotePropertyName "last_changes" -NotePropertyValue $changesList -Force
        $StateObj | Add-Member -NotePropertyName "has_changes_from_previous" -NotePropertyValue $hasChanges -Force
        $StateObj | Add-Member -NotePropertyName "last_laptop_heartbeat" -NotePropertyValue $UtcNow -Force
        $StateObj | Add-Member -NotePropertyName "last_run_source" -NotePropertyValue "laptop" -Force
        $StateObj | Add-Member -NotePropertyName "last_run_timestamp" -NotePropertyValue $UtcNow -Force
        $null = Send-DailyCheckInIfDue -StateObj $StateObj
        $jsonOut = ($StateObj | ConvertTo-Json -Depth 10) + "`n"
        [System.IO.File]::WriteAllText($StateFile, $jsonOut, (New-Object System.Text.UTF8Encoding($false)))
    }

    $null = Invoke-Native -FilePath $GitExe -Arguments @("add", "state.json") -LogPrefix "git add"
    $diffExit = Invoke-Native -FilePath $GitExe -Arguments @("diff", "--cached", "--quiet") -LogPrefix "git diff"
    if ($diffExit -ne 0) {
        $null = Invoke-Native -FilePath $GitExe -Arguments @("commit", "-m", "heartbeat: laptop check ($TriggerReason)") -LogPrefix "git commit"
        $pushExit = Invoke-Native -FilePath $GitExe -Arguments @("push", "origin", "main") -LogPrefix "git push"
        if ($pushExit -ne 0) {
            Write-Log "Push rejected; pulling with rebase and retrying once..."
            $null = Invoke-Native -FilePath $GitExe -Arguments @("pull", "--rebase", "--autostash", "origin", "main") -LogPrefix "git pull retry"
            $pushRetryExit = Invoke-Native -FilePath $GitExe -Arguments @("push", "origin", "main") -LogPrefix "git push retry"
            if ($pushRetryExit -ne 0) {
                Write-Log "ERROR: git push failed after retry."
                Update-LocalHealth -Succeeded $false -Reason "git push failed"
                exit $pushRetryExit
            }
        }
        Write-Log "Heartbeat pushed to GitHub; cloud fallback paused for 70 minutes."
    } else {
        Write-Log "No state.json changes to push."
    }

    Update-LocalHealth -Succeeded $true
} finally {
    Pop-Location
}
