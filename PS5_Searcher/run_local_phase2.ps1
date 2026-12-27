[CmdletBinding()]
param()

# PHASE 2: Independent Auditor & Rechecker (0 AI Credits, Separate Process)
# Reads logs/phase1_draft.json + state.json, live-rechecks every in-stock/changed/new-ad store
# via fetch_single_url.ps1, re-verifies QNB offers & monthly math, sends verified Telegram alerts,
# writes logs/phase2_audit.json, and commits verified results into state.json.

$ErrorActionPreference = "Stop"
$SearcherDir = $PSScriptRoot
$RepoRoot = Split-Path -Parent $SearcherDir
$LogDir = Join-Path $RepoRoot "logs"
$PdfDir = Join-Path $LogDir "qnb_pdfs"
$DraftFile = Join-Path $LogDir "phase1_draft.json"
$AuditFile = Join-Path $LogDir "phase2_audit.json"
$SingleUrlScript = Join-Path $SearcherDir "fetch_single_url.ps1"
$CaptureScreenshotScript = Join-Path $SearcherDir "capture_screenshot.ps1"
$SendSipCallScript = Join-Path $RepoRoot "Jarvis_System\send_sip_call.ps1"
$StateFile = Join-Path $RepoRoot "state.json"
$EnvFile = Join-Path $RepoRoot ".env"
$ConfigFile = Join-Path $SearcherDir "monitor_config.json"
$CurlExe = "C:\Windows\System32\curl.exe"

$EnableNbe = $false
if (Test-Path $ConfigFile) {
    try {
        $cfgObj = Get-Content -Path $ConfigFile -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($cfgObj -and $cfgObj.PSObject.Properties["enable_nbe_monitoring"]) {
            $EnableNbe = [bool]$cfgObj.enable_nbe_monitoring
        }
    } catch {}
}

if (-not (Test-Path $PdfDir)) {
    New-Item -ItemType Directory -Path $PdfDir -Force | Out-Null
}

$StoreDefaults = [ordered]@{
    "dubai_phone"    = @{ Name = "Dubai Phone"; DirectUrl = "https://www.dubaiphone.net/en/shop/sony-playstation-5-slim-standard-edition-1tb-with-wireless-controller-(ibs)"; SearchUrl = "https://www.dubaiphone.net/en/shop?search=playstation+5" }
    "vodafone_egypt" = @{ Name = "Vodafone Egypt"; DirectUrl = "https://eshop.vodafone.com.eg/en/prod/play-station-5-slim-edition-console-1-years-official-warranty"; SearchUrl = "https://eshop.vodafone.com.eg/en/list?categoryUrls=%2Fgaming" }
    "2b_egypt"       = @{ Name = "2B Egypt"; DirectUrl = "https://2b.com.eg/en/sony-playstation-5-standard-slim.html"; SearchUrl = "https://2b.com.eg/en/gaming/playstation.html" }
    "dream_2000"     = @{ Name = "Dream 2000"; DirectUrl = "https://dream2000.com/en/products/sony-playstation-5-slim-edition-console-1tb-hard-disk-cd-version"; SearchUrl = "https://dream2000.com/en/collections/playstation-5" }
    "btech"          = @{ Name = "B.TECH"; DirectUrl = "https://btech.com/en/p/sony-playstation-5-slim-1tb-ssd-with-dualsense-wireless-controller-white"; SearchUrl = "https://btech.com/en/s?q=PlayStation+5+Slim+Disc+1TB" }
    "raya"           = @{ Name = "Raya Shop"; DirectUrl = $null; SearchUrl = "https://www.rayashop.com/en/game-consoles" }
    "amazon_eg"      = @{ Name = "Amazon Egypt"; DirectUrl = "https://www.amazon.eg/-/en/Sony-PlayStation-SLIM-Disc-Model/dp/B0CKYM15RJ"; SearchUrl = "https://www.amazon.eg/s?k=PlayStation+5+Slim+Disc+1TB&language=en" }
    "noon_eg"        = @{ Name = "Noon Egypt"; DirectUrl = "https://www.noon.com/egypt-en/playstation-5-slim-console-international-version-disc-version-with-controller-new-model-2023/N70022609V/p/?o=fe603ba873644aab"; SearchUrl = "https://www.noon.com/egypt-en/search/?q=PlayStation+5+Slim+Disc+1TB" }
    "cairo_sales"    = @{ Name = "Cairo Sales"; DirectUrl = $null; SearchUrl = "https://cairosales.com/en/find?search_query=PlayStation+5&orderby=quantity&orderway=desc" }
    "games2egypt"    = @{ Name = "Games2Egypt"; DirectUrl = "https://www.games2egypt.com/Product/35796/sony-playstation-5-slim-console-disc-edition-1tb-1y-warranty"; SearchUrl = "https://www.games2egypt.com/Category/3289/ps5-consoles" }
    "games_world_eg" = @{ Name = "Games World Egypt"; DirectUrl = "https://www.gamesworldegypt.com/devices-accessories/ps/playstation-console/sony-playstation-5-slim-console-(disc-edition)-1tb-ibs-1y-warranty"; SearchUrl = "https://www.gamesworldegypt.com/devices-accessories/ps/playstation-console" }
    "elghazawy"      = @{ Name = "Elghazawy"; DirectUrl = "https://elghazawy.com/en/product/38074270287171/Sony+Playstation+5+PS5+Slim+%2C+1TB+SSD+Storage+%2C+4K+120Hz+TVs+%2C+8K+TVs+%2C+%28+International+Warranty%29+%2C+White+%2C+CFI-2000+A01"; SearchUrl = "https://elghazawy.com/en/sub-category/playstation" }
    "raneen"         = @{ Name = "Raneen"; DirectUrl = "https://www.raneen.com/en/sony-playstation-5-slim-disc-edition-console-with-controller-1tb-ssd-uae-version-cfi-2000-white"; SearchUrl = "https://www.raneen.com/en/catalogsearch/result/?q=playstation+5+slim" }
    "miami_center"   = @{ Name = "Miami Center"; DirectUrl = $null; SearchUrl = "https://miamicenters.com/product-category/gameconsoles/playstation/" }
    "carrefour_eg"   = @{ Name = "Carrefour Egypt"; DirectUrl = $null; SearchUrl = "https://www.carrefouregypt.com/mafegy/en/v4/search?keyword=playstation%205%20slim" }
}

function Escape-HtmlText {
    param([string]$Value)
    if ($null -eq $Value) { return "" }
    return ($Value.Replace("&", "&amp;").Replace("<", "&lt;").Replace(">", "&gt;").Replace('"', "&quot;"))
}

function Test-ValidPdfFile {
    param([string]$Path)
    if (-not $Path -or -not (Test-Path $Path)) { return $false }
    try {
        $item = Get-Item -Path $Path -ErrorAction Stop
        if ($item.Length -lt 10000) { return $false }
        $fs = [System.IO.File]::OpenRead($Path)
        try {
            $buf = New-Object byte[] 5
            $read = $fs.Read($buf, 0, 5)
            if ($read -lt 5) { return $false }
            $sig = [System.Text.Encoding]::ASCII.GetString($buf)
            return ($sig -eq "%PDF-")
        } finally {
            $fs.Dispose()
        }
    } catch {
        return $false
    }
}

function Get-TelegramCreds {
    if (-not (Test-Path $EnvFile)) { return $null }
    $envMap = @{}
    Get-Content $EnvFile -Encoding UTF8 | ForEach-Object {
        if ($_ -match '^([^=]+)=(.*)$') { $envMap[$matches[1].Trim()] = $matches[2].Trim() }
    }
    if (-not $envMap["TELEGRAM_BOT_TOKEN"] -or -not $envMap["TELEGRAM_CHAT_ID"]) { return $null }
    return @{ Token = $envMap["TELEGRAM_BOT_TOKEN"]; ChatId = $envMap["TELEGRAM_CHAT_ID"] }
}

function Get-CallMeBotUser {
    if (-not (Test-Path $EnvFile)) { return $null }
    $user = $null
    Get-Content $EnvFile -Encoding UTF8 | ForEach-Object {
        if ($_ -match '^CALLMEBOT_USER=(.*)$') { $user = $matches[1].Trim() }
    }
    if (-not $user) { return $null }
    return $user
}

function Format-SipDealCallerId {
    param(
        [string]$StoreName,
        [double]$PriceEgp,
        [string]$BankLabel,
        [int]$Tenure
    )
    $k = [int][Math]::Round($PriceEgp / 1000.0)
    $raw = "PS5 ${k}k ${BankLabel} ${Tenure}M - ${StoreName}"
    $clean = [regex]::Replace($raw, "[^A-Za-z0-9 \-]", " ")
    $clean = ([regex]::Replace($clean, "\s+", " ")).Trim()
    if (-not $clean) { $clean = "PS5 PERFECT DEAL" }
    if ($clean.Length -gt 32) { $clean = $clean.Substring(0, 32).Trim() }
    return $clean
}

