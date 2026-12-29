[CmdletBinding()]
param(
    [ValidateSet("Hourly", "OnUnlock", "Manual")]
    [string]$TriggerReason = "Manual"
)

$ErrorActionPreference = "Stop"
$SearcherDir = $PSScriptRoot
$RepoRoot = Split-Path -Parent $SearcherDir
$JarvisDir = Join-Path $RepoRoot "Jarvis_System"
$powerCheckScript = Join-Path $JarvisDir "check_power_state.ps1"
if ((Test-Path $powerCheckScript) -and ((& $powerCheckScript | Select-Object -Last 1) -eq "OFF")) { exit 0 }
$LogDir = Join-Path $RepoRoot "logs"
$LogFile = Join-Path $LogDir "local_check.log"
$Phase1Script = Join-Path $SearcherDir "run_local_phase1.ps1"
$Phase2Script = Join-Path $SearcherDir "run_local_phase2.ps1"
$Phase1DraftFile = Join-Path $LogDir "phase1_draft.json"
$Phase2AuditFile = Join-Path $LogDir "phase2_audit.json"
$LockFile = Join-Path $LogDir "local_check.lock"
$RunMarkerFile = Join-Path $LogDir "run_marker.json"
$InterruptAuditFile = Join-Path $LogDir "interrupt_audit.log"
$StateFile = Join-Path $RepoRoot "state.json"
$EnvFile = Join-Path $RepoRoot ".env"
$HealthFile = Join-Path $LogDir "health.json"
$ConfigFile = Join-Path $SearcherDir "monitor_config.json"

$EnableNbe = $false
if (Test-Path $ConfigFile) {
    try {
        $cfgObj = Get-Content -Path $ConfigFile -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($cfgObj -and $cfgObj.PSObject.Properties["enable_nbe_monitoring"]) {
            $EnableNbe = [bool]$cfgObj.enable_nbe_monitoring
        }
    } catch {}
}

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

if (-not ("Ps5InterruptLogger" -as [type])) {
    try {
        Add-Type -TypeDefinition @"
using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;

public static class Ps5InterruptLogger {
    public delegate bool HandlerRoutine(int ctrlType);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool SetConsoleCtrlHandler(HandlerRoutine handler, bool add);

    private static HandlerRoutine _handler;
    private static bool _registered = false;
    private static string _auditPath = "";
    private static string _logPath = "";
    private static string _trigger = "Manual";
    private static int _pid = 0;
    private static string _currentStep = "Starting";
    private static volatile bool _cleanExit = false;

    public static void Init(string auditPath, string logPath, string trigger, int pid) {
        _auditPath = auditPath ?? "";
        _logPath = logPath ?? "";
        _trigger = trigger ?? "Manual";
        _pid = pid;
        _cleanExit = false;
        if (!_registered) {
            _handler = new HandlerRoutine(OnCtrlEvent);
            SetConsoleCtrlHandler(_handler, true);
            _registered = true;
        }
    }

    public static void SetStep(string step) {
        if (!string.IsNullOrEmpty(step)) {
            _currentStep = step;
        }
    }

    public static void MarkCleanExit() {
        _cleanExit = true;
    }

    private static string SignalName(int code) {
        switch (code) {
            case 0: return "CTRL_C_EVENT";
            case 1: return "CTRL_BREAK_EVENT";
            case 2: return "CTRL_CLOSE_EVENT";
            case 5: return "CTRL_LOGOFF_EVENT";
            case 6: return "CTRL_SHUTDOWN_EVENT";
            default: return string.Format("CTRL_EVENT_{0}", code);
        }
    }

    private static void WriteLineBoth(string msg) {
        try {
            if (!string.IsNullOrEmpty(_auditPath)) {
                File.AppendAllText(_auditPath, msg + Environment.NewLine, Encoding.UTF8);
            }
        } catch {}
        try {
            if (!string.IsNullOrEmpty(_logPath)) {
                File.AppendAllText(_logPath, msg + Environment.NewLine, Encoding.UTF8);
            }
        } catch {}
    }

    private static bool OnCtrlEvent(int ctrlType) {
        string ts = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss");
        string sig = SignalName(ctrlType);
        string msg = string.Format("[{0}] [{1}] INTERRUPT_SIGNAL: {2} (code={3}) pid={4} step='{5}'", ts, _trigger, sig, ctrlType, _pid, _currentStep);
        WriteLineBoth(msg);
        return false;
    }

    public static void LogEngineExit(string source) {
        if (_cleanExit) {
            return;
        }
        string ts = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss");
        string msg = string.Format("[{0}] [{1}] ENGINE_EXIT: source={2} pid={3} step='{4}' (incomplete)", ts, _trigger, source, _pid, _currentStep);
        WriteLineBoth(msg);
    }
}
"@ -ErrorAction Stop
    } catch {
        Write-Log "WARNING: Could not register native signal logger: $_"
    }
}

