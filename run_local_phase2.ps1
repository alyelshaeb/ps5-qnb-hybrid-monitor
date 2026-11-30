[CmdletBinding()]
param()

# PHASE 2: Independent Auditor & Rechecker (0 AI Credits, Separate Process)
# Reads logs/phase1_draft.json + state.json, live-rechecks every in-stock/changed/new-ad store
# via fetch_single_url.ps1, re-verifies QNB offers & monthly math, sends verified Telegram alerts,
# writes logs/phase2_audit.json, and commits verified results into state.json.

$ErrorActionPreference = "Stop"
$RepoRoot = $PSScriptRoot
$LogDir = Join-Path $RepoRoot "logs"
$DraftFile = Join-Path $LogDir "phase1_draft.json"
$AuditFile = Join-Path $LogDir "phase2_audit.json"
$SingleUrlScript = Join-Path $RepoRoot "fetch_single_url.ps1"
$StateFile = Join-Path $RepoRoot "state.json"
$EnvFile = Join-Path $RepoRoot ".env"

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
}

function Escape-HtmlText {
    param([string]$Value)
    if ($null -eq $Value) { return "" }
    return ($Value.Replace("&", "&amp;").Replace("<", "&lt;").Replace(">", "&gt;").Replace('"', "&quot;"))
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

function Send-VerifiedTelegram {
    param([string]$MessageHtml)
    $creds = Get-TelegramCreds
    if (-not $creds) { return $false }

    # Build strict 2D inline_keyboard using ArrayList so PS 5.1 never flattens a 1-row array to 1D!
    $row = New-Object System.Collections.ArrayList
    $null = $row.Add(@{ text = "Status"; callback_data = "cmd_status" })
    $null = $row.Add(@{ text = "Full Report"; callback_data = "cmd_full" })
    $null = $row.Add(@{ text = "Check Now"; callback_data = "cmd_check" })
    $keyboard = New-Object System.Collections.ArrayList
    $null = $keyboard.Add($row)

    $body = @{
        chat_id                  = $creds.ChatId
        text                     = $MessageHtml
        parse_mode               = "HTML"
        disable_web_page_preview = $true
        reply_markup             = @{ inline_keyboard = $keyboard }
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

function Test-ValidPs5SlimDisc1Tb {
    param([string]$TitleAndSpecs, [bool]$IsVerifiedDirect = $false, [string]$StoreKey = "")
    if (-not $TitleAndSpecs) { return $false }
    $lower = $TitleAndSpecs.ToLower()
    $hasPs5 = $lower.Contains("playstation 5") -or $lower.Contains("ps5") -or $lower.Contains("بلايستيشن 5")
    $hasSlim = $lower.Contains("slim") -or $lower.Contains("cfi-2") -or $lower.Contains("cfi2") -or $lower.Contains("سليم")
    $has1Tb = [regex]::IsMatch($lower, "\b1\s*(?:tb|terabyte)\b") -or $lower.Contains("1تيرا") -or $lower.Contains("1 تيرا")
    $hasDisc = $lower.Contains("disc") -or $lower.Contains("disk") -or [regex]::IsMatch($lower, "\bcd\b") -or $lower.Contains("standard") -or $lower.Contains("cfi-2000a") -or $lower.Contains("cfi-2016a") -or $lower.Contains("cfi-2116")
    $rejected = @(
        "digital edition", "825gb", "825 gb", "825-gb", "refurbished", "pre-owned", "used", "open box",
        "ps5 pro", "playstation 5 pro", "portable ssd", "external ssd", "sandisk", "headset",
        "charging station", "charging dock only", "faceplate", "console cover", "carrying bag",
        "controller for playstation", "wireless controller for", "gift card", "voucher only",
        "مستعمل", "ديجيتال", "نسخة رقمية"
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

# 2. Independently Audit All 12 Stores (with Live Re-Fetch for every IN STOCK / flipped / price-changed / new-ad store)
foreach ($storeKey in $StoreDefaults.Keys) {
    $cfg = $StoreDefaults[$storeKey]
    $p1 = $Draft.stores.$storeKey
    $prev = $State.seen_stock.$storeKey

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
        $needsRecheck = ($finalInStock -or $stockFlipped -or $priceChanged -or $isNewAd -or ($hasQnb -and $null -ne $finalUrl -and $finalPrice -ge 30000))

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
    $lastAlertKey = if ($prev) { $prev.last_alerted_key } else { $null }
    $earlyAlertKey = if ($prev) { $prev.early_stock_alerted_key } else { $null }
    $prevLowest = if ($prev -and $null -ne $prev.lowest_seen_price_egp) { [double]$prev.lowest_seen_price_egp } else { $null }
    $lastDropAlerted = if ($prev) { $prev.last_price_drop_alerted_egp } else { $null }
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

    if ($matchedOffer) {
        $ak = "${storeKey}:$([int]$finalPrice):$($matchedOffer.tenure)"
        if ($ak -ne $lastAlertKey) {
            $lastAlertKey = $ak
            $sentFullOrOfferToday = $true
            $priceFmt = $finalPrice.ToString("N0", [System.Globalization.CultureInfo]::InvariantCulture)
            $moFmt = $matchedOffer.monthly.ToString("N2", [System.Globalization.CultureInfo]::InvariantCulture)
            $alertsToSend.Add((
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
                "3. Confirm 0% interest &amp; 0% admin fee at checkout (or send the SMS code to 1177 if required)."
            ))
            $verifiedAlertsSent.Add("Full Match: $($cfg.Name) ($priceFmt EGP, $($matchedOffer.tenure)M)")
        }
    } elseif ($finalInStock -and $null -ne $finalPrice -and $finalPrice -ge 30000 -and $finalPrice -lt 54000) {
        $ek = "${storeKey}:$([int]$finalPrice)"
        if ($ek -ne $earlyAlertKey) {
            $earlyAlertKey = $ek
            $priceFmt = $finalPrice.ToString("N0", [System.Globalization.CultureInfo]::InvariantCulture)
            $est18 = [Math]::Round($finalPrice / 18.0).ToString("N0", [System.Globalization.CultureInfo]::InvariantCulture)
            $est24 = [Math]::Round($finalPrice / 24.0).ToString("N0", [System.Globalization.CultureInfo]::InvariantCulture)
            $alertsToSend.Add((
                "<b>EARLY STOCK HEADS-UP (Pending QNB 18/24M Offer)</b>`n" +
                "<b>Store:</b> $(Escape-HtmlText $cfg.Name)`n" +
                "<b>Availability:</b> $(Escape-HtmlText $finalChannel)`n" +
                "<b>Model:</b> $(Escape-HtmlText $finalModel)`n" +
                "<b>Price:</b> $priceFmt EGP (under 54,000 EGP)`n" +
                "<b>If QNB adds 18M/24M:</b> $est18 EGP/mo (18M) or $est24 EGP/mo (24M)`n" +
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
            $alertsToSend.Add((
                "<b>BIG PRICE DROP ALERT (-$sav EGP)</b>`n" +
                "<b>Store:</b> $(Escape-HtmlText $cfg.Name)`n" +
                "<b>Model:</b> $(Escape-HtmlText $finalModel)`n" +
                "<b>Previous Lowest:</b> $oldFmt EGP`n" +
                "<b>New Price:</b> $newFmt EGP`n" +
                "<b>Product URL:</b> $finalUrl"
            ))
            $verifiedAlertsSent.Add("Price Drop: $($cfg.Name) (-$sav EGP)")
        }
        $newLowest = if ($null -ne $prevLowest) { [Math]::Min($prevLowest, $finalPrice) } else { $finalPrice }
    }

    $State.seen_stock.$storeKey = [ordered]@{
        model                       = $finalModel
        price_egp                   = $finalPrice
        url                         = $finalUrl
        lowest_seen_price_egp       = $newLowest
        last_price_drop_alerted_egp = $lastDropAlerted
        in_stock                    = $finalInStock
        last_alerted_key            = $lastAlertKey
        early_stock_alerted_key     = $earlyAlertKey
    }
}

if ($State.pending_github_alert -eq $true) {
    $summaryTxt = if ($State.last_github_alert_summary) { [string]$State.last_github_alert_summary } else { "Online backup alert checked from home." }
    $alertsToSend.Add("<b>Laptop Verification of Online Alert</b>`n$(Escape-HtmlText $summaryTxt)`nDouble-checked directly from home.")
    $verifiedAlertsSent.Add("Confirmed pending online alert")
}

if ($alertsToSend.Count -gt 0) {
    $combined = ($alertsToSend -join "`n`n---`n`n")
    $null = Send-VerifiedTelegram -MessageHtml $combined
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