function Invoke-CallMeBotAlert {
    param([string]$MessageText)
    $user = Get-CallMeBotUser
    if (-not $user -or (-not $MessageText)) { return $false }

    $cleanMsg = ([regex]::Replace($MessageText, "\s+", " ")).Trim()
    if (-not $cleanMsg) { return $false }
    if ($cleanMsg.Length -gt 240) {
        $cleanMsg = $cleanMsg.Substring(0, 237).TrimEnd() + "..."
    }

    $callUrl = "https://api.callmebot.com/start.php?user=$([uri]::EscapeDataString($user))&text=$([uri]::EscapeDataString($cleanMsg))&lang=en-US-Standard-B&rpt=2&cc=no"
    try {
        $resp = Invoke-WebRequest -Uri $callUrl -UseBasicParsing -TimeoutSec 15
        Write-Host "CallMeBot voice call alert triggered (status=$($resp.StatusCode))."
        return ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 300)
    } catch {
        Write-Host "WARNING: CallMeBot voice call alert failed: $_"
        return $false
    }
}

function Send-VerifiedTelegram {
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
        Write-Host "WARNING: Verified Telegram alert send failed: $_"
        return $false
    }
}

function Invoke-CaptureProofScreenshot {
    param(
        [string]$Url,
        [string]$StoreKey
    )
    if (-not $Url -or (-not (Test-Path $CaptureScreenshotScript))) { return $null }
    $outPath = Join-Path $LogDir "proof_${StoreKey}.png"
    try {
        $args = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $CaptureScreenshotScript, "-Url", $Url, "-OutPath", $outPath)
        if ($StoreKey -eq "vodafone_egypt" -or $Url -match "vodafone\.com\.eg") {
            $args += "-AllowHttp2"
        }
        $null = & powershell.exe @args 2>$null
        if ($LASTEXITCODE -eq 0 -and (Test-Path $outPath) -and ((Get-Item $outPath).Length -ge 5000)) {
            return $outPath
        }
    } catch {}
    return $null
}

function Send-VerifiedTelegramPhoto {
    param(
        [string]$PhotoPath,
        [string]$CaptionHtml,
        [string]$StoreName = ""
    )
    $creds = Get-TelegramCreds
    if (-not $creds) { return $false }
    if (-not $PhotoPath -or (-not (Test-Path $PhotoPath))) {
        return (Send-VerifiedTelegram -MessageHtml $CaptionHtml)
    }

    $captionToSend = $CaptionHtml
    if ($CaptionHtml.Length -gt 1000) {
        $null = Send-VerifiedTelegram -MessageHtml $CaptionHtml
        $labelPart = if ($StoreName) { " - $(Escape-HtmlText $StoreName)" } else { "" }
        $captionToSend = "<b>Live Page Screenshot Proof${labelPart}</b>`nCaptured right now from your laptop."
    }

    $capTmp = [System.IO.Path]::GetTempFileName()
    try {
        $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
        [System.IO.File]::WriteAllText($capTmp, $captionToSend, $utf8NoBom)
        $rawResp = & $CurlExe -sS --max-time 25 -F "chat_id=$($creds.ChatId)" -F "parse_mode=HTML" -F "caption=<$capTmp" -F "photo=@$PhotoPath" "https://api.telegram.org/bot$($creds.Token)/sendPhoto" 2>$null
        $parsedResp = $rawResp | ConvertFrom-Json -ErrorAction Stop
        if ($parsedResp.ok -eq $true) {
            return $true
        }
    } catch {
        Write-Host "WARNING: Verified Telegram photo send failed: $_"
    } finally {
        if (Test-Path $capTmp) { Remove-Item -Path $capTmp -Force -ErrorAction SilentlyContinue }
    }
    if ($CaptionHtml.Length -le 1000) {
        return (Send-VerifiedTelegram -MessageHtml $CaptionHtml)
    }
    return $true
}

function Test-ValidPs5SlimDisc1Tb {
    param([string]$TitleAndSpecs, [bool]$IsVerifiedDirect = $false, [string]$StoreKey = "")
    if (-not $TitleAndSpecs) { return $false }
    $lower = $TitleAndSpecs.ToLower()
    $hasPs5 = $lower.Contains("playstation 5") -or $lower.Contains("ps5") -or $lower.Contains("بلايستيشن 5")
    $hasSlim = $lower.Contains("slim") -or $lower.Contains("cfi-2") -or $lower.Contains("cfi2") -or $lower.Contains("سليم")
    $has1Tb = [regex]::IsMatch($lower, "\b1\s*(?:tb|terabyte)\b") -or $lower.Contains("1تيرا") -or $lower.Contains("1 تيرا")
    $hasDisc = $lower.Contains("disc") -or $lower.Contains("disk") -or [regex]::IsMatch($lower, "\bcd\b") -or $lower.Contains("standard") -or $lower.Contains("cfi-2000a") -or $lower.Contains("cfi-2016a") -or $lower.Contains("cfi-2116") -or $lower.Contains("الاقراص") -or $lower.Contains("الأقراص") -or $lower.Contains("أقراص")
    $rejected = @(
        "digital edition", "825gb", "825 gb", "825-gb", "refurbished", "pre-owned", "used", "open box",
        "open sealed", "open-sealed", "opensealed", "open-box", "display unit", "display-unit",
        "demo unit", "demo-unit", "floor model", "pre owned", "preowned", "like new", "second hand", "secondhand",
        "ps5 pro", "playstation 5 pro", "portable ssd", "external ssd", "sandisk", "headset",
        "charging station", "charging dock only", "faceplate", "console cover", "carrying bag",
        "controller for playstation", "wireless controller for", "gift card", "voucher only",
        "مستعمل", "ديجيتال", "نسخة رقمية", "مفتوح", "جهاز عرض", "قطعة عرض", "كسر زيرو"
    )
    foreach ($term in $rejected) { if ($lower.Contains($term)) { return $false } }
    if ($lower.Contains("ps4") -and (-not $hasPs5)) { return $false }
    if ($IsVerifiedDirect) { return $hasPs5 }
    if ($StoreKey -eq "noon_eg" -and $hasPs5 -and $hasSlim -and $hasDisc) { return $true }
    return ($hasPs5 -and $hasSlim -and $has1Tb -and $hasDisc)
}