function Update-RunMarkerStep {
    param([string]$StepName)
    if ("Ps5InterruptLogger" -as [type]) {
        try { [Ps5InterruptLogger]::SetStep($StepName) } catch {}
    }
    try {
        $startedLocal = if ($script:RunStartedLocal) { $script:RunStartedLocal } else { (Get-Date).ToString("yyyy-MM-dd HH:mm:ss") }
        $startedUtc = if ($script:RunStartedUtc) { $script:RunStartedUtc } else { (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ") }
        $markerJson = @{
            pid           = $PID
            trigger       = $TriggerReason
            started_local = $startedLocal
            started_utc   = $startedUtc
            updated_local = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
            last_step     = $StepName
        } | ConvertTo-Json -Compress
        [System.IO.File]::WriteAllText($RunMarkerFile, $markerJson, (New-Object System.Text.UTF8Encoding($false)))
    } catch {}
}

function Record-PreviousInterruption {
    param(
        [string]$PrevPid = "",
        [datetime]$LockWriteTime = [datetime]::MinValue
    )
    $prevMarker = $null
    if (Test-Path $RunMarkerFile) {
        try {
            $prevMarker = Get-Content -Path $RunMarkerFile -Raw -Encoding UTF8 | ConvertFrom-Json
        } catch {}
    }
    if (-not $prevMarker -and -not $PrevPid) {
        return
    }

    $pPid = if ($prevMarker -and $prevMarker.pid) { [string]$prevMarker.pid } elseif ($PrevPid) { $PrevPid } else { "unknown" }
    $pTrig = if ($prevMarker -and $prevMarker.trigger) { [string]$prevMarker.trigger } else { "unknown" }
    $pStart = if ($prevMarker -and $prevMarker.started_local) { [string]$prevMarker.started_local } elseif ($LockWriteTime -ne [datetime]::MinValue) { $LockWriteTime.ToString("yyyy-MM-dd HH:mm:ss") } else { "unknown" }
    $pUpd = if ($prevMarker -and $prevMarker.updated_local) { [string]$prevMarker.updated_local } elseif ($LockWriteTime -ne [datetime]::MinValue) { $LockWriteTime.ToString("yyyy-MM-dd HH:mm:ss") } else { "unknown" }
    $pStep = if ($prevMarker -and $prevMarker.last_step) { [string]$prevMarker.last_step } else { "before run_marker tracking (likely during check)" }

    $refTime = Get-Date
    try {
        if ($pStart -and $pStart -ne "unknown") {
            $refTime = [datetime]::ParseExact($pStart, "yyyy-MM-dd HH:mm:ss", [System.Globalization.CultureInfo]::InvariantCulture)
        } elseif ($LockWriteTime -ne [datetime]::MinValue) {
            $refTime = $LockWriteTime
        }
    } catch {}

    $taskInfoLines = New-Object System.Collections.Generic.List[string]
    foreach ($tn in @("PS5_Monitor_Hourly", "PS5_Monitor_OnUnlock")) {
        try {
            $ti = Get-ScheduledTaskInfo -TaskName $tn -ErrorAction Stop
            $resDec = [uint32]$ti.LastTaskResult
            $resHex = ("0x{0:X8}" -f $resDec)
            $hint = switch ($resHex) {
                "0xC000013A" { " (external close / Ctrl+C / logon-session interrupt)" }
                "0x0000010B" { " (invalid working directory)" }
                "0x40010004" { " (task terminated by user or system)" }
                default { "" }
            }
            $taskInfoLines.Add("  $tn last=$($ti.LastRunTime.ToString('yyyy-MM-dd HH:mm:ss')) result=$resDec ($resHex)$hint")
        } catch {}
    }

    $winEventLines = New-Object System.Collections.Generic.List[string]
    $winStart = $refTime.AddMinutes(-5)
    $winEnd = $refTime.AddMinutes(30)
    try {
        $sysEvents = Get-WinEvent -FilterHashtable @{
            LogName   = 'System'
            StartTime = $winStart
            EndTime   = $winEnd
        } -ErrorAction Stop | Where-Object {
            $_.ProviderName -match 'Power-Troubleshooter|Kernel-Power|User32|EventLog'
        } | Select-Object -First 6
        foreach ($ev in $sysEvents) {
            $firstLine = (($ev.Message -split "`r?`n")[0]).Trim()
            if ($firstLine.Length -gt 140) { $firstLine = $firstLine.Substring(0, 140) + "..." }
            $winEventLines.Add("  [System] $($ev.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss')) $($ev.ProviderName) #$($ev.Id): $firstLine")
        }
    } catch {}
    try {
        $tsEvents = Get-WinEvent -FilterHashtable @{
            LogName   = 'Microsoft-Windows-TaskScheduler/Operational'
            StartTime = $winStart
            EndTime   = $winEnd
        } -ErrorAction Stop | Where-Object {
            $_.Message -match 'PS5_Monitor'
        } | Select-Object -First 8
        foreach ($ev in $tsEvents) {
            $firstLine = (($ev.Message -split "`r?`n")[0]).Trim()
            if ($firstLine.Length -gt 140) { $firstLine = $firstLine.Substring(0, 140) + "..." }
            $winEventLines.Add("  [TaskScheduler] $($ev.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss')) #$($ev.Id): $firstLine")
        }
    } catch {}

    $nowTs = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    $block = New-Object System.Collections.Generic.List[string]
    $block.Add("================================================================================")
    $block.Add("[$nowTs] PREVIOUS RUN INTERRUPTED POST-MORTEM")
    $block.Add("  Previous PID=$pPid Trigger=$pTrig Started=$pStart LastUpdate=$pUpd")
    $block.Add("  Last Recorded Step: $pStep")
    if ($taskInfoLines.Count -gt 0) {
        $block.Add("  Scheduled Task Status:")
        foreach ($tl in $taskInfoLines) { $block.Add($tl) }
    }
    if ($winEventLines.Count -gt 0) {
        $block.Add("  Windows Events Around Run Window ($($winStart.ToString('HH:mm'))-$($winEnd.ToString('HH:mm'))):")
        foreach ($wl in $winEventLines) { $block.Add($wl) }
    } else {
        $block.Add("  Windows Events Around Run Window: none matching power/scheduler events found")
    }
    try {
        [System.IO.File]::AppendAllLines($InterruptAuditFile, $block, (New-Object System.Text.UTF8Encoding($false)))
    } catch {}

    $summaryTask = if ($taskInfoLines.Count -gt 0) { ($taskInfoLines[0]).Trim() } else { "task info unavailable" }
    Write-Log "PREVIOUS RUN INTERRUPTED: pid=$pPid trigger=$pTrig started='$pStart' step='$pStep' | $summaryTask (details in logs/interrupt_audit.log)"
}

function Invoke-Native {
    param(
        [string]$FilePath,
        [string[]]$Arguments,
        [string]$LogPrefix,
        [switch]$Stream
    )
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = $FilePath
        $quotedArgs = @(
            foreach ($arg in @($Arguments)) {
                $s = [string]$arg
                if ($s.Length -eq 0) {
                    '""'
                } elseif ($s -match '[\s"]') {
                    '"' + ($s -replace '(\\*)"', '$1$1\"' -replace '(\\+)$', '$1$1') + '"'
                } else {
                    $s
                }
            }
        )
        $psi.Arguments = ($quotedArgs -join " ")
        $psi.UseShellExecute = $false
        $psi.CreateNoWindow = $true
        $psi.WindowStyle = [System.Diagnostics.ProcessWindowStyle]::Hidden
        $psi.RedirectStandardOutput = $true
        $psi.RedirectStandardError = $true
        $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
        $psi.StandardErrorEncoding = [System.Text.Encoding]::UTF8

        $proc = New-Object System.Diagnostics.Process
        $proc.StartInfo = $psi
        [void]$proc.Start()

        $stderrTask = $proc.StandardError.ReadToEndAsync()
        while (-not $proc.StandardOutput.EndOfStream) {
            $line = $proc.StandardOutput.ReadLine()
            if ($null -ne $line -and $line.Trim().Length -gt 0) {
                Write-Log "${LogPrefix}: $line"
            }
        }
        $proc.WaitForExit()
        $stderrText = $stderrTask.GetAwaiter().GetResult()
        if ($stderrText) {
            foreach ($errLine in ($stderrText -split "`r?`n")) {
                if ($errLine -and $errLine.Trim().Length -gt 0) {
                    Write-Log "${LogPrefix}: $errLine"
                }
            }
        }
        return [int]$proc.ExitCode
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
    } | ConvertTo-Json -Depth 6 -Compress
    try {
        $utf8Bytes = [System.Text.Encoding]::UTF8.GetBytes($body)
        $resp = Invoke-RestMethod -Uri "https://api.telegram.org/bot$($creds.Token)/sendMessage" -Method Post -ContentType "application/json; charset=utf-8" -Body $utf8Bytes -TimeoutSec 15
        return ($resp.ok -eq $true)
    } catch {
        Write-Log "WARNING: Failed to send Telegram message: $_"
        return $false
    }
}

function Send-UpdateDirect {
    param([string]$MessageHtml)
    $pyExe = Join-Path $RepoRoot ".venv\Scripts\python.exe"
    $monPy = Join-Path $SearcherDir "monitor.py"
    if ((Test-Path $pyExe) -and (Test-Path $monPy)) {
        $prevOutEnc = $OutputEncoding
        try {
            $OutputEncoding = New-Object System.Text.UTF8Encoding($false)
            $MessageHtml | & $pyExe -u $monPy --send-update 2>&1 | Out-Null
            if ($LASTEXITCODE -eq 0) {
                return $true
            }
        } catch {
            Write-Log "WARNING: WhatsApp update helper failed, falling back to Telegram: $_"
        } finally {
            $OutputEncoding = $prevOutEnc
        }
    }
    return (Send-TelegramDirect $MessageHtml)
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
            $null = Send-UpdateDirect "<b>PS5 Watcher Health Alert</b>`nYour laptop check ran into an issue $failures times in a row ($Reason). The online backup will still cover for you when needed."
        }
    }
    @{
        consecutive_local_failures = $failures
        last_updated_utc           = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    } | ConvertTo-Json | ForEach-Object { [System.IO.File]::WriteAllText($HealthFile, $_, (New-Object System.Text.UTF8Encoding($false))) }
}

function Escape-HtmlText {
    param([string]$Value)
    if ($null -eq $Value) { return "" }
    return ($Value.Replace("&", "&amp;").Replace("<", "&lt;").Replace(">", "&gt;").Replace('"', "&quot;"))
}

function Format-CairoTsLabel {
    param(
        [string]$IsoUtc,
        [bool]$IncludeCairoWord = $false
    )
    if (-not $IsoUtc) { return "Unknown" }
    try {
        $dtCairo = [datetime]::Parse($IsoUtc, [System.Globalization.CultureInfo]::InvariantCulture, [System.Globalization.DateTimeStyles]::AdjustToUniversal).AddHours(2)
        $suffix = if ($IncludeCairoWord) { " Cairo" } else { "" }
        $hour12 = if ($dtCairo.Hour % 12 -eq 0) { 12 } else { $dtCairo.Hour % 12 }
        $ampm = if ($dtCairo.Hour -ge 12) { "PM" } else { "AM" }
        return ($dtCairo.ToString("MMM", [System.Globalization.CultureInfo]::InvariantCulture) + " " + $dtCairo.Day + ", " + $hour12 + ":" + $dtCairo.ToString("mm") + " " + $ampm + $suffix)
    } catch {
        return "Unknown"
    }
}

