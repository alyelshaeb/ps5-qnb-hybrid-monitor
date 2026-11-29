[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$RepoRoot = $PSScriptRoot
$LogDir = Join-Path $RepoRoot "logs"
$LogFile = Join-Path $LogDir "telegram_bot.log"
$OffsetFile = Join-Path $LogDir "telegram_offset.txt"
$EnvFile = Join-Path $RepoRoot ".env"
$StateFile = Join-Path $RepoRoot "state.json"
$CheckScript = Join-Path $RepoRoot "run_local_check.ps1"

if (-not (Test-Path $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
}

$GitExe = @(
    (Get-Command git -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -ErrorAction SilentlyContinue),
    "$env:LOCALAPPDATA\Programs\MinGit\cmd\git.exe",
    "C:\Program Files\Git\cmd\git.exe"
) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1

function Write-BotLog {
    param([string]$Message)
    $ts = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    Add-Content -Path $LogFile -Value "[$ts] $Message" -Encoding UTF8
}

if (-not (Test-Path $EnvFile)) {
    Write-BotLog "ERROR: .env missing at $EnvFile"
    exit 1
}

$envMap = @{}
Get-Content $EnvFile -Encoding UTF8 | ForEach-Object {
    if ($_ -match '^([^=]+)=(.*)$') {
        $envMap[$matches[1].Trim()] = $matches[2].Trim()
    }
}
$BotToken = $envMap["TELEGRAM_BOT_TOKEN"]
$AllowedChatId = $envMap["TELEGRAM_CHAT_ID"]

if (-not $BotToken -or -not $AllowedChatId) {
    Write-BotLog "ERROR: TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID missing in .env"
    exit 1
}

function Send-Reply {
    param([string]$Text)
    $body = @{
        chat_id                  = $AllowedChatId
        text                     = $Text
        parse_mode               = "HTML"
        disable_web_page_preview = $true
    } | ConvertTo-Json -Compress
    try {
        $null = Invoke-RestMethod -Uri "https://api.telegram.org/bot$BotToken/sendMessage" -Method Post -ContentType "application/json" -Body $body -TimeoutSec 15
    } catch {
        Write-BotLog "WARNING: Failed to send Telegram reply: $_"
    }
}

function Format-StateSummary {
    param([string]$Heading = "Latest PS5 & QNB Status")
    if ($GitExe) {
        $prevPref = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        try {
            $null = & $GitExe -C $RepoRoot pull --rebase --autostash origin main 2>&1
        } catch {} finally {
            $ErrorActionPreference = $prevPref
        }
    }
    if (-not (Test-Path $StateFile)) {
        return "<b>$Heading</b>`nStatus file not found yet."
    }

    $state = Get-Content -Path $StateFile -Raw -Encoding UTF8 | ConvertFrom-Json
    $lastTimeText = "Unknown"
    if ($state.last_run_timestamp) {
        try {
            $dtUtc = [datetime]::Parse($state.last_run_timestamp).ToUniversalTime()
            $dtCairo = $dtUtc.AddHours(2)
            $lastTimeText = $dtCairo.ToString("MMM dd, h:mm tt") + " Cairo"
        } catch {}
    }
    $sourceText = if ($state.last_run_source -eq "laptop") { "Laptop" } else { "Online Backup" }

    $decCount = 0
    if ($state.seen_offers -and $state.seen_offers.qnb_dec_2026_18_24m) {
        $decCount = @($state.seen_offers.qnb_dec_2026_18_24m).Count
    }
    $offerLine = if ($decCount -gt 0) {
        ($state.seen_offers.qnb_dec_2026_18_24m -join ", ")
    } else {
        "None yet (waiting for QNB December 18/24M update)"
    }

    $storeNames = [ordered]@{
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

    $lines = New-Object System.Collections.Generic.List[string]
    $lines.Add("<b>$Heading</b>")
    $lines.Add("<b>Last Checked:</b> $lastTimeText ($sourceText)")
    $lines.Add("<b>QNB Dec 18/24M Offers:</b> $offerLine")
    $lines.Add("")
    $lines.Add("<b>Store Stock &amp; Prices (1TB Disc):</b>")

    foreach ($k in $storeNames.Keys) {
        $label = $storeNames[$k]
        $entry = $state.seen_stock.$k
        if ($entry) {
            $stockStr = if ($entry.in_stock -eq $true) { "IN STOCK" } else { "Out of stock" }
            $priceStr = if ($entry.price_egp) { " — " + ([double]$entry.price_egp).ToString("N0") + " EGP" } else { "" }
            $lines.Add("- ${label}: ${stockStr}${priceStr}")
        } else {
            $lines.Add("- ${label}: Not checked yet")
        }
    }
    return ($lines -join "`n")
}

[long]$offset = 0
if (Test-Path $OffsetFile) {
    $rawOffset = (Get-Content -Path $OffsetFile -Raw -Encoding UTF8).Trim()
    if ($rawOffset -match '^\d+$') {
        $offset = [long]$rawOffset
    }
}

Write-BotLog "Telegram bot listener started (offset=$offset)."

while ($true) {
    try {
        $url = "https://api.telegram.org/bot$BotToken/getUpdates?timeout=25&offset=$offset"
        $resp = Invoke-RestMethod -Uri $url -Method Get -TimeoutSec 35
        if ($resp.ok -eq $true -and $resp.result) {
            foreach ($upd in $resp.result) {
                $uid = [long]$upd.update_id
                if ($uid -ge $offset) {
                    $offset = $uid + 1
                    Set-Content -Path $OffsetFile -Value $offset -Encoding UTF8
                }
                $msg = $upd.message
                if (-not $msg) { continue }
                if ([string]$msg.chat.id -ne $AllowedChatId) { continue }

                $cmd = ([string]$msg.text).Trim().ToLower()
                Write-BotLog "Received command: $cmd"

                if ($cmd -in @("status", "/status")) {
                    Send-Reply (Format-StateSummary -Heading "Current PS5 & QNB Status")
                } elseif ($cmd -in @("check", "/check")) {
                    Send-Reply "Got it! Running a fresh check of all 9 stores and QNB Egypt right now—I'll message you back as soon as it finishes."
                    $prevPref = $ErrorActionPreference
                    $ErrorActionPreference = "Continue"
                    try {
                        & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $CheckScript -TriggerReason Manual | Out-Null
                        $checkExit = $LASTEXITCODE
                    } finally {
                        $ErrorActionPreference = $prevPref
                    }
                    if ($checkExit -eq 0) {
                        Send-Reply (Format-StateSummary -Heading "Fresh Check Complete")
                    } else {
                        Send-Reply "The on-demand check ran into a hiccup (code $checkExit). Here is the most recent saved status:`n`n" + (Format-StateSummary -Heading "Saved Status")
                    }
                } elseif ($cmd -in @("help", "/help", "/start")) {
                    Send-Reply "<b>PS5 &amp; QNB Watcher Commands</b>`n- Send <b>status</b> for the latest prices and stock across all 9 stores.`n- Send <b>check</b> to run a fresh live check right now.`n- Send <b>help</b> to see this menu."
                }
            }
        }
    } catch {
        Write-BotLog "Polling error (retrying in 5s): $_"
        Start-Sleep -Seconds 5
    }
}