function Invoke-LiveSingleUrlRecheck {
    param(
        [string]$StoreKey,
        [string]$Url,
        [bool]$IsSearch = $false
    )
    $args = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $SingleUrlScript, "-Url", $Url)
    if ($IsSearch) { $args += "-IsSearch" }
    if ($StoreKey -eq "vodafone_egypt" -or $Url -match "vodafone\.com\.eg") { $args += "-AllowHttp2" }
    $rawLines = & powershell.exe @args 2>$null
    $parsed = @{ FetchStatus = ""; Title = ""; JsonLd = ""; Price_Stock_Signals = ""; Alexandria_Branch_Matches = ""; VisibleText = ""; PS5_Console_Candidates = "" }
    foreach ($l in $rawLines) {
        if ([string]$l -match '^(FetchStatus|Title|JsonLd|Price_Stock_Signals|Alexandria_Branch_Matches|VisibleText|PS5_Console_Candidates): (.*)$') {
            $parsed[$matches[1]] = $matches[2].Trim()
        }
    }

    $fs = [string]$parsed["FetchStatus"]
    if (-not $fs -or $fs.StartsWith("FAILED_TO_FETCH") -or $fs.StartsWith("BLOCKED_OR_ERROR")) {
        return @{ reachable = $false; fetch_status = "blocked"; valid_model = $false; in_stock = $false; price_egp = $null; model = $null; stock_channel = "Out of stock" }
    }

    $ldList = @()
    if ($parsed["JsonLd"]) {
        foreach ($p in ($parsed["JsonLd"] -split '\s*\|\s*')) {
            try { $ldList += ($p.Trim() | ConvertFrom-Json -ErrorAction Stop) } catch {}
        }
    }
    $ldNames = (@($ldList | ForEach-Object { [string]$_.name }) -join " ").Trim()
    $title = [string]$parsed["Title"]
    $directUrl = $StoreDefaults[$StoreKey].DirectUrl
    $isDirect = ($null -ne $directUrl -and ($Url.Split("#")[0] -eq $directUrl.Split("#")[0]))
    $identity = "$title $ldNames".Trim()
    $validModel = if ($IsSearch) { $true } else { Test-ValidPs5SlimDisc1Tb -TitleAndSpecs $identity -IsVerifiedDirect $isDirect -StoreKey $StoreKey }

    $priceEgp = $null
    foreach ($obj in $ldList) {
        foreach ($ro in @($obj.offers)) {
            $of = $ro; if ($ro -is [string]) { try { $of = $ro | ConvertFrom-Json -ErrorAction Stop } catch { $of = $null } }
            if ($of -and $null -ne $of.price) {
                $val = 0.0
                if ([double]::TryParse(([string]$of.price).Replace(",", "").Trim(), [System.Globalization.NumberStyles]::Any, [System.Globalization.CultureInfo]::InvariantCulture, [ref]$val)) {
                    if ($val -ge 20000 -and $val -le 120000) { $priceEgp = $val; break }
                }
            }
        }
        if ($null -ne $priceEgp) { break }
    }
    if ($null -eq $priceEgp) {
        $comb = "$($parsed['Price_Stock_Signals']) $($parsed['VisibleText'])"
        foreach ($m in [regex]::Matches($comb, '(?i)(?:egp|le)\s*([0-9]{2},[0-9]{3}(?:\.[0-9]{1,2})?)|([0-9]{2},[0-9]{3}(?:\.[0-9]{1,2})?)\s*(?:egp|le)')) {
            $raw = if ($m.Groups[1].Value) { $m.Groups[1].Value } else { $m.Groups[2].Value }
            $val = 0.0
            if ([double]::TryParse($raw.Replace(",", "").Trim(), [System.Globalization.NumberStyles]::Any, [System.Globalization.CultureInfo]::InvariantCulture, [ref]$val)) {
                if ($val -ge 25000 -and $val -le 90000) { $priceEgp = $val; break }
            }
        }
    }
    if ($null -ne $priceEgp -and $priceEgp -lt 30000.0) { $validModel = $false }

    $stockText = "$($parsed['Price_Stock_Signals']) $($parsed['VisibleText'])".ToLower()
    $ldAvail = ""
    foreach ($obj in $ldList) {
        foreach ($ro in @($obj.offers)) {
            $of = $ro; if ($ro -is [string]) { try { $of = $ro | ConvertFrom-Json -ErrorAction Stop } catch { $of = $null } }
            if ($of -and $of.availability) { $ldAvail += " " + ([string]$of.availability).ToLower() }
        }
    }

    $inStock = $false
    if ($validModel) {
        if ($IsSearch) {
            $inStock = [regex]::IsMatch($stockText, "only \d+ left in stock|get it by|add to cart")
        } elseif ($stockText.Contains("quantity not available") -or $stockText.Contains("notify me when available") -or $stockText.Contains("this device is out of stock") -or $stockText.Contains("currently unavailable")) {
            $inStock = $false
        } elseif ($ldAvail.Contains("outofstock") -or $ldAvail.Contains("soldout")) {
            $inStock = $false
        } elseif ($ldAvail.Contains("instock")) {
            $inStock = $true
        } elseif ($stockText.Contains("out of stock") -or $stockText.Contains("sold out") -or $stockText.Contains("notify me")) {
            $inStock = $false
        } elseif ($stockText.Contains("add to cart") -or $stockText.Contains("buy now") -or [regex]::IsMatch($stockText, "\bin stock\b")) {
            $inStock = $true
        }
    }

    $modelName = if ($ldNames) { $ldList[0].name } elseif ($title) { $title } else { $StoreDefaults[$StoreKey].Name }
    return @{
        reachable     = $true
        fetch_status  = "ok"
        valid_model   = $validModel
        in_stock      = $inStock
        price_egp     = $priceEgp
        model         = $modelName
        stock_channel = if ($inStock) { "Online / Alexandria Delivery" } else { "Out of stock" }
    }
}

if (-not (Test-Path $DraftFile) -or -not (Test-Path $StateFile)) {
    throw "Missing phase1_draft.json or state.json"
}

$Draft = Get-Content -Path $DraftFile -Raw -Encoding UTF8 | ConvertFrom-Json
$State = Get-Content -Path $StateFile -Raw -Encoding UTF8 | ConvertFrom-Json
$TodayCairo = (Get-Date).ToUniversalTime().AddHours(2).ToString("yyyy-MM-dd")

$recheckedStores = New-Object System.Collections.Generic.List[string]
$correctionsMade = New-Object System.Collections.Generic.List[string]
$blockedStores = New-Object System.Collections.Generic.List[string]
$newAdsFound = New-Object System.Collections.Generic.List[string]
$verifiedAlertsSent = New-Object System.Collections.Generic.List[string]
$alertsToSend = New-Object System.Collections.Generic.List[string]
$photoAlertsToSend = New-Object System.Collections.Generic.List[object]
$perfectDealCallItems = New-Object System.Collections.Generic.List[string]
$perfectDealCallStore = ""
$perfectDealCallerId = ""

$QnbPdfFriendlyNames = [ordered]@{
    "enfreeinstallment" = "QNB Free Installment Summary"
    "envodaf"           = "Vodafone Egypt"
    "endubaiphone"      = "Dubai Phone"
    "endream2000"       = "Dream 2000"
    "en2B"              = "2B Egypt"
    "enraya"            = "Raya Shop"
    "enbtech"           = "B.TECH"
    "enAmazon"          = "Amazon Egypt"
    "encairosales"      = "Cairo Sales"
    "enSwitchPlus"      = "Switch Plus"
    "enraneenn"         = "Raneen"
    "enpaymo"           = "QNB & Paymob (Miami Center & Partners)"
    "enabdelazizstores" = "Abdelaziz Stores"
    "enMobilaty"        = "Mobilaty"
}

$prevPdfHashes = [ordered]@{}
if ($State.seen_offers -and $State.seen_offers.qnb_pdf_hashes) {
    foreach ($hp in $State.seen_offers.qnb_pdf_hashes.PSObject.Properties) {
        $prevPdfHashes[$hp.Name] = ([string]$hp.Value).ToUpperInvariant()
    }
}
$pdfSeededFirstTime = ($prevPdfHashes.Count -eq 0)
if ($Draft.qnb_pdf_hashes) {
    foreach ($dp in $Draft.qnb_pdf_hashes.PSObject.Properties) {
        $pdfKey = $dp.Name
        $newHash = ([string]$dp.Value).ToUpperInvariant()
        if (-not $newHash) { continue }
        $pdfUrl = "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/$pdfKey"
        if ($Draft.qnb_pdf_meta -and $Draft.qnb_pdf_meta.$pdfKey -and $Draft.qnb_pdf_meta.$pdfKey.url) {
            $pdfUrl = [string]$Draft.qnb_pdf_meta.$pdfKey.url
        }
        if ($pdfSeededFirstTime) {
            $prevPdfHashes[$pdfKey] = $newHash
        } elseif ($prevPdfHashes.Contains($pdfKey) -and $prevPdfHashes[$pdfKey] -ne $newHash) {
            $verifyPath = Join-Path $PdfDir "${pdfKey}_p2verify.pdf"
            $ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            $code = (& $CurlExe -sSL --max-time 15 -A $ua -w "%{http_code}" -o $verifyPath $pdfUrl 2>$null)
            $confirmedChanged = $false
            if ($code -eq "200" -and (Test-ValidPdfFile -Path $verifyPath)) {
                $p2Hash = (Get-FileHash -Path $verifyPath -Algorithm SHA256).Hash.ToUpperInvariant()
                if ($p2Hash -eq $newHash -or $p2Hash -ne $prevPdfHashes[$pdfKey]) {
                    $newHash = $p2Hash
                    $confirmedChanged = $true
                }
            } else {
                $confirmedChanged = $false
            }
            if (Test-Path $verifyPath) { Remove-Item -Path $verifyPath -Force -ErrorAction SilentlyContinue }
            if ($confirmedChanged) {
                $friendly = if ($QnbPdfFriendlyNames.Contains($pdfKey)) { $QnbPdfFriendlyNames[$pdfKey] } else { $pdfKey }
                $alertsToSend.Add((
                    "<b>QNB BANK FLYER UPDATED!</b>`n" +
                    "<b>Flyer:</b> $(Escape-HtmlText $friendly)`n" +
                    "QNB just replaced this official installment flyer on their website. Tap the link below to check if new 18/24-month 0% offers are live (even if the flyer is a scanned image).`n" +
                    "<b>Direct QNB Link:</b> $pdfUrl"
                ))
                $verifiedAlertsSent.Add("QNB Flyer Updated: $friendly")
                $prevPdfHashes[$pdfKey] = $newHash
            }
        } else {
            $prevPdfHashes[$pdfKey] = $newHash
        }
    }
}