function Format-V2FullStatusHtml {
    param(
        [object]$StateObj,
        [string]$TodayCairo
    )
    $defaultUrls = @{
        "btech"          = "https://btech.com/en/p/sony-playstation-5-slim-1tb-ssd-with-dualsense-wireless-controller-white"
        "amazon_eg"      = "https://www.amazon.eg/-/en/Sony-PlayStation-SLIM-Disc-Model/dp/B0CKYM15RJ"
        "noon_eg"        = "https://www.noon.com/egypt-en/playstation-5-slim-console-international-version-disc-version-with-controller-new-model-2023/N70022609V/p/?o=fe603ba873644aab"
        "dubai_phone"    = "https://www.dubaiphone.net/en/shop/sony-playstation-5-slim-standard-edition-1tb-with-wireless-controller-(ibs)"
        "vodafone_egypt" = "https://eshop.vodafone.com.eg/en/prod/play-station-5-slim-edition-console-1-years-official-warranty"
        "2b_egypt"       = "https://2b.com.eg/en/sony-playstation-5-standard-slim.html"
        "dream_2000"     = "https://dream2000.com/en/products/sony-playstation-5-slim-edition-console-1tb-hard-disk-cd-version"
        "raya"           = "https://www.rayashop.com/en/game-consoles"
        "cairo_sales"    = "https://cairosales.com/en/find?search_query=PlayStation+5&orderby=quantity&orderway=desc"
        "games2egypt"    = "https://www.games2egypt.com/Product/35796/sony-playstation-5-slim-console-disc-edition-1tb-1y-warranty"
        "games_world_eg" = "https://www.gamesworldegypt.com/devices-accessories/ps/playstation-console/sony-playstation-5-slim-console-(disc-edition)-1tb-ibs-1y-warranty"
        "elghazawy"      = "https://elghazawy.com/en/product/38074270287171/Sony+Playstation+5+PS5+Slim+%2C+1TB+SSD+Storage+%2C+4K+120Hz+TVs+%2C+8K+TVs+%2C+%28+International+Warranty%29+%2C+White+%2C+CFI-2000+A01"
        "raneen"         = "https://www.raneen.com/en/sony-playstation-5-slim-disc-edition-console-with-controller-1tb-ssd-uae-version-cfi-2000-white"
        "miami_center"   = "https://miamicenters.com/product-category/gameconsoles/playstation/"
        "carrefour_eg"   = "https://www.carrefouregypt.com/mafegy/en/v4/search?keyword=playstation%205%20slim"
        "el_hoda_tel"    = "https://elhodatell.com/product/sony-playstation-5-cd-edition-%d8%af%d9%88%d9%84%d9%8a/"
        "rizkalla"       = "https://riz.shop/en/search?q=playstation+5"
        "sharaf_dg"      = "https://egypt.sharafdg.com/product/sony-playstation-5-slim-console-blu-ray-edition-1tp-white/"
        "al_sheikh"      = "https://alsheikhstores.com/products/sony-playstation-5-storage-1tb-with-cd-slim-standard-edition"
        "elaraby"        = "https://www.elarabygroup.com/en/sony-playstation-ps5tm-slim-edition-white-color-cfi-2016"
        "cairo_cart"     = "https://cairocart.com/en/catalogsearch/result/?q=playstation+5"
        "ehab_center"    = "https://ehabcenter.com/ar/product/%D8%B3%D9%88%D9%86%D9%8A-%D8%A8%D9%84%D8%A7%D9%8A%D8%B3%D8%AA%D9%8A%D8%B4%D9%86-5-%D8%A5%D8%B5%D8%AF%D8%A7%D8%B1-%D8%B3%D9%84%D9%8A%D9%85-%D9%85%D8%B9-%D8%B6%D9%85%D8%A7%D9%86-12-%D8%B4%D9%87%D8%B1-i/"
        "shamy_stores"   = "https://shamystores.com/products/ps5-slim-digital-825gb"
        "taha_game_shop" = "https://tahagame.com/product/playstation-5-slim-console-digital-edition-825gb-3-months-warranty/"
        "xprs"           = "https://myxprs.com/products/sony-playstation-5-slim-digital-edition-1year-warranty"
        "kimo_store"     = "https://kimostore.net/products/sony-playstation-5-console-cfi-2116-slim-edition-1tb-ssd-6-months"
    }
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
        "games2egypt"    = "Games2Egypt"
        "games_world_eg" = "Games World Egypt"
        "elghazawy"      = "Elghazawy"
        "raneen"         = "Raneen"
        "miami_center"   = "Miami Center"
        "carrefour_eg"   = "Carrefour Egypt"
        "el_hoda_tel"    = "El-Hoda Tel"
        "rizkalla"       = "Rizkalla"
        "sharaf_dg"      = "Sharaf DG Egypt"
        "al_sheikh"      = "Al Sheikh Stores"
        "elaraby"        = "El Araby Group"
        "cairo_cart"     = "Cairo Cart"
        "ehab_center"    = "Ehab Center"
        "shamy_stores"   = "Shamy Stores"
        "taha_game_shop" = "Taha Game Shop"
        "xprs"           = "XPRS"
        "kimo_store"     = "Kimo Store"
    }
    $qnbOrder = [ordered]@{
        "dubai_phone"      = "Dubai Phone"
        "vodafone_egypt"   = "Vodafone Egypt"
        "2b_egypt"         = "2B Egypt"
        "dream_2000"       = "Dream 2000"
        "btech"            = "B.TECH"
        "amazon_eg"        = "Amazon Egypt"
        "noon_eg"          = "Noon Egypt"
        "raya"             = "Raya Shop"
        "cairo_sales"      = "Cairo Sales"
        "games2egypt"      = "Games2Egypt"
        "games_world_eg"   = "Games World Egypt"
        "elghazawy"        = "Elghazawy"
        "switch_plus"      = "Switch Plus"
        "raneen"           = "Raneen"
        "miami_center"     = "Miami Center"
        "carrefour_eg"     = "Carrefour Egypt"
        "abdelaziz_stores" = "Abdelaziz Stores"
        "mobilaty"         = "Mobilaty"
        "el_hoda_tel"      = "El-Hoda Tel"
        "rizkalla"         = "Rizkalla"
        "sharaf_dg"        = "Sharaf DG Egypt"
        "al_sheikh"        = "Al Sheikh Stores"
        "elaraby"          = "El Araby Group"
        "cairo_cart"       = "Cairo Cart"
        "ehab_center"      = "Ehab Center"
        "shamy_stores"     = "Shamy Stores"
        "taha_game_shop"   = "Taha Game Shop"
        "xprs"             = "XPRS"
        "kimo_store"       = "Kimo Store"
    }

    $nbeOn = $EnableNbe -or ($StateObj -and $StateObj.PSObject.Properties["nbe_enabled"] -and $StateObj.nbe_enabled -eq $true)
    $qnbOn = if ($StateObj -and $null -ne $StateObj.PSObject.Properties["qnb_enabled"]) { [bool]$StateObj.qnb_enabled } else { $true }
    $qualMap = if ($qnbOn) { Get-ActiveQnbMap -StateObj $StateObj -TodayCairo $TodayCairo } else { [ordered]@{} }
    $nbeQualMap = if ($nbeOn) { Get-ActiveNbeMap -StateObj $StateObj -TodayCairo $TodayCairo } else { [ordered]@{} }
    $nqMap = [ordered]@{}
    if ($qnbOn -and $StateObj -and $StateObj.seen_offers -and $StateObj.seen_offers.qnb_dec_2026_non_qualifying) {
        foreach ($raw in @($StateObj.seen_offers.qnb_dec_2026_non_qualifying)) {
            $parts = ([string]$raw).Split(":")
            if ($parts.Count -lt 3) { continue }
            $k = $parts[0].Trim(); $exp = $parts[1].Trim(); $tens = $parts[2].Trim()
            if ($exp -ne "unknown" -and $exp -lt $TodayCairo) { continue }
            $nqMap[$k] = @{ Expiry = $exp; Tenures = $tens }
        }
    }
    $nbeNqMap = [ordered]@{}
    if ($nbeOn -and $StateObj -and $StateObj.seen_offers -and $StateObj.seen_offers.PSObject.Properties["nbe_dec_2026_non_qualifying"] -and $StateObj.seen_offers.nbe_dec_2026_non_qualifying) {
        foreach ($raw in @($StateObj.seen_offers.nbe_dec_2026_non_qualifying)) {
            $parts = ([string]$raw).Split(":")
            if ($parts.Count -lt 3) { continue }
            $k = $parts[0].Trim(); $exp = $parts[1].Trim(); $tens = $parts[2].Trim()
            if ($exp -ne "unknown" -and $exp -lt $TodayCairo) { continue }
            $nbeNqMap[$k] = @{ Expiry = $exp; Tenures = $tens }
        }
    }

    $lastTimeText = Format-CairoTsLabel -IsoUtc ([string]$StateObj.last_run_timestamp) -IncludeCairoWord $false
    $sourceText = if ($StateObj.last_run_source -eq "laptop") { "Laptop" } else { "Online Backup" }

    $lines = New-Object System.Collections.Generic.List[string]
    if ($nbeOn -and -not $qnbOn) {
        $lines.Add("<b>Current PS5 &amp; NBE Status (Alexandria)</b>")
    } elseif ($nbeOn) {
        $lines.Add("<b>Current PS5 &amp; Bank Status (NBE + QNB)</b>")
    } else {
        $lines.Add("<b>Current PS5 &amp; QNB Status</b>")
    }
    $lines.Add("<b>Last Checked:</b> $(Escape-HtmlText $lastTimeText) ($(Escape-HtmlText $sourceText))")

    if ($nbeOn) {
        $lines.Add("")
        $lines.Add("<b>Active NBE 12/18/24M Offers Today:</b>")
        $nbeActiveCount = 0
        foreach ($k in $qnbOrder.Keys) {
            if (-not $nbeQualMap.Contains($k)) { continue }
            $nbeActiveCount += 1
            $no = $nbeQualMap[$k]
            $tStr = ($no.Tenures -split ",") -join "/"
            $expStr = Format-OfferExpiryShort $no.Expiry
            $untilPart = if ($expStr -eq "Active") { "active" } else { "until $expStr" }
            $lines.Add("$(Escape-HtmlText $qnbOrder[$k]) (${tStr}M $(Escape-HtmlText $untilPart))")
        }
        if ($nbeActiveCount -eq 0) { $lines.Add("None today") }
    }

    if ($qnbOn) {
        $lines.Add("")
        $lines.Add("<b>Active QNB 18/24M Offers Today:</b>")

        $activeCount = 0
        foreach ($k in $qnbOrder.Keys) {
            if (-not $qualMap.Contains($k)) { continue }
            $activeCount += 1
            $o = $qualMap[$k]
            $tStr = ($o.Tenures -split ",") -join "/"
            $expStr = Format-OfferExpiryShort $o.Expiry
            $untilPart = if ($expStr -eq "Active") { "active" } else { "until $expStr" }
            $lines.Add("$(Escape-HtmlText $qnbOrder[$k]) (${tStr}M $(Escape-HtmlText $untilPart))")
        }
        if ($activeCount -eq 0) { $lines.Add("None today") }
    }

    $lines.Add("")
    $lines.Add("<b>Hourly Check:</b>")

    $edLabels = @{ "slim_disc_1tb" = "Slim Disc 1TB"; "slim_digital_825gb" = "Slim Digital 825GB" }
    $matches = New-Object System.Collections.Generic.List[string]
    foreach ($k in $storeOrder.Keys) {
        $label = $storeOrder[$k]
        $entry = if ($StateObj.seen_stock) { $StateObj.seen_stock.$k } else { $null }
        $inStock = if ($entry) { [bool]$entry.in_stock } else { $false }
        $price = if ($entry -and $null -ne $entry.price_egp) { [double]$entry.price_egp } else { $null }
        $edKey = if ($entry -and $entry.PSObject.Properties["edition"]) { [string]$entry.edition } else { "" }
        $edBadge = if ($inStock -and $edKey -and $edLabels.ContainsKey($edKey)) { " [" + $edLabels[$edKey] + "]" } else { "" }
        $stockStr = if ($entry) { if ($inStock) { "IN STOCK${edBadge}" } else { "Out of stock" } } else { "Not checked yet" }
        $priceStr = if ($null -ne $price) { " — " + $price.ToString("N0", [System.Globalization.CultureInfo]::InvariantCulture) + " EGP" } else { "" }
        $alsoStr = ""
        if ($inStock -and $entry -and $entry.PSObject.Properties["models"] -and $entry.models) {
            $otherList = @()
            foreach ($mk in @("slim_disc_1tb", "slim_digital_825gb")) {
                if ($mk -ne $edKey -and $entry.models.PSObject.Properties[$mk] -and $entry.models.$mk.in_stock -and $null -ne $entry.models.$mk.price_egp) {
                    $op = ([double]$entry.models.$mk.price_egp).ToString("N0", [System.Globalization.CultureInfo]::InvariantCulture)
                    $otherList += ($edLabels[$mk] + ": " + $op + " EGP")
                }
            }
            if ($otherList.Count -gt 0) {
                $alsoStr = " (also " + ($otherList -join ", ") + ")"
            }
        }
        $badgeStr = ""
        if ($inStock -and $null -ne $price -and $price -ge 30000 -and $StateObj.price_history -and $StateObj.price_history.PSObject.Properties[$k]) {
            $todayCairoBadge = ([DateTimeOffset]::UtcNow.AddHours(2)).ToString("yyyy-MM-dd")
            $cutoff30Badge = ([DateTimeOffset]::UtcNow.AddHours(2).AddDays(-30)).ToString("yyyy-MM-dd")
            $priorB = @($StateObj.price_history.$k | Where-Object { $_.date -ge $cutoff30Badge -and $_.date -lt $todayCairoBadge -and $null -ne $_.price_egp } | Sort-Object date)
            if ($priorB.Count -gt 0) {
                $currB = [int][Math]::Round($price)
                $min30B = ($priorB | ForEach-Object { [int]$_.price_egp } | Measure-Object -Minimum).Minimum
                $lastPB = [int]$priorB[-1].price_egp
                if ($currB -lt $min30B) {
                    $dvB = [Math]::Max($lastPB - $currB, $min30B - $currB)
                    $badgeStr = if ($dvB -ge 100) { " — Lowest this month (dropped $($dvB.ToString('N0', [System.Globalization.CultureInfo]::InvariantCulture)) EGP!)" } else { " — Lowest this month!" }
                } elseif (($lastPB - $currB) -ge 500) {
                    $diffB = $lastPB - $currB
                    $badgeStr = " — Dropped $($diffB.ToString('N0', [System.Globalization.CultureInfo]::InvariantCulture)) EGP"
                }
            }
        }
        $storeUrl = if ($entry -and $entry.url) { [string]$entry.url } else { $defaultUrls[$k] }
        $storeHead = if ($inStock -and $storeUrl) { "<a href=`"$(Escape-HtmlText $storeUrl)`">$(Escape-HtmlText $label)</a>" } else { Escape-HtmlText $label }
        $lines.Add("- <b>${storeHead}:</b> ${stockStr}$(Escape-HtmlText $priceStr)$(Escape-HtmlText $alsoStr)$(Escape-HtmlText $badgeStr)")

        $qPart = "QNB: No offer"
        if ($qnbOn -and $qualMap.Contains($k)) {
            $q = $qualMap[$k]
            $tStr = ($q.Tenures -split ",") -join "/"
            $expStr = Format-OfferExpiryShort $q.Expiry
            $qnbNote = if ($expStr -eq "Active") { "${tStr}M active" } else { "${tStr}M active until $expStr" }
            $qPart = "QNB: $qnbNote"
            if ($inStock -and $null -ne $price -and $price -ge 30000) {
                $offered = @($q.Tenures -split "," | ForEach-Object { [int]$_.Trim() })
                foreach ($tenure in @(24, 18)) {
                    if ($offered -contains $tenure -and ($price / $tenure) -lt 3000.0) {
                        $monthly = [Math]::Round($price / $tenure).ToString("N0", [System.Globalization.CultureInfo]::InvariantCulture)
                        $tag = if ($nbeOn) { "QNB, ${tenure}M" } else { "${tenure}M" }
                        $mText = "$(Escape-HtmlText $label)$(Escape-HtmlText $edBadge) — $(Escape-HtmlText $monthly) EGP/mo ($tag)"
                        if ($storeUrl) {
                            $matches.Add("<a href=`"$(Escape-HtmlText $storeUrl)`">$mText</a> ✅")
                        } else {
                            $matches.Add("$mText ✅")
                        }
                        break
                    }
                }
            }
        } elseif ($qnbOn -and $nqMap.Contains($k)) {
            $tStr = ($nqMap[$k].Tenures -split ",") -join "/"
            $qPart = "QNB: ${tStr}M only"
        }

        $nbePartners = @("btech", "dubai_phone", "2b_egypt", "dream_2000", "raya", "cairo_sales", "raneen", "miami_center", "rizkalla", "amazon_eg", "noon_eg", "games_world_eg", "sharaf_dg", "elghazawy", "el_hoda_tel")
        if ($nbeOn) {
            $isPartner = $nbePartners -contains $k
            $nbePart = if (-not $qnbOn) {
                if ($isPartner) { "NBE Partner: No active 0% offer yet" } else { "No NBE store deal (standard card only)" }
            } else {
                "NBE: No offer"
            }
            if ($nbeQualMap.Contains($k)) {
                $nb = $nbeQualMap[$k]
                $tStr = ($nb.Tenures -split ",") -join "/"
                $expStr = Format-OfferExpiryShort $nb.Expiry
                $nbeNote = if ($expStr -eq "Active") { "${tStr}M active" } else { "${tStr}M active until $expStr" }
                $nbePart = if (-not $qnbOn) { "NBE Partner: $nbeNote" } else { "NBE: $nbeNote" }
                if ($inStock -and $null -ne $price -and $price -ge 30000) {
                    $financed = [Math]::Min($price, 50000.0)
                    $cashDown = [Math]::Max(0, [int][Math]::Round($price - $financed))
                    $offered = @($nb.Tenures -split "," | ForEach-Object { [int]$_.Trim() })
                    foreach ($tenure in @(24, 18, 12)) {
                        if ($offered -contains $tenure -and ($financed / $tenure) -lt 3000.0) {
                            $mNum = [Math]::Round($financed / $tenure)
                            $monthly = $mNum.ToString("N0", [System.Globalization.CultureInfo]::InvariantCulture)
                            $eachStr = ([Math]::Round($mNum / 2.0)).ToString("N0", [System.Globalization.CultureInfo]::InvariantCulture)
                            $cashStr = $cashDown.ToString("N0", [System.Globalization.CultureInfo]::InvariantCulture)
                            $cashPart = if ($cashDown -gt 0) { " + $(Escape-HtmlText $cashStr) cash" } else { " (0 cash)" }
                            $mText = "$(Escape-HtmlText $label)$(Escape-HtmlText $edBadge) — $(Escape-HtmlText $monthly) EGP/mo ($(Escape-HtmlText $eachStr) each) on 50K NBE${cashPart} (${tenure}M)"
                            if ($storeUrl) {
                                $matches.Add("<a href=`"$(Escape-HtmlText $storeUrl)`">$mText</a> ✅")
                            } else {
                                $matches.Add("$mText ✅")
                            }
                            break
                        }
                    }
                }
            } elseif ($nbeNqMap.Contains($k)) {
                $tStr = ($nbeNqMap[$k].Tenures -split ",") -join "/"
                $nbePart = if (-not $qnbOn) { "NBE Partner: ${tStr}M only" } else { "NBE: ${tStr}M only" }
            }
            if ($qnbOn) {
                $lines.Add("<i>($(Escape-HtmlText $nbePart) | $(Escape-HtmlText $qPart))</i>")
            } else {
                $lines.Add("<i>($(Escape-HtmlText $nbePart))</i>")
            }
        } elseif ($qnbOn) {
            $lines.Add("<i>($(Escape-HtmlText $qPart))</i>")
        }
    }

    $lines.Add("")
    $lines.Add("<b>Changes Since Previous Check</b>")
    if ($StateObj.previous_check_timestamp) {
        $prevText = Format-CairoTsLabel -IsoUtc ([string]$StateObj.previous_check_timestamp) -IncludeCairoWord $true
        $lines.Add("<b>($(Escape-HtmlText $prevText)):</b>")
    }
    if ($StateObj.last_changes -and @($StateObj.last_changes).Count -gt 0) {
        foreach ($ch in @($StateObj.last_changes)) { $lines.Add("- $(Escape-HtmlText ([string]$ch))") }
    } else {
        $lines.Add("- No changes happened from the last update")
    }

    $lines.Add("")
    $lines.Add("<b>Full Deal Match:</b>")
    if ($matches.Count -gt 0) {
        foreach ($m in $matches) { $lines.Add($m) }
    } else {
        $lines.Add("Not yet❌")
    }

    if ($StateObj.seen_offers -and $StateObj.seen_offers.PSObject.Properties["extra_egypt_promos"] -and @($StateObj.seen_offers.extra_egypt_promos).Count -gt 0) {
        $lines.Add("")
        $lines.Add("<b>Extra Egypt Promos (ValU / Sympl / Contact / Cashback):</b>")
        foreach ($ep in @($StateObj.seen_offers.extra_egypt_promos | Select-Object -First 5)) {
            $pName = if ($ep.provider) { Escape-HtmlText ([string]$ep.provider) } else { "Promo" }
            $pTitle = Escape-HtmlText ([string]$ep.title)
            $lines.Add("- <b>${pName}:</b> ${pTitle}")
        }
    }

    if ($StateObj.last_audit -and $StateObj.last_audit.phase2_passed -eq $true) {
        $blockedList = @()
        if ($StateObj.last_audit.blocked_stores) {
            foreach ($bk in @($StateObj.last_audit.blocked_stores)) {
                $bKey = [string]$bk
                if ($bKey) {
                    $bName = if ($storeOrder.Contains($bKey)) { $storeOrder[$bKey] } else { $bKey }
                    $blockedList += $bName
                }
            }
        }
        $lines.Add("")
        if ($blockedList.Count -gt 0) {
            $lines.Add("<i>Double-checked by Phase 2 (online blocked: $(Escape-HtmlText ($blockedList -join ', ')) — kept last confirmed status)</i>")
        } else {
            $lines.Add("<i>Double-checked by Phase 2 (all 26 stores verified)</i>")
        }
    }
    return ($lines -join "`n")
}

function Send-DailyCheckInIfDue {
    param([object]$StateObj)
    $cairoNow = (Get-Date).ToUniversalTime().AddHours(2)
    $cairoToday = $cairoNow.ToString("yyyy-MM-dd")
    if ($StateObj.last_daily_ping_date -eq $cairoToday -or $cairoNow.Hour -lt 9) {
        return $false
    }

    $msg = "<b>Good Morning — Daily 9:00 AM Check-In</b>`n`n" + (Format-V2FullStatusHtml -StateObj $StateObj -TodayCairo $cairoToday)

    if (Send-UpdateDirect $msg) {
        $StateObj | Add-Member -NotePropertyName "last_daily_ping_date" -NotePropertyValue $cairoToday -Force
        Write-Log "Sent daily 9:00 AM Cairo check-in message."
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

function Get-ActiveNbeMap {
    param(
        [object]$StateObj,
        [string]$TodayCairo
    )
    $map = [ordered]@{}
    if (-not $StateObj -or -not $StateObj.seen_offers) { return $map }
    if (-not $StateObj.seen_offers.PSObject.Properties["nbe_dec_2026_18_24m"]) { return $map }
    $list = $StateObj.seen_offers.nbe_dec_2026_18_24m
    if (-not $list) { return $map }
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
        "games2egypt"    = "Games2Egypt"
        "games_world_eg" = "Games World Egypt"
        "elghazawy"      = "Elghazawy"
        "raneen"         = "Raneen"
        "miami_center"   = "Miami Center"
        "carrefour_eg"   = "Carrefour Egypt"
        "el_hoda_tel"    = "El-Hoda Tel"
        "rizkalla"       = "Rizkalla"
        "sharaf_dg"      = "Sharaf DG Egypt"
        "al_sheikh"      = "Al Sheikh Stores"
        "elaraby"        = "El Araby Group"
        "cairo_cart"     = "Cairo Cart"
        "ehab_center"    = "Ehab Center"
        "shamy_stores"   = "Shamy Stores"
        "taha_game_shop" = "Taha Game Shop"
        "xprs"           = "XPRS"
        "kimo_store"     = "Kimo Store"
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
        "dubai_phone"      = "Dubai Phone"
        "vodafone_egypt"   = "Vodafone Egypt"
        "2b_egypt"         = "2B Egypt"
        "dream_2000"       = "Dream 2000"
        "btech"            = "B.TECH"
        "amazon_eg"        = "Amazon Egypt"
        "noon_eg"          = "Noon Egypt"
        "raya"             = "Raya Shop"
        "cairo_sales"      = "Cairo Sales"
        "games2egypt"      = "Games2Egypt"
        "games_world_eg"   = "Games World Egypt"
        "elghazawy"        = "Elghazawy"
        "switch_plus"      = "Switch Plus"
        "raneen"           = "Raneen"
        "miami_center"     = "Miami Center"
        "carrefour_eg"     = "Carrefour Egypt"
        "abdelaziz_stores" = "Abdelaziz Stores"
        "mobilaty"         = "Mobilaty"
        "el_hoda_tel"      = "El-Hoda Tel"
        "rizkalla"         = "Rizkalla"
        "sharaf_dg"        = "Sharaf DG Egypt"
        "al_sheikh"        = "Al Sheikh Stores"
        "elaraby"          = "El Araby Group"
        "cairo_cart"       = "Cairo Cart"
        "ehab_center"      = "Ehab Center"
        "shamy_stores"     = "Shamy Stores"
        "taha_game_shop"   = "Taha Game Shop"
        "xprs"             = "XPRS"
        "kimo_store"       = "Kimo Store"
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

    if ($EnableNbe -or ($Curr.PSObject.Properties["nbe_enabled"] -and $Curr.nbe_enabled -eq $true)) {
        $prevN = Get-ActiveNbeMap -StateObj $Prev -TodayCairo $TodayCairo
        $currN = Get-ActiveNbeMap -StateObj $Curr -TodayCairo $TodayCairo
        foreach ($k in $qnbOrder.Keys) {
            $label = $qnbOrder[$k]
            $oldN = if ($prevN.Contains($k)) { $prevN[$k] } else { $null }
            $newN = if ($currN.Contains($k)) { $currN[$k] } else { $null }
            if ($newN -and (-not $oldN -or $newN.Expiry -ne $oldN.Expiry -or $newN.Tenures -ne $oldN.Tenures)) {
                $tStr = ($newN.Tenures -split ",") -join "/"
                $expStr = Format-OfferExpiryShort $newN.Expiry
                $untilPart = if ($expStr -eq "Active") { "active" } else { "until $expStr" }
                $changes.Add("NBE ${tStr}M offer active at ${label} (${untilPart})")
            } elseif ($oldN -and -not $newN) {
                $changes.Add("NBE 18/24M offer ended at ${label}")
            }
        }
    }
    return $changes.ToArray()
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

# Single-instance guard so overlapping OnUnlock/Hourly/Manual triggers cannot collide,
# while recovering automatically if a previous run was killed mid-sleep.
$HadStaleLock = $false
$StaleLockPid = ""
$StaleLockTime = [datetime]::MinValue
if (Test-Path $LockFile) {
    try {
        $lockItem = Get-Item -Path $LockFile -ErrorAction Stop
        $lockAgeMinutes = ((Get-Date) - $lockItem.LastWriteTime).TotalMinutes
        $StaleLockTime = $lockItem.LastWriteTime
        $existingPidRaw = (Get-Content -Path $LockFile -Raw -Encoding UTF8).Trim()
        $StaleLockPid = $existingPidRaw
        $existingPid = 0
        if ([int]::TryParse($existingPidRaw, [ref]$existingPid) -and $existingPid -ne $PID) {
            $existingProc = Get-Process -Id $existingPid -ErrorAction SilentlyContinue
            if ($existingProc -and ($existingProc.ProcessName -match '^(powershell|pwsh)$') -and ($lockAgeMinutes -lt 25)) {
                Write-Log "Another run_local_check.ps1 instance (PID $existingPid) is already running; skipping duplicate run."
                exit 0
            }
        }
        $HadStaleLock = $true
        Write-Log "Stale local_check.lock detected (PID $existingPid, age $([math]::Round($lockAgeMinutes, 1))m); recovering automatically."
    } catch {}
}

if ($HadStaleLock -or (Test-Path $RunMarkerFile)) {
    Record-PreviousInterruption -PrevPid $StaleLockPid -LockWriteTime $StaleLockTime
}

$script:RunStartedLocal = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
$script:RunStartedUtc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
$script:HandledExit = $false
if ("Ps5InterruptLogger" -as [type]) {
    try {
        [Ps5InterruptLogger]::Init($InterruptAuditFile, $LogFile, $TriggerReason, $PID)
        Register-EngineEvent -SourceIdentifier PowerShell.Exiting -Action { [Ps5InterruptLogger]::LogEngineExit("PowerShell.Exiting") } -ErrorAction SilentlyContinue | Out-Null
    } catch {}
}

[System.IO.File]::WriteAllText($LockFile, [string]$PID, (New-Object System.Text.UTF8Encoding($false)))
Update-RunMarkerStep "Initialized lock & signal logger"

Push-Location $RepoRoot
$LaptopStateBackupFile = Join-Path $LogDir "state.laptop.verified.json"
try {
    Update-RunMarkerStep "Step 1: Git self-heal & pull"
    # Self-heal if a previous interrupted run left git mid-rebase/merge or left state.json conflicted
    $rebaseDir1 = Join-Path $RepoRoot ".git\rebase-merge"
    $rebaseDir2 = Join-Path $RepoRoot ".git\rebase-apply"
    $mergeHead = Join-Path $RepoRoot ".git\MERGE_HEAD"
    if ((Test-Path $rebaseDir1) -or (Test-Path $rebaseDir2)) {
        Write-Log "WARNING: Found unfinished git rebase from an earlier run; aborting cleanly..."
        $null = Invoke-Native -FilePath $GitExe -Arguments @("rebase", "--abort") -LogPrefix "git self-heal"
    }
    if (Test-Path $mergeHead) {
        Write-Log "WARNING: Found unfinished git merge from an earlier run; aborting cleanly..."
        $null = Invoke-Native -FilePath $GitExe -Arguments @("merge", "--abort") -LogPrefix "git self-heal"
    }
    $syncedJsonFiles = @("state.json", "shopping_list.json", "missions_state.json", "price_history.json")
    foreach ($sf in $syncedJsonFiles) {
        $unmergedSf = & $GitExe ls-files -u $sf 2>$null
        if ($unmergedSf) {
            Write-Log "WARNING: $sf had unresolved conflict markers; restoring clean file..."
            $null = Invoke-Native -FilePath $GitExe -Arguments @("checkout", "HEAD", "--", $sf) -LogPrefix "git self-heal"
        }
    }

    Write-Log "Step 1: Syncing latest state.json from GitHub..."
    $pullExit = Invoke-Native -FilePath $GitExe -Arguments @("pull", "--rebase", "--autostash", "origin", "main") -LogPrefix "git pull"
    if ($pullExit -ne 0) {
        if ((Test-Path $rebaseDir1) -or (Test-Path $rebaseDir2)) {
            $null = Invoke-Native -FilePath $GitExe -Arguments @("rebase", "--abort") -LogPrefix "git pull cleanup"
        }
        $fetchExit = Invoke-Native -FilePath $GitExe -Arguments @("fetch", "origin", "main") -LogPrefix "git fetch heal"
        if ($fetchExit -eq 0) {
            $localFiles = @(& $GitExe log --name-only --pretty=format: "origin/main..HEAD" 2>$null | ForEach-Object { $_.Trim() } | Where-Object { $_ -ne "" } | Sort-Object -Unique)
            $dirtyNonState = @(& $GitExe status --porcelain 2>$null | Where-Object { $_ -and ($_ -notmatch '^\?\?') -and ($_ -notmatch '\s(state|shopping_list|missions_state|price_history)\.json$') })
            $nonSyncedCommits = @($localFiles | Where-Object { $_ -notin $syncedJsonFiles })
            $onlyStateDiverged = ($dirtyNonState.Count -eq 0) -and ($nonSyncedCommits.Count -eq 0)
            if ($onlyStateDiverged) {
                $resetExit = Invoke-Native -FilePath $GitExe -Arguments @("reset", "--hard", "origin/main") -LogPrefix "git sync heal"
                if ($resetExit -eq 0) {
                    Write-Log "Auto-healed diverged state files by syncing cleanly to origin/main."
                } else {
                    Write-Log "WARNING: git reset heal returned exit code $resetExit; continuing with local state."
                }
            } else {
                Write-Log "WARNING: git pull returned exit code $pullExit (non-state local changes present); continuing with local state."
            }
        } else {
            Write-Log "WARNING: git pull returned exit code $pullExit; continuing with local state."
        }
    }

    $PrevStateObj = $null
    $PreRunStateRaw = $null
    $PreRunStateHash = $null
    if (Test-Path $StateFile) {
        try {
            $PreRunStateRaw = Get-Content -Path $StateFile -Raw -Encoding UTF8
            $PreRunStateHash = (Get-FileHash -Path $StateFile -Algorithm SHA256).Hash
            $PrevStateObj = $PreRunStateRaw | ConvertFrom-Json
        } catch {}
    }

    $VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
    $MissionsHub = Join-Path $SearcherDir "missions_hub.py"
    $Ps5MissionEnabled = $true
    if ((Test-Path $VenvPython) -and (Test-Path $MissionsHub)) {
        try {
            $null = Invoke-Native -FilePath $VenvPython -Arguments @($MissionsHub, "--sync") -LogPrefix "missions-sync"
            $ps5Flag = (& $VenvPython $MissionsHub --is-enabled ps5 2>$null | Select-Object -Last 1)
            if ($ps5Flag -eq "OFF") {
                $Ps5MissionEnabled = $false
                Write-Log "PS5 mission is paused in shopping_list.json; skipping PS5 scrape and running other due missions."
            }
        } catch {}
    }

    $UsedUnifiedPython = $false
    if (-not $Ps5MissionEnabled) {
        $UsedUnifiedPython = $true
    } elseif (Test-Path $VenvPython) {
        $UsedUnifiedPython = $true
        Update-RunMarkerStep "Step 2: monitor.py --local"
        Write-Log "Step 2 (Unified V3.0 Engine): Running fast local monitor.py --local..."
        $monExit = Invoke-Native -FilePath $VenvPython -Arguments @("-u", (Join-Path $SearcherDir "monitor.py"), "--local") -LogPrefix "monitor" -Stream
        if ($monExit -ne 0) {
            Write-Log "ERROR: monitor.py --local failed (exit=$monExit). Restoring pre-run state.json so unverified data is NOT pushed."
            if ($PreRunStateRaw) {
                [System.IO.File]::WriteAllText($StateFile, $PreRunStateRaw, (New-Object System.Text.UTF8Encoding($false)))
            }
            Update-LocalHealth -Succeeded $false -Reason "monitor.py --local exited with code $monExit"
            $script:HandledExit = $true
            exit $monExit
        }
    } else {
        if (-not (Test-Path $Phase1Script) -or -not (Test-Path $Phase2Script)) {
            Write-Log "ERROR: Missing .venv Python and missing run_local_phase1.ps1 or run_local_phase2.ps1"
            Update-LocalHealth -Succeeded $false -Reason "Phase scripts missing"
            exit 1
        }

        Write-Log "Step 2: Capturing live home-IP snapshot of NBE, QNB, store bank pages, and all 26 stores..."
        $SnapshotScript = Join-Path $SearcherDir "fetch_local_snapshot.ps1"
        if (Test-Path $SnapshotScript) {
            $snapExit = Invoke-Native -FilePath "powershell.exe" -Arguments @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $SnapshotScript) -LogPrefix "snapshot"
            Write-Log "Snapshot capture finished (exit=$snapExit)."
        }

        foreach ($staleFile in @($Phase1DraftFile, $Phase2AuditFile)) {
            if (Test-Path $staleFile) { Remove-Item -Path $staleFile -Force -ErrorAction SilentlyContinue }
        }

        Write-Log "Step 3 (Phase 1 Searcher): Running Smart Store & QNB Searcher (0 AI credits)..."
        $p1Exit = Invoke-Native -FilePath "powershell.exe" -Arguments @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $Phase1Script) -LogPrefix "phase1"

        if ((Test-Path $StateFile) -and $PreRunStateHash) {
            $afterP1Hash = (Get-FileHash -Path $StateFile -Algorithm SHA256).Hash
            if ($afterP1Hash -ne $PreRunStateHash -and $PreRunStateRaw) {
                Write-Log "WARNING: Phase 1 modified state.json unexpectedly; restoring pre-Phase-1 state.json before Phase 2."
                [System.IO.File]::WriteAllText($StateFile, $PreRunStateRaw, (New-Object System.Text.UTF8Encoding($false)))
            }
        }

        if ($p1Exit -ne 0 -or -not (Test-Path $Phase1DraftFile)) {
            Write-Log "ERROR: Phase 1 failed (exit=$p1Exit, draftExists=$(Test-Path $Phase1DraftFile)); skipping push."
            Update-LocalHealth -Succeeded $false -Reason "Phase 1 exited with code $p1Exit"
            exit $(if ($p1Exit -ne 0) { $p1Exit } else { 1 })
        }
        try {
            $null = Get-Content -Path $Phase1DraftFile -Raw -Encoding UTF8 | ConvertFrom-Json -ErrorAction Stop
        } catch {
            Write-Log "ERROR: logs/phase1_draft.json is invalid JSON: $_"
            Update-LocalHealth -Succeeded $false -Reason "Phase 1 draft invalid JSON"
            exit 1
        }

        Write-Log "Step 4 (Phase 2 Independent Auditor): Independently rechecking prices, stock, new ads & QNB math..."
        $p2Exit = Invoke-Native -FilePath "powershell.exe" -Arguments @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $Phase2Script) -LogPrefix "phase2"

        $AuditObj = $null
        if (Test-Path $Phase2AuditFile) {
            try {
                $AuditObj = Get-Content -Path $Phase2AuditFile -Raw -Encoding UTF8 | ConvertFrom-Json -ErrorAction Stop
            } catch {}
        }

        if ($p2Exit -ne 0 -or -not $AuditObj -or $AuditObj.phase2_passed -ne $true) {
            Write-Log "ERROR: Phase 2 audit failed or did not pass (exit=$p2Exit). Restoring pre-run state.json so unverified data is NOT pushed."
            if ($PreRunStateRaw) {
                [System.IO.File]::WriteAllText($StateFile, $PreRunStateRaw, (New-Object System.Text.UTF8Encoding($false)))
            }
            Update-LocalHealth -Succeeded $false -Reason "Phase 2 audit failed (exit=$p2Exit)"
            exit $(if ($p2Exit -ne 0) { $p2Exit } else { 1 })
        }
    }

    Update-RunMarkerStep "Step 5: Deterministic validation & GitHub push"
    Write-Log "Step 5: Deterministic validation on state.json..."
    if (Test-Path $StateFile) {
        try {
            $StateObj = Get-Content -Path $StateFile -Raw -Encoding UTF8 | ConvertFrom-Json -ErrorAction Stop
        } catch {
            Write-Log "ERROR: state.json is invalid JSON after check; restoring pre-run state.json."
            if ($PreRunStateRaw) {
                [System.IO.File]::WriteAllText($StateFile, $PreRunStateRaw, (New-Object System.Text.UTF8Encoding($false)))
            }
            Update-LocalHealth -Succeeded $false -Reason "state.json invalid after check"
            $script:HandledExit = $true
            exit 1
        }

        $requiredStores = @(
            "btech", "amazon_eg", "noon_eg", "dubai_phone", "vodafone_egypt", "2b_egypt",
            "dream_2000", "raya", "cairo_sales", "games2egypt", "games_world_eg", "elghazawy",
            "raneen", "miami_center", "carrefour_eg", "el_hoda_tel", "rizkalla", "sharaf_dg",
            "al_sheikh", "elaraby", "cairo_cart", "ehab_center", "shamy_stores", "taha_game_shop",
            "xprs", "kimo_store"
        )
        $sanityOk = $true
        foreach ($rk in $requiredStores) {
            $entryProp = if ($StateObj.seen_stock) { $StateObj.seen_stock.PSObject.Properties[$rk] } else { $null }
            $entry = if ($entryProp) { $entryProp.Value } else { $null }
            if (-not $entry) {
                Write-Log "ERROR: state.json missing store '$rk' after check."
                $sanityOk = $false
                break
            }
            if ($entry.in_stock -eq $true -and ($null -eq $entry.price_egp -or [double]$entry.price_egp -lt 30000.0)) {
                Write-Log "ERROR: Deterministic guard rejected invalid in-stock price for '$rk': $($entry.price_egp)"
                $sanityOk = $false
                break
            }
        }
        if (-not $sanityOk) {
            if ($PreRunStateRaw) {
                [System.IO.File]::WriteAllText($StateFile, $PreRunStateRaw, (New-Object System.Text.UTF8Encoding($false)))
            }
            Update-LocalHealth -Succeeded $false -Reason "Deterministic validation failed"
            $script:HandledExit = $true
            exit 1
        }

        if (-not $UsedUnifiedPython) {
            $UtcNow = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
            $TodayCairo = (Get-Date).ToUniversalTime().AddHours(2).ToString("yyyy-MM-dd")
            $prevTs = if ($PrevStateObj -and $PrevStateObj.last_run_timestamp) { [string]$PrevStateObj.last_run_timestamp } else { $null }
            $changesList = New-Object System.Collections.Generic.List[string]
            Get-StateChanges -Prev $PrevStateObj -Curr $StateObj -TodayCairo $TodayCairo |
                Where-Object { $_ -is [string] -and $_.Trim().Length -gt 0 } |
                ForEach-Object { $changesList.Add($_) }
            $hasChanges = ($changesList.Count -gt 0)

            $StateObj | Add-Member -NotePropertyName "previous_check_timestamp" -NotePropertyValue $prevTs -Force
            $StateObj | Add-Member -NotePropertyName "nbe_enabled" -NotePropertyValue ([bool]$EnableNbe) -Force
            $StateObj | Add-Member -NotePropertyName "last_changes" -NotePropertyValue $changesList -Force
            $StateObj | Add-Member -NotePropertyName "has_changes_from_previous" -NotePropertyValue $hasChanges -Force
            $StateObj | Add-Member -NotePropertyName "last_audit" -NotePropertyValue $AuditObj -Force
            $StateObj | Add-Member -NotePropertyName "last_laptop_heartbeat" -NotePropertyValue $UtcNow -Force
            $StateObj | Add-Member -NotePropertyName "last_run_source" -NotePropertyValue "laptop" -Force
            $StateObj | Add-Member -NotePropertyName "last_run_timestamp" -NotePropertyValue $UtcNow -Force
            $null = Send-DailyCheckInIfDue -StateObj $StateObj
            $jsonOut = ($StateObj | ConvertTo-Json -Depth 10) + "`n"
            [System.IO.File]::WriteAllText($StateFile, $jsonOut, (New-Object System.Text.UTF8Encoding($false)))
        }
    }

    $CommitMsg = if ($UsedUnifiedPython) {
        "heartbeat: laptop unified v3 check ($TriggerReason)"
    } else {
        "heartbeat: laptop 2-phase check ($TriggerReason)"
    }

    [System.IO.File]::WriteAllText($LaptopStateBackupFile, (Get-Content -Path $StateFile -Raw -Encoding UTF8), (New-Object System.Text.UTF8Encoding($false)))

    if ((Test-Path $VenvPython) -and (Test-Path $MissionsHub)) {
        try {
            if ($Ps5MissionEnabled) {
                $null = Invoke-Native -FilePath $VenvPython -Arguments @($MissionsHub, "--sync-ps5-state", "--source", "laptop") -LogPrefix "missions-ps5"
            }
            $null = Invoke-Native -FilePath $VenvPython -Arguments @($MissionsHub, "--run-due", "--only", "non-ps5", "--source", "laptop", "--notify") -LogPrefix "missions-run" -Stream
        } catch {
            Write-Log "WARNING: Unified missions step encountered an issue: $_"
        }
    }

    $null = Invoke-Native -FilePath $GitExe -Arguments @("add", "state.json", "shopping_list.json", "missions_state.json", "price_history.json") -LogPrefix "git add"
    $diffExit = Invoke-Native -FilePath $GitExe -Arguments @("diff", "--cached", "--quiet") -LogPrefix "git diff"
    if ($diffExit -ne 0) {
        $null = Invoke-Native -FilePath $GitExe -Arguments @("commit", "-m", $CommitMsg) -LogPrefix "git commit"
        $pushExit = Invoke-Native -FilePath $GitExe -Arguments @("push", "origin", "main") -LogPrefix "git push"
        if ($pushExit -ne 0) {
            Write-Log "Online backup updated state.json simultaneously; pulling latest and merging cleanly before retry..."
            $null = Invoke-Native -FilePath $GitExe -Arguments @("reset", "--mixed", "HEAD~1") -LogPrefix "git reset"
            $null = Invoke-Native -FilePath $GitExe -Arguments @("checkout", "--", "state.json", "shopping_list.json", "missions_state.json", "price_history.json") -LogPrefix "git checkout state"

            $pullRetryExit = Invoke-Native -FilePath $GitExe -Arguments @("pull", "--rebase", "--autostash", "origin", "main") -LogPrefix "git pull retry"
            if ($pullRetryExit -ne 0) {
                $rDir1 = Join-Path $RepoRoot ".git\rebase-merge"
                $rDir2 = Join-Path $RepoRoot ".git\rebase-apply"
                if ((Test-Path $rDir1) -or (Test-Path $rDir2)) {
                    $null = Invoke-Native -FilePath $GitExe -Arguments @("rebase", "--abort") -LogPrefix "git rebase abort"
                }
                $null = Invoke-Native -FilePath $GitExe -Arguments @("fetch", "origin", "main") -LogPrefix "git fetch"
                $null = Invoke-Native -FilePath $GitExe -Arguments @("reset", "--hard", "origin/main") -LogPrefix "git sync remote"
            }

            if ((Test-Path $VenvPython) -and (Test-Path $MissionsHub)) {
                try {
                    $null = Invoke-Native -FilePath $VenvPython -Arguments @($MissionsHub, "--sync") -LogPrefix "missions-resync"
                } catch {}
            }

            if (Test-Path $LaptopStateBackupFile) {
                $LaptopObj = Get-Content -Path $LaptopStateBackupFile -Raw -Encoding UTF8 | ConvertFrom-Json
                try {
                    $RemoteObj = Get-Content -Path $StateFile -Raw -Encoding UTF8 | ConvertFrom-Json
                    if ($RemoteObj.last_daily_ping_date -and (-not $LaptopObj.last_daily_ping_date -or [string]$RemoteObj.last_daily_ping_date -gt [string]$LaptopObj.last_daily_ping_date)) {
                        $LaptopObj | Add-Member -NotePropertyName "last_daily_ping_date" -NotePropertyValue $RemoteObj.last_daily_ping_date -Force
                    }
                    if ($RemoteObj.last_health_alert_date -and (-not $LaptopObj.last_health_alert_date -or [string]$RemoteObj.last_health_alert_date -gt [string]$LaptopObj.last_health_alert_date)) {
                        $LaptopObj | Add-Member -NotePropertyName "last_health_alert_date" -NotePropertyValue $RemoteObj.last_health_alert_date -Force
                    }
                    if ($RemoteObj.store_failure_alerted_date) {
                        $mergedDates = [ordered]@{}
                        if ($LaptopObj.store_failure_alerted_date) {
                            foreach ($lp in $LaptopObj.store_failure_alerted_date.PSObject.Properties) {
                                $mergedDates[$lp.Name] = [string]$lp.Value
                            }
                        }
                        foreach ($rp in $RemoteObj.store_failure_alerted_date.PSObject.Properties) {
                            $rVal = [string]$rp.Value
                            if (-not $mergedDates.Contains($rp.Name) -or ($rVal -and $rVal -gt $mergedDates[$rp.Name])) {
                                $mergedDates[$rp.Name] = $rVal
                            }
                        }
                        $LaptopObj | Add-Member -NotePropertyName "store_failure_alerted_date" -NotePropertyValue $mergedDates -Force
                    }
                } catch {}
                $mergedJson = ($LaptopObj | ConvertTo-Json -Depth 10) + "`n"
                [System.IO.File]::WriteAllText($StateFile, $mergedJson, (New-Object System.Text.UTF8Encoding($false)))
            }

            $null = Invoke-Native -FilePath $GitExe -Arguments @("add", "state.json", "shopping_list.json", "missions_state.json", "price_history.json") -LogPrefix "git add retry"
            $diffRetry = Invoke-Native -FilePath $GitExe -Arguments @("diff", "--cached", "--quiet") -LogPrefix "git diff retry"
            if ($diffRetry -ne 0) {
                $null = Invoke-Native -FilePath $GitExe -Arguments @("commit", "-m", $CommitMsg) -LogPrefix "git commit retry"
                $pushRetryExit = Invoke-Native -FilePath $GitExe -Arguments @("push", "origin", "main") -LogPrefix "git push retry"
                if ($pushRetryExit -ne 0) {
                    Write-Log "ERROR: git push failed after clean merge retry."
                    Update-LocalHealth -Succeeded $false -Reason "git push failed"
                    $script:HandledExit = $true
                    exit $pushRetryExit
                }
            }
        }
        Write-Log "Heartbeat pushed to GitHub; cloud fallback paused for 70 minutes."
    } else {
        Write-Log "No state.json changes to push."
    }

    Update-LocalHealth -Succeeded $true
    $script:HandledExit = $true
} finally {
    if ($script:HandledExit -and ("Ps5InterruptLogger" -as [type])) {
        try { [Ps5InterruptLogger]::MarkCleanExit() } catch {}
    }
    if ($script:HandledExit -and (Test-Path $RunMarkerFile)) {
        Remove-Item -Path $RunMarkerFile -Force -ErrorAction SilentlyContinue
    }
    if (Test-Path $LaptopStateBackupFile) { Remove-Item -Path $LaptopStateBackupFile -Force -ErrorAction SilentlyContinue }
    if (Test-Path $LockFile) { Remove-Item -Path $LockFile -Force -ErrorAction SilentlyContinue }
    Pop-Location
}