$prevKnownDocLinks = New-Object System.Collections.Generic.HashSet[string]
if ($State.seen_offers -and $State.seen_offers.qnb_known_doc_links) {
    foreach ($lu in @($State.seen_offers.qnb_known_doc_links)) {
        $slu = ([string]$lu).Trim()
        if ($slu) { $null = $prevKnownDocLinks.Add($slu) }
    }
}
$docLinksSeededFirstTime = ($prevKnownDocLinks.Count -eq 0)
if ($Draft.qnb_all_doc_links) {
    foreach ($du in @($Draft.qnb_all_doc_links)) {
        $sdu = ([string]$du).Trim()
        if (-not $sdu) { continue }
        if ($docLinksSeededFirstTime) {
            $null = $prevKnownDocLinks.Add($sdu)
        } elseif ($prevKnownDocLinks.Add($sdu)) {
            $alertsToSend.Add((
                "<b>NEW QNB INSTALLMENT PARTNER LINK ADDED!</b>`n" +
                "QNB just added a new flyer link to their Free Installments page. Tap below to see if it's a new store with 18/24-month 0% plans:`n" +
                "<b>Link:</b> $sdu"
            ))
            $verifiedAlertsSent.Add("New QNB Partner Link: $sdu")
        }
    }
}

# 1. Audit QNB Offers (Prune expired, verify tenures in 18/24)
$qualNov = New-Object System.Collections.Generic.List[string]
$qualDec = New-Object System.Collections.Generic.List[string]
$nonQual = New-Object System.Collections.Generic.List[string]
$activeQnb = @{}

$prevDecSet = New-Object System.Collections.Generic.HashSet[string]
foreach ($r in @($State.seen_offers.qnb_dec_2026_18_24m)) { $null = $prevDecSet.Add([string]$r) }

foreach ($raw in @($Draft.qnb_offers.qnb_nov_2026_18_24m)) {
    $parts = ([string]$raw).Split(":")
    if ($parts.Count -lt 3) { continue }
    $mk = $parts[0].Trim(); $exp = $parts[1].Trim()
    $tens = @($parts[2] -split "," | ForEach-Object { [int]$_.Trim() } | Where-Object { $_ -in @(18, 24) })
    if ($tens.Count -eq 0 -or ($exp -ne "unknown" -and $exp -lt $TodayCairo)) {
        $correctionsMade.Add("Removed invalid or expired QNB Nov offer: $raw")
        continue
    }
    $cleanStr = "${mk}:${exp}:$(($tens -join ','))"
    $qualNov.Add($cleanStr)
    $activeQnb[$mk] = @{ expiry = $exp; tenures = $tens }
}

foreach ($raw in @($Draft.qnb_offers.qnb_dec_2026_18_24m)) {
    $parts = ([string]$raw).Split(":")
    if ($parts.Count -lt 3) { continue }
    $mk = $parts[0].Trim(); $exp = $parts[1].Trim()
    $tens = @($parts[2] -split "," | ForEach-Object { [int]$_.Trim() } | Where-Object { $_ -in @(18, 24) })
    if ($tens.Count -eq 0 -or ($exp -ne "unknown" -and $exp -lt $TodayCairo)) {
        $correctionsMade.Add("Removed invalid or expired QNB Dec offer: $raw")
        continue
    }
    $cleanStr = "${mk}:${exp}:$(($tens -join ','))"
    $qualDec.Add($cleanStr)
    $activeQnb[$mk] = @{ expiry = $exp; tenures = $tens }
    if (-not $prevDecSet.Contains($cleanStr)) {
        $label = if ($StoreDefaults.Contains($mk)) { $StoreDefaults[$mk].Name } else { $mk }
        $tLabel = ($tens -join "/") + "M"
        $alertsToSend.Add("<b>NEW QNB DEC 2026 TRIPLE ZERO OFFER</b>`n<b>Store:</b> $(Escape-HtmlText $label)`n<b>Tenure:</b> $tLabel (0% Interest, 0% Admin Fee, 0% Down)`n<b>Expiry:</b> $exp")
    }
}

foreach ($raw in @($Draft.qnb_offers.qnb_dec_2026_non_qualifying)) {
    $parts = ([string]$raw).Split(":")
    if ($parts.Count -ge 3 -and ($parts[1] -eq "unknown" -or $parts[1] -ge $TodayCairo)) {
        $nonQual.Add([string]$raw)
    }
}

# Check new QNB Dec news headlines
$prevNewsSet = New-Object System.Collections.Generic.HashSet[string]
foreach ($n in @($State.seen_offers.qnb_news_alerts)) {
    if ($n -is [string] -and $n.StartsWith("http")) { $null = $prevNewsSet.Add([string]$n) }
}
$updatedNews = New-Object System.Collections.Generic.List[string]
foreach ($n in $prevNewsSet) { $updatedNews.Add($n) }
foreach ($nUrl in @($Draft.qnb_offers.qnb_news_alerts)) {
    $nu = if ($nUrl -is [string]) { $nUrl.Trim() } else { "" }
    if ($nu -and $nu.StartsWith("http") -and (-not $prevNewsSet.Contains($nu))) {
        $null = $prevNewsSet.Add($nu)
        $updatedNews.Add($nu)
        $alertsToSend.Add("<b>QNB DECEMBER OFFER NEWS HEADS-UP</b>`n<b>Link:</b> $nu")
    }
}

$sentFullOrOfferToday = $false

# 1b. Audit NBE Offers (when enable_nbe_monitoring is true in monitor_config.json)
$nbeQualDec = New-Object System.Collections.Generic.List[string]
$nbeNonQual = New-Object System.Collections.Generic.List[string]
$activeNbe = @{}
$prevNbePageHashes = [ordered]@{}
$updatedNbeNews = New-Object System.Collections.Generic.List[string]
$nbePortalUrls = @{
    "nbe_monthly"  = "https://www.nbe.com.eg/NBE/E/#/EN/ProductCategory?inParams=%7B%22CategoryID%22%3A%22MonthlyOffers%22%7D"
    "nbe_seasonal" = "https://www.nbe.com.eg/NBE/E/#/EN/ProductCategory?inParams=%7B%22CategoryID%22%3A%22BlackFridayOffers%22%7D"
}
$nbePortalLabels = @{
    "nbe_monthly"  = "NBE Monthly Offers"
    "nbe_seasonal" = "NBE Seasonal Offers"
}

if ($EnableNbe -and $Draft.PSObject.Properties["nbe_enabled"] -and $Draft.nbe_enabled -eq $true -and $Draft.PSObject.Properties["nbe_offers"]) {
    if ($State.seen_offers -and $State.seen_offers.PSObject.Properties["nbe_page_hashes"] -and $State.seen_offers.nbe_page_hashes) {
        foreach ($nhp in $State.seen_offers.nbe_page_hashes.PSObject.Properties) {
            $prevNbePageHashes[$nhp.Name] = ([string]$nhp.Value).ToUpperInvariant()
        }
    }
    $nbeHashesSeededFirst = ($prevNbePageHashes.Count -eq 0)
    if ($Draft.nbe_offers.PSObject.Properties["nbe_page_hashes"] -and $Draft.nbe_offers.nbe_page_hashes) {
        foreach ($dp in $Draft.nbe_offers.nbe_page_hashes.PSObject.Properties) {
            $pk = $dp.Name
            $newH = ([string]$dp.Value).ToUpperInvariant()
            if (-not $newH) { continue }
            if ($nbeHashesSeededFirst) {
                $prevNbePageHashes[$pk] = $newH
            } elseif ($prevNbePageHashes.Contains($pk) -and $prevNbePageHashes[$pk] -ne $newH) {
                $pUrl = if ($nbePortalUrls.ContainsKey($pk)) { $nbePortalUrls[$pk] } else { $nbePortalUrls["nbe_monthly"] }
                $pLabel = if ($nbePortalLabels.ContainsKey($pk)) { $nbePortalLabels[$pk] } else { $pk }
                $alertsToSend.Add((
                    "<b>NBE BANK OFFERS PAGE UPDATED!</b>`n" +
                    "<b>Page:</b> $(Escape-HtmlText $pLabel)`n" +
                    "National Bank of Egypt just updated its tracked merchant table. Tap below to check the latest 18/24-month 0% offers:`n" +
                    "<b>Direct NBE Link:</b> $pUrl"
                ))
                $verifiedAlertsSent.Add("NBE Offers Page Updated: $pLabel")
                $prevNbePageHashes[$pk] = $newH
            } else {
                $prevNbePageHashes[$pk] = $newH
            }
        }
    }

    $prevNbeDecSet = New-Object System.Collections.Generic.HashSet[string]
    if ($State.seen_offers -and $State.seen_offers.PSObject.Properties["nbe_dec_2026_18_24m"] -and $State.seen_offers.nbe_dec_2026_18_24m) {
        foreach ($r in @($State.seen_offers.nbe_dec_2026_18_24m)) { $null = $prevNbeDecSet.Add([string]$r) }
    }
    foreach ($raw in @($Draft.nbe_offers.nbe_dec_2026_18_24m)) {
        $parts = ([string]$raw).Split(":")
        if ($parts.Count -lt 3) { continue }
        $mk = $parts[0].Trim(); $exp = $parts[1].Trim()
        $tens = @($parts[2] -split "," | ForEach-Object { [int]$_.Trim() } | Where-Object { $_ -in @(18, 24) })
        if ($tens.Count -eq 0 -or ($exp -ne "unknown" -and $exp -lt $TodayCairo)) {
            $correctionsMade.Add("Removed invalid or expired NBE Dec offer: $raw")
            continue
        }
        $cleanStr = "${mk}:${exp}:$(($tens -join ','))"
        $nbeQualDec.Add($cleanStr)
        $chan = ""
        if ($Draft.nbe_offers.PSObject.Properties["nbe_channels"] -and $Draft.nbe_offers.nbe_channels -and $Draft.nbe_offers.nbe_channels.PSObject.Properties[$mk]) {
            $chan = [string]$Draft.nbe_offers.nbe_channels.$mk
        }
        $activeNbe[$mk] = @{ expiry = $exp; tenures = $tens; channel = $chan }
        if (-not $prevNbeDecSet.Contains($cleanStr)) {
            $label = if ($StoreDefaults.Contains($mk)) { $StoreDefaults[$mk].Name } else { $mk }
            $tLabel = ($tens -join "/") + "M"
            $alertsToSend.Add("<b>NEW NBE DEC 2026 TRIPLE ZERO OFFER</b>`n<b>Store:</b> $(Escape-HtmlText $label)`n<b>Tenure:</b> $tLabel (0% Interest, 0% Admin Fee, 0% Down)`n<b>Expiry:</b> $exp")
            $verifiedAlertsSent.Add("New NBE Offer: $label ($tLabel)")
        }
    }

    foreach ($raw in @($Draft.nbe_offers.nbe_dec_2026_non_qualifying)) {
        $parts = ([string]$raw).Split(":")
        if ($parts.Count -ge 3 -and ($parts[1] -eq "unknown" -or $parts[1] -ge $TodayCairo)) {
            if (-not $activeNbe.ContainsKey($parts[0].Trim())) {
                $nbeNonQual.Add([string]$raw)
            }
        }
    }

    $prevNbeNewsSet = New-Object System.Collections.Generic.HashSet[string]
    if ($State.seen_offers -and $State.seen_offers.PSObject.Properties["nbe_news_alerts"] -and $State.seen_offers.nbe_news_alerts) {
        foreach ($n in @($State.seen_offers.nbe_news_alerts)) {
            if ($n -is [string] -and $n.StartsWith("http")) { $null = $prevNbeNewsSet.Add([string]$n) }
        }
    }
    foreach ($n in $prevNbeNewsSet) { $updatedNbeNews.Add($n) }
    foreach ($nUrl in @($Draft.nbe_offers.nbe_news_alerts)) {
        $nu = if ($nUrl -is [string]) { $nUrl.Trim() } else { "" }
        if ($nu -and $nu.StartsWith("http") -and (-not $prevNbeNewsSet.Contains($nu))) {
            $null = $prevNbeNewsSet.Add($nu)
            $updatedNbeNews.Add($nu)
            $alertsToSend.Add("<b>NBE DECEMBER OFFER NEWS HEADS-UP</b>`n<b>Link:</b> $nu")
        }
    }
}

# 2. Independently Audit All 15 Stores (with Live Re-Fetch for every IN STOCK / flipped / price-changed / new-ad store)
foreach ($storeKey in $StoreDefaults.Keys) {
    $cfg = $StoreDefaults[$storeKey]
    $p1 = $Draft.stores.$storeKey
    $prevProp = if ($State -and $State.seen_stock) { $State.seen_stock.PSObject.Properties[$storeKey] } else { $null }
    $prev = if ($prevProp) { $prevProp.Value } else { $null }

    $finalModel = if ($p1 -and $p1.model) { [string]$p1.model } elseif ($prev -and $prev.model) { [string]$prev.model } else { "No PS5 Slim Disc 1TB listed" }
    $finalPrice = if ($p1 -and $null -ne $p1.price_egp) { [double]$p1.price_egp } elseif ($prev -and $null -ne $prev.price_egp) { [double]$prev.price_egp } else { $null }
    $finalInStock = if ($p1) { [bool]$p1.in_stock } else { $false }
    $finalUrl = if ($p1 -and $p1.url) { [string]$p1.url } elseif ($prev -and $prev.url) { [string]$prev.url } else { $null }
    $finalChannel = if ($p1 -and $p1.stock_channel) { [string]$p1.stock_channel } else { "Out of stock" }
    $isNewAd = if ($p1) { [bool]$p1.is_new_ad } else { $false }
    $fetchStatus = if ($p1 -and $p1.fetch_status) { [string]$p1.fetch_status } else { "error" }

    if ($fetchStatus -eq "blocked") {
        $blockedStores.Add($storeKey)
        if ($prev) {
            if ([bool]$prev.in_stock -ne $finalInStock) {
                $correctionsMade.Add("$($cfg.Name): prevented false stock flip while store blocked (kept $(if ($prev.in_stock) {'IN STOCK'} else {'Out of stock'}))")
            }
            $finalInStock = [bool]$prev.in_stock
            $finalPrice = if ($null -ne $prev.price_egp) { [double]$prev.price_egp } else { $null }
            $finalModel = if ($prev.model) { [string]$prev.model } else { $finalModel }
            $finalUrl = if ($prev.url) { [string]$prev.url } else { $finalUrl }
        }
    } else {
        $oldIn = if ($prev) { [bool]$prev.in_stock } else { $false }
        $oldPrice = if ($prev -and $null -ne $prev.price_egp) { [double]$prev.price_egp } else { $null }
        $priceChanged = ($null -ne $oldPrice -and $null -ne $finalPrice -and [Math]::Abs($oldPrice - $finalPrice) -ge 1.0)
        $stockFlipped = ($null -ne $prev) -and ($oldIn -ne $finalInStock)
        $hasQnb = $activeQnb.ContainsKey($storeKey)
        $hasNbe = ($EnableNbe -and $activeNbe.ContainsKey($storeKey))
        $needsRecheck = ($finalInStock -or $stockFlipped -or $priceChanged -or $isNewAd -or (($hasQnb -or $hasNbe) -and $null -ne $finalUrl -and $finalPrice -ge 30000))

        if ($needsRecheck -and $finalUrl) {
            $recheckedStores.Add($storeKey)
            $useSearch = $false
            $recheckTarget = $finalUrl
            $p2 = Invoke-LiveSingleUrlRecheck -StoreKey $storeKey -Url $recheckTarget -IsSearch $false

            if ((-not $p2.reachable -or $p2.fetch_status -eq "blocked") -and $storeKey -eq "noon_eg") {
                $useSearch = $true
                $recheckTarget = $cfg.SearchUrl
                $p2 = Invoke-LiveSingleUrlRecheck -StoreKey $storeKey -Url $recheckTarget -IsSearch $true
            }

            if (-not $p2.reachable -or $p2.fetch_status -eq "blocked") {
                $blockedStores.Add($storeKey)
                if ($prev -and ($stockFlipped -or $priceChanged)) {
                    $correctionsMade.Add("$($cfg.Name): Phase 2 live recheck blocked; preserved previous verified status")
                    $finalInStock = $oldIn
                    $finalPrice = $oldPrice
                    $finalModel = if ($prev.model) { [string]$prev.model } else { $finalModel }
                    $finalUrl = if ($prev.url) { [string]$prev.url } else { $finalUrl }
                }
            } else {
                if ($p2.in_stock -and ((-not $p2.valid_model) -or $null -eq $p2.price_egp -or $p2.price_egp -lt 30000 -or $p2.price_egp -gt 120000)) {
                    $p2.in_stock = $false
                    $correctionsMade.Add("$($cfg.Name): rejected invalid model or price ($($p2.price_egp)) claimed in stock")
                }
                if ($finalInStock -ne [bool]$p2.in_stock) {
                    $correctionsMade.Add("$($cfg.Name): Phase 2 corrected stock from $(if ($finalInStock) {'IN STOCK'} else {'Out of stock'}) to $(if ($p2.in_stock) {'IN STOCK'} else {'Out of stock'})")
                    $finalInStock = [bool]$p2.in_stock
                    $finalChannel = $p2.stock_channel
                }
                if ($null -ne $p2.price_egp -and $p2.price_egp -ge 30000 -and $p2.price_egp -le 120000 -and ($null -eq $finalPrice -or [Math]::Abs($finalPrice - [double]$p2.price_egp) -ge 1.0)) {
                    $correctionsMade.Add("$($cfg.Name): Phase 2 corrected price from $finalPrice to $($p2.price_egp)")
                    $finalPrice = [double]$p2.price_egp
                }
                if ($p2.model -and (-not $useSearch)) { $finalModel = [string]$p2.model }
                if ($isNewAd -and $p2.valid_model) { $newAdsFound.Add("$($cfg.Name): $finalUrl") }
            }
        }
    }

    # Evaluate alerts for this store using Phase 2 verified values
    $lastAlertKey = if ($prev -and $prev.PSObject.Properties["last_alerted_key"]) { $prev.last_alerted_key } else { $null }
    $nbeLastAlertKey = if ($prev -and $prev.PSObject.Properties["nbe_last_alerted_key"]) { $prev.nbe_last_alerted_key } else { $null }
    $earlyAlertKey = if ($prev -and $prev.PSObject.Properties["early_stock_alerted_key"]) { $prev.early_stock_alerted_key } else { $null }
    $prevLowest = if ($prev -and $null -ne $prev.lowest_seen_price_egp) { [double]$prev.lowest_seen_price_egp } else { $null }
    $lastDropAlerted = if ($prev -and $prev.PSObject.Properties["last_price_drop_alerted_egp"]) { $prev.last_price_drop_alerted_egp } else { $null }
    $newLowest = $prevLowest

    $matchedOffer = $null
    if ($finalInStock -and $null -ne $finalPrice -and $finalPrice -ge 30000 -and $activeQnb.ContainsKey($storeKey)) {
        $q = $activeQnb[$storeKey]
        foreach ($tenure in @(24, 18)) {
            if ($q.tenures -contains $tenure) {
                $monthly = [Math]::Round($finalPrice / $tenure, 2)
                if ($monthly -lt 3000.0) {
                    $matchedOffer = @{ tenure = $tenure; monthly = $monthly; expiry = $q.expiry }
                    break
                }
            }
        }
    }

    $nbeMatchedOffer = $null
    if ($EnableNbe -and $finalInStock -and $null -ne $finalPrice -and $finalPrice -ge 30000 -and $activeNbe.ContainsKey($storeKey)) {
        $nb = $activeNbe[$storeKey]
        foreach ($tenure in @(24, 18)) {
            if ($nb.tenures -contains $tenure) {
                $monthly = [Math]::Round($finalPrice / $tenure, 2)
                if ($monthly -lt 3000.0) {
                    $nbeMatchedOffer = @{ tenure = $tenure; monthly = $monthly; expiry = $nb.expiry; channel = $nb.channel }
                    break
                }
            }
        }
    }

    if ($matchedOffer) {
        $ak = "${storeKey}:$([int]$finalPrice):$($matchedOffer.tenure)"
        if ($ak -ne $lastAlertKey) {
            $lastAlertKey = $ak
            $sentFullOrOfferToday = $true
            $priceFmt = $finalPrice.ToString("N0", [System.Globalization.CultureInfo]::InvariantCulture)
            $moFmt = $matchedOffer.monthly.ToString("N2", [System.Globalization.CultureInfo]::InvariantCulture)
            $branchReminder = ""
            if ($storeKey -eq "dubai_phone") {
                $branchReminder = "`n4. Dubai Phone reminder: 18/24M QNB works in branches only (online is 6M max) — call 15254 to confirm Alexandria branch stock first."
            } elseif ($storeKey -eq "raneen") {
                $branchReminder = "`n4. Raneen reminder: QNB 18M works in branches only — call 16113 to confirm Alexandria branch stock first."
            }
            $fullCaption = (
                "<b>PS5 SLIM DISC 1TB IN STOCK + QNB TRIPLE ZERO</b>`n" +
                "<b>Store:</b> $(Escape-HtmlText $cfg.Name)`n" +
                "<b>Availability:</b> $(Escape-HtmlText $finalChannel)`n" +
                "<b>Model:</b> $(Escape-HtmlText $finalModel)`n" +
                "<b>Price:</b> $priceFmt EGP`n" +
                "<b>QNB Tenure:</b> $($matchedOffer.tenure) months (0% Interest, 0% Admin Fee, 0% Down)`n" +
                "<b>Monthly Payment:</b> $moFmt EGP/month`n" +
                "<b>Offer Expiry:</b> $($matchedOffer.expiry)`n" +
                "<b>Product URL:</b> $finalUrl`n`n" +
                "<b>Quick Buy Checklist:</b>`n" +
                "1. Confirm the box says brand-new PS5 Slim Disc (CD) 1TB (not Digital or 825GB).`n" +
                "2. Pay with your QNB Visa Platinum (QNB First) credit card.`n" +
                "3. Confirm 0% interest &amp; 0% admin fee at checkout (or send the SMS code to 1177 if required)." +
                $branchReminder
            )
            $photoAlertsToSend.Add(@{ StoreKey = $storeKey; StoreName = $cfg.Name; Url = $finalUrl; Caption = $fullCaption })
            $verifiedAlertsSent.Add("Full Match (QNB): $($cfg.Name) ($priceFmt EGP, $($matchedOffer.tenure)M)")
            $perfectDealCallItems.Add("$($cfg.Name) at $([int]$finalPrice) pounds with QNB $($matchedOffer.tenure) months zero fees, $([Math]::Round($matchedOffer.monthly)) pounds per month")
            if (-not $perfectDealCallStore) { $perfectDealCallStore = $cfg.Name }
            if (-not $perfectDealCallerId) {
                $perfectDealCallerId = Format-SipDealCallerId -StoreName $cfg.Name -PriceEgp $finalPrice -BankLabel "QNB" -Tenure $matchedOffer.tenure
            }
        }
    }

    if ($nbeMatchedOffer) {
        $nak = "nbe:${storeKey}:$([int]$finalPrice):$($nbeMatchedOffer.tenure)"
        if ($nak -ne $nbeLastAlertKey) {
            $nbeLastAlertKey = $nak
            $sentFullOrOfferToday = $true
            $priceFmt = $finalPrice.ToString("N0", [System.Globalization.CultureInfo]::InvariantCulture)
            $moFmt = $nbeMatchedOffer.monthly.ToString("N2", [System.Globalization.CultureInfo]::InvariantCulture)
            $nbeBranchNote = ""
            if ($nbeMatchedOffer.channel -match "(?i)branch" -and (-not ($nbeMatchedOffer.channel -match "(?i)online"))) {
                $nbeBranchNote = "`n4. Branch reminder: NBE lists this offer for branches only — call the store to confirm Alexandria branch stock first."
            }
            $nbeCaption = (
                "<b>PS5 SLIM DISC 1TB IN STOCK + NBE TRIPLE ZERO</b>`n" +
                "<b>Store:</b> $(Escape-HtmlText $cfg.Name)`n" +
                "<b>Availability:</b> $(Escape-HtmlText $finalChannel)`n" +
                "<b>Model:</b> $(Escape-HtmlText $finalModel)`n" +
                "<b>Price:</b> $priceFmt EGP`n" +
                "<b>NBE Tenure:</b> $($nbeMatchedOffer.tenure) months (0% Interest, 0% Admin Fee, 0% Down)`n" +
                "<b>Monthly Payment:</b> $moFmt EGP/month`n" +
                "<b>Offer Expiry:</b> $($nbeMatchedOffer.expiry)`n" +
                "<b>Product URL:</b> $finalUrl`n`n" +
                "<b>Quick Buy Checklist:</b>`n" +
                "1. Confirm the box says brand-new PS5 Slim Disc (CD) 1TB (not Digital or 825GB).`n" +
                "2. Pay with an eligible National Bank of Egypt (NBE) credit card.`n" +
                "3. Ask for NBE Ahly Installments (0% interest &amp; 0% admin fee) before paying (or verify via 19623)." +
                $nbeBranchNote
            )
            $photoAlertsToSend.Add(@{ StoreKey = $storeKey; StoreName = $cfg.Name; Url = $finalUrl; Caption = $nbeCaption })
            $verifiedAlertsSent.Add("Full Match (NBE): $($cfg.Name) ($priceFmt EGP, $($nbeMatchedOffer.tenure)M)")
            $perfectDealCallItems.Add("$($cfg.Name) at $([int]$finalPrice) pounds with NBE $($nbeMatchedOffer.tenure) months zero fees, $([Math]::Round($nbeMatchedOffer.monthly)) pounds per month")
            if (-not $perfectDealCallStore) { $perfectDealCallStore = $cfg.Name }
            if (-not $perfectDealCallerId) {
                $perfectDealCallerId = Format-SipDealCallerId -StoreName $cfg.Name -PriceEgp $finalPrice -BankLabel "NBE" -Tenure $nbeMatchedOffer.tenure
            }
        }
    }

    if ((-not $matchedOffer) -and (-not $nbeMatchedOffer) -and $finalInStock -and $null -ne $finalPrice -and $finalPrice -ge 30000 -and $finalPrice -lt 54000) {
        $ek = "${storeKey}:$([int]$finalPrice)"
        if ($ek -ne $earlyAlertKey) {
            $earlyAlertKey = $ek
            $priceFmt = $finalPrice.ToString("N0", [System.Globalization.CultureInfo]::InvariantCulture)
            $est18 = [Math]::Round($finalPrice / 18.0).ToString("N0", [System.Globalization.CultureInfo]::InvariantCulture)
            $est24 = [Math]::Round($finalPrice / 24.0).ToString("N0", [System.Globalization.CultureInfo]::InvariantCulture)
            $bankTag = if ($EnableNbe) { "QNB/NBE" } else { "QNB" }
            $alertsToSend.Add((
                "<b>EARLY STOCK HEADS-UP (Pending $bankTag 18/24M Offer)</b>`n" +
                "<b>Store:</b> $(Escape-HtmlText $cfg.Name)`n" +
                "<b>Availability:</b> $(Escape-HtmlText $finalChannel)`n" +
                "<b>Model:</b> $(Escape-HtmlText $finalModel)`n" +
                "<b>Price:</b> $priceFmt EGP (under 54,000 EGP)`n" +
                "<b>If $bankTag adds 18M/24M:</b> $est18 EGP/mo (18M) or $est24 EGP/mo (24M)`n" +
                "<b>Product URL:</b> $finalUrl"
            ))
            $verifiedAlertsSent.Add("Early Stock: $($cfg.Name) ($priceFmt EGP)")
        }
    }

    if ($finalInStock -and $null -ne $finalPrice -and $finalPrice -ge 30000) {
        if ($null -ne $prevLowest -and ($prevLowest - $finalPrice) -ge 2000.0 -and $lastDropAlerted -ne [int]$finalPrice) {
            $lastDropAlerted = [int]$finalPrice
            $sav = ($prevLowest - $finalPrice).ToString("N0", [System.Globalization.CultureInfo]::InvariantCulture)
            $newFmt = $finalPrice.ToString("N0", [System.Globalization.CultureInfo]::InvariantCulture)
            $oldFmt = $prevLowest.ToString("N0", [System.Globalization.CultureInfo]::InvariantCulture)
            $dropCaption = (
                "<b>BIG PRICE DROP ALERT (-$sav EGP)</b>`n" +
                "<b>Store:</b> $(Escape-HtmlText $cfg.Name)`n" +
                "<b>Model:</b> $(Escape-HtmlText $finalModel)`n" +
                "<b>Previous Lowest:</b> $oldFmt EGP`n" +
                "<b>New Price:</b> $newFmt EGP`n" +
                "<b>Product URL:</b> $finalUrl"
            )
            $photoAlertsToSend.Add(@{ StoreKey = $storeKey; StoreName = $cfg.Name; Url = $finalUrl; Caption = $dropCaption })
            $verifiedAlertsSent.Add("Price Drop: $($cfg.Name) (-$sav EGP)")
        }
        $newLowest = if ($null -ne $prevLowest) { [Math]::Min($prevLowest, $finalPrice) } else { $finalPrice }
    }

    $State.seen_stock | Add-Member -NotePropertyName $storeKey -NotePropertyValue ([ordered]@{
        model                       = $finalModel
        price_egp                   = $finalPrice
        url                         = $finalUrl
        lowest_seen_price_egp       = $newLowest
        last_price_drop_alerted_egp = $lastDropAlerted
        in_stock                    = $finalInStock
        last_alerted_key            = $lastAlertKey
        nbe_last_alerted_key        = $nbeLastAlertKey
        early_stock_alerted_key     = $earlyAlertKey
    }) -Force
}

# 3. 3-Strike Per-Store Failure Watchdog ("Store Changed Its Website" Early Warning)
$failCounts = [ordered]@{}
if ($State.consecutive_store_failures) {
    foreach ($fp in $State.consecutive_store_failures.PSObject.Properties) {
        $failCounts[$fp.Name] = [int]$fp.Value
    }
}
$failAlertDates = [ordered]@{}
if ($State.store_failure_alerted_date) {
    foreach ($dp in $State.store_failure_alerted_date.PSObject.Properties) {
        $failAlertDates[$dp.Name] = [string]$dp.Value
    }
}
$storeFailureWarnings = New-Object System.Collections.Generic.List[string]
foreach ($sk in $StoreDefaults.Keys) {
    if ($blockedStores.Contains($sk)) {
        $cur = if ($failCounts.Contains($sk)) { [int]$failCounts[$sk] } else { 0 }
        $newCount = $cur + 1
        $failCounts[$sk] = $newCount
        $lastSentDate = if ($failAlertDates.Contains($sk)) { [string]$failAlertDates[$sk] } else { "" }
        if ($newCount -ge 3 -and $lastSentDate -ne $TodayCairo) {
            $failAlertDates[$sk] = $TodayCairo
            $storeFailureWarnings.Add("- $($StoreDefaults[$sk].Name) could not be checked $newCount times in a row (the store may have changed its website or temporarily blocked automated checks).")
        }
    } else {
        $failCounts[$sk] = 0
    }
}
if ($storeFailureWarnings.Count -gt 0) {
    $alertsToSend.Add((
        "<b>Store Website Check Warning</b>`n" +
        ($storeFailureWarnings -join "`n") + "`n" +
        "I'll keep retrying automatically and keeping the last confirmed status safe until it loads normally again."
    ))
    $verifiedAlertsSent.Add("Store Failure Watchdog ($($storeFailureWarnings.Count) store(s))")
}

if ($State.pending_github_alert -eq $true) {
    $summaryTxt = if ($State.last_github_alert_summary) { [string]$State.last_github_alert_summary } else { "Online backup alert checked from home." }
    $alertsToSend.Add("<b>Laptop Verification of Online Alert</b>`n$(Escape-HtmlText $summaryTxt)`nDouble-checked directly from home.")
    $verifiedAlertsSent.Add("Confirmed pending online alert")
}

foreach ($pa in $photoAlertsToSend) {
    $shotPath = Invoke-CaptureProofScreenshot -Url $pa.Url -StoreKey $pa.StoreKey
    $null = Send-VerifiedTelegramPhoto -PhotoPath $shotPath -CaptionHtml $pa.Caption -StoreName $pa.StoreName
}

if ($alertsToSend.Count -gt 0) {
    $combined = ($alertsToSend -join "`n`n---`n`n")
    $null = Send-VerifiedTelegram -MessageHtml $combined
}

if ($perfectDealCallItems.Count -gt 0) {
    $isMutedNow = $false
    if ($State.PSObject.Properties["call_alerts_muted_until_utc"] -and $State.call_alerts_muted_until_utc) {
        try {
            $muteDt = [DateTimeOffset]::Parse([string]$State.call_alerts_muted_until_utc).ToUniversalTime()
            if ([DateTimeOffset]::UtcNow -lt $muteDt) { $isMutedNow = $true }
        } catch {}
    }
    if ($isMutedNow) {
        Write-Host "Notice: Deal phone calls are currently muted until $($State.call_alerts_muted_until_utc); skipping voice call."
    } else {
        $callText = "Perfect PS5 deal found! " + ($perfectDealCallItems -join ". Also ") + ". Open your PS5 Telegram chat now."
        $sipOk = $false
        if (Test-Path $SendSipCallScript) {
            $sipLabel = if ($perfectDealCallerId) { $perfectDealCallerId } elseif ($perfectDealCallStore) { "PS5 DEAL - $perfectDealCallStore" } else { "PS5 PERFECT DEAL" }
            $spokenCall = "Good day, Sir. This is Jarvis. " + $callText
            $openingCall = "Greet Sir briefly as J.A.R.V.I.S. (always call him Sir, never Aly) and announce this confirmed PlayStation 5 deal clearly, then ask if he would like more details or the link on Telegram: $callText"
            try {
                & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $SendSipCallScript -DisplayName $sipLabel -SpokenText $spokenCall -OpeningPrompt $openingCall -RingSeconds 28 -MaxAttempts 3 -RetryDelaySeconds 15 -MaxCallSeconds 240
                if ($LASTEXITCODE -eq 0) { $sipOk = $true }
            } catch {
                Write-Host "WARNING: Direct SIP call script failed: $_"
            }
        }
        if (-not $sipOk) {
            $null = Invoke-CallMeBotAlert -MessageText $callText
        }
    }
}

function New-SortedUniqueList {
    param([object]$Items)
    $set = New-Object System.Collections.Generic.HashSet[string]
    if ($null -ne $Items) {
        foreach ($x in $Items) {
            $s = [string]$x
            if ($s) { $null = $set.Add($s) }
        }
    }
    $arr = New-Object string[] $set.Count
    $set.CopyTo($arr)
    [Array]::Sort($arr)
    $list = New-Object System.Collections.Generic.List[string]
    foreach ($a in $arr) { $list.Add($a) }
    return ,$list
}

$auditObj = [ordered]@{
    phase2_passed        = $true
    audited_at_utc       = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    stores_rechecked     = (New-SortedUniqueList $recheckedStores)
    corrections_made     = (New-SortedUniqueList $correctionsMade)
    blocked_stores       = (New-SortedUniqueList $blockedStores)
    new_ads_found        = (New-SortedUniqueList $newAdsFound)
    verified_alerts_sent = (New-SortedUniqueList $verifiedAlertsSent)
}

$auditJson = ($auditObj | ConvertTo-Json -Depth 6) + "`n"
[System.IO.File]::WriteAllText($AuditFile, $auditJson, (New-Object System.Text.UTF8Encoding($false)))

$State.seen_offers.qnb_nov_2026_18_24m = (New-SortedUniqueList $qualNov)
$State.seen_offers.qnb_dec_2026_18_24m = (New-SortedUniqueList $qualDec)
$State.seen_offers.qnb_dec_2026_non_qualifying = (New-SortedUniqueList $nonQual)
$State.seen_offers.qnb_news_alerts = (New-SortedUniqueList $updatedNews)
$State.seen_offers | Add-Member -NotePropertyName "qnb_pdf_hashes" -NotePropertyValue $prevPdfHashes -Force
$State.seen_offers | Add-Member -NotePropertyName "qnb_known_doc_links" -NotePropertyValue (New-SortedUniqueList $prevKnownDocLinks) -Force
$State | Add-Member -NotePropertyName "nbe_enabled" -NotePropertyValue ([bool]$EnableNbe) -Force
if ($EnableNbe) {
    $State.seen_offers | Add-Member -NotePropertyName "nbe_dec_2026_18_24m" -NotePropertyValue (New-SortedUniqueList $nbeQualDec) -Force
    $State.seen_offers | Add-Member -NotePropertyName "nbe_dec_2026_non_qualifying" -NotePropertyValue (New-SortedUniqueList $nbeNonQual) -Force
    $State.seen_offers | Add-Member -NotePropertyName "nbe_news_alerts" -NotePropertyValue (New-SortedUniqueList $updatedNbeNews) -Force
    $State.seen_offers | Add-Member -NotePropertyName "nbe_page_hashes" -NotePropertyValue $prevNbePageHashes -Force
}

# Update 60-day per-store lowest price history
$cutoff60 = ([DateTimeOffset]::UtcNow.AddHours(2).AddDays(-60)).ToString("yyyy-MM-dd")
$phMap = [ordered]@{}
if ($State.PSObject.Properties["price_history"] -and $State.price_history) {
    foreach ($phProp in $State.price_history.PSObject.Properties) {
        $phMap[$phProp.Name] = @($phProp.Value | Where-Object { $_ -and $_.date -ge $cutoff60 })
    }
}
if ($State.seen_stock) {
    foreach ($stProp in $State.seen_stock.PSObject.Properties) {
        $sk = $stProp.Name
        $sv = $stProp.Value
        if ($sv -and $sv.in_stock -eq $true -and $null -ne $sv.price_egp -and [double]$sv.price_egp -ge 30000) {
            $roundedP = [int][Math]::Round([double]$sv.price_egp)
            $entries = if ($phMap.Contains($sk)) { @($phMap[$sk]) } else { @() }
            $byDate = @{}
            foreach ($e in $entries) {
                if ($e.date -ge $cutoff60 -and $null -ne $e.price_egp) {
                    $dKey = [string]$e.date
                    $pInt = [int]$e.price_egp
                    if ((-not $byDate.ContainsKey($dKey)) -or $pInt -lt $byDate[$dKey]) { $byDate[$dKey] = $pInt }
                }
            }
            if ((-not $byDate.ContainsKey($TodayCairo)) -or $roundedP -lt $byDate[$TodayCairo]) { $byDate[$TodayCairo] = $roundedP }
            $phMap[$sk] = @($byDate.Keys | Sort-Object | ForEach-Object { [ordered]@{ date = $_; price_egp = $byDate[$_] } })
        }
    }
}
$State | Add-Member -NotePropertyName "price_history" -NotePropertyValue $phMap -Force

# Extra Egypt installment/cashback promo radar (ValU / Sympl / Contact / QNB / NBE)
try {
    $rssUri = "https://news.google.com/rss/search?q=(ValU+OR+Sympl+OR+Contact+OR+QNB+OR+NBE)+(0%25+OR+%22zero+interest%22+OR+cashback+OR+installments)+(Egypt+OR+B.TECH+OR+Noon+OR+Amazon+OR+PlayStation+OR+electronics)&hl=en-US&gl=EG&ceid=EG:en"
    $rssRaw = & $CurlExe -sL --max-time 12 $rssUri
    if ($rssRaw) {
        [xml]$rssXml = $rssRaw
        $extraPromos = New-Object System.Collections.Generic.List[object]
        $seenEp = New-Object System.Collections.Generic.HashSet[string]
        foreach ($item in @($rssXml.rss.channel.item | Select-Object -First 20)) {
            $epTitle = ([string]$item.title).Trim()
            if (-not $epTitle) { continue }
            $epLow = $epTitle.ToLowerInvariant()
            if ($seenEp.Contains($epLow)) { continue }
            $hasProv = ($epLow -match 'valu|sympl|contact|qnb|nbe|ahly|souhoola')
            $hasBen = ($epLow -match '0%|zero|cashback|installment|promo|offer')
            $hasRet = ($epLow -match 'egypt|b\.tech|btech|noon|amazon|dubai phone|2b|raya|dream|playstation|ps5|electronic|shopping')
            if (-not ($hasProv -and $hasBen -and $hasRet)) { continue }
            $prov = if ($epLow -match 'valu') { "ValU" } elseif ($epLow -match 'sympl') { "Sympl" } elseif ($epLow -match 'contact') { "Contact" } elseif ($epLow -match 'qnb') { "QNB Promo" } elseif ($epLow -match 'nbe|ahly') { "NBE Promo" } else { "Egypt Promo" }
            $null = $seenEp.Add($epLow)
            $tTrim = if ($epTitle.Length -gt 160) { $epTitle.Substring(0, 160) } else { $epTitle }
            $dTrim = if ($item.pubDate -and ([string]$item.pubDate).Length -gt 16) { ([string]$item.pubDate).Substring(0, 16) } else { [string]$item.pubDate }
            $extraPromos.Add([ordered]@{ provider = $prov; title = $tTrim; url = [string]$item.link; date = $dTrim })
            if ($extraPromos.Count -ge 5) { break }
        }
        if ($extraPromos.Count -gt 0) {
            $State.seen_offers | Add-Member -NotePropertyName "extra_egypt_promos" -NotePropertyValue @($extraPromos) -Force
        }
    }
} catch {}

$State | Add-Member -NotePropertyName "consecutive_store_failures" -NotePropertyValue $failCounts -Force
$State | Add-Member -NotePropertyName "store_failure_alerted_date" -NotePropertyValue $failAlertDates -Force
$State.pending_github_alert = $false
$State.last_github_alert_summary = $null
if ($sentFullOrOfferToday) {
    $State.last_daily_ping_date = $TodayCairo
}
$State | Add-Member -NotePropertyName "last_audit" -NotePropertyValue $auditObj -Force

$stateJsonOut = ($State | ConvertTo-Json -Depth 10) + "`n"
[System.IO.File]::WriteAllText($StateFile, $stateJsonOut, (New-Object System.Text.UTF8Encoding($false)))
Write-Host "Phase 2 Independent Audit complete (rechecked=$($recheckedStores.Count), corrections=$($correctionsMade.Count), blocked=$($blockedStores.Count))."
exit 0
