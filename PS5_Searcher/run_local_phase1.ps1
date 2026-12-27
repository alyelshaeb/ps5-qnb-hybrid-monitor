[CmdletBinding()]
param()

# PHASE 1: Smart Store & QNB Searcher (0 AI Credits, Read-Only on state.json)
# Writes strictly to logs/phase1_draft.json. Never edits state.json or sends Telegram messages.

$ErrorActionPreference = "Stop"
$SearcherDir = $PSScriptRoot
$RepoRoot = Split-Path -Parent $SearcherDir
$LogDir = Join-Path $RepoRoot "logs"
$PdfDir = Join-Path $LogDir "qnb_pdfs"
$SnapshotFile = Join-Path $LogDir "latest_snapshot.txt"
$DraftFile = Join-Path $LogDir "phase1_draft.json"
$StateFile = Join-Path $RepoRoot "state.json"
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

$StoreConfig = [ordered]@{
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

$QnbPdfMerchants = [ordered]@{
    "envodaf"           = "vodafone_egypt"
    "endubaiphone"      = "dubai_phone"
    "endream2000"       = "dream_2000"
    "en2B"              = "2b_egypt"
    "enraya"            = "raya"
    "enbtech"           = "btech"
    "enAmazon"          = "amazon_eg"
    "encairosales"      = "cairo_sales"
    "enSwitchPlus"      = "switch_plus"
    "enraneenn"         = "raneen"
    "enabdelazizstores" = "abdelaziz_stores"
    "enMobilaty"        = "mobilaty"
}

function Extract-PdfPlainText {
    param([string]$PdfPath)
    if (-not (Test-Path $PdfPath)) { return "" }
    try {
        $bytes = [System.IO.File]::ReadAllBytes($PdfPath)
        $latin1 = [System.Text.Encoding]::GetEncoding("ISO-8859-1")
        $rawStr = $latin1.GetString($bytes)
        $sb = New-Object System.Text.StringBuilder

        # Extract plain printable literals first
        foreach ($m in [regex]::Matches($rawStr, '\(([A-Za-z0-9\s%.,:/+\-]{4,})\)')) {
            $null = $sb.Append($m.Groups[1].Value).Append(" ")
        }

        # Inflate FlateDecode streams using built-in .NET DeflateStream
        $streamMatches = [regex]::Matches($rawStr, '(?s)stream\r?\n(.*?)\r?\nendstream')
        foreach ($sm in $streamMatches) {
            $startOffset = $sm.Groups[1].Index
            $len = $sm.Groups[1].Length
            if ($len -lt 8) { continue }
            $chunk = New-Object byte[] $len
            [Array]::Copy($bytes, $startOffset, $chunk, 0, $len)
            $decoded = $null
            foreach ($skip in @(2, 0)) {
                if ($len -le $skip) { continue }
                try {
                    $msIn = New-Object System.IO.MemoryStream($chunk, $skip, ($len - $skip))
                    $ds = New-Object System.IO.Compression.DeflateStream($msIn, [System.IO.Compression.CompressionMode]::Decompress)
                    $msOut = New-Object System.IO.MemoryStream
                    $ds.CopyTo($msOut)
                    $ds.Close()
                    $decoded = $latin1.GetString($msOut.ToArray())
                    $msOut.Close()
                    $msIn.Close()
                    if ($decoded) { break }
                } catch {}
            }
            if ($decoded) {
                foreach ($tm in [regex]::Matches($decoded, '\(([^()\\]{1,120})\)')) {
                    $txt = $tm.Groups[1].Value -replace '[^\x20-\x7E]', ' '
                    if ($txt.Trim().Length -gt 0) {
                        $null = $sb.Append($txt).Append(" ")
                    }
                }
            }
        }
        return ([regex]::Replace($sb.ToString(), "\s+", " ").Trim())
    } catch {
        return ""
    }
}

function Test-TenureMention {
    param(
        [string]$LowerText,
        [int]$Months
    )
    if (-not $LowerText) { return $false }
    $pat = "\b$Months\b(?:\s*(?:or|and|,|/|&|-|to)\s*\d+\b)*\s*(?:months?|monthly|mos?|m)\b|up to $Months\b"
    return [regex]::IsMatch($LowerText, $pat)
}

function Parse-QnbOfferSnippet {
    param(
        [string]$Text,
        [string]$MerchantKey,
        [string]$SourceUrl
    )
    $lower = ([regex]::Replace(($Text + "").ToLower(), "\s+", " ")).Trim()
    $tenures = @()
    foreach ($t in @(18, 24)) {
        if (Test-TenureMention -LowerText $lower -Months $t) { $tenures += $t }
    }
    $allTenures = New-Object System.Collections.Generic.List[int]
    foreach ($t in $tenures) { $allTenures.Add($t) }
    foreach ($t in @(6, 12)) {
        if (Test-TenureMention -LowerText $lower -Months $t) { $allTenures.Add($t) }
    }

    $hasZeroInterest = [regex]::IsMatch($lower, "0%\s*(?:interest|profit)")
    $hasZeroAdmin = [regex]::IsMatch($lower, "0%\s*admin(?:istrative)?\s*fees?") -or $lower.Contains("without admin fees") -or $lower.Contains("no admin fees")
    $hasNonZeroFee = [regex]::IsMatch($lower, "(?:[1-9]\d*(?:\.\d+)?%)\s*admin(?:istrative)?\s*fees?")
    $hasZeroDown = $lower.Contains("0% down payment") -or $lower.Contains("without down payment") -or $lower.Contains("no down payment") -or $lower.Contains("0% downpayment")
    $visaPlatinumOk = $lower.Contains("platinum") -or $lower.Contains("all qnb") -or $lower.Contains("individual credit cards")

    $isDec2026 = [regex]::IsMatch($lower, "(?:december|dec)\s*(?:31\s*,?\s*)?2026|31[/\-.]12[/\-.]2026|dec(?:ember)?\s*2026")
    $isNov2026 = [regex]::IsMatch($lower, "(?:november|nov)\s*(?:30\s*,?\s*)?2026|30[/\-.]11[/\-.]2026")
    $expiry = if ($isDec2026) { "2026-12-31" } elseif ($isNov2026) { "2026-11-30" } else { "unknown" }

    $strictTripleZero = ($hasZeroInterest -and $hasZeroAdmin -and (-not $hasNonZeroFee) -and ($hasZeroDown -or $lower.Contains("free installment")) -and $visaPlatinumOk)
    return @{
        merchant_key       = $MerchantKey
        url                = $SourceUrl
        tenures            = @($tenures | Sort-Object -Unique)
        all_tenures        = @($allTenures | Sort-Object -Unique)
        strict_triple_zero = $strictTripleZero
        is_dec_2026        = $isDec2026
        is_nov_2026        = $isNov2026
        expiry             = $expiry
        qualifies_18_24    = ($tenures.Count -gt 0 -and $strictTripleZero)
    }
}

function Resolve-NbeMerchantKey {
    param([string]$RawName)
    if (-not $RawName) { return $null }
    $norm = ([regex]::Replace($RawName.ToLower(), "\s+", " ")).Trim()
    if (-not $norm -or $norm.Contains("cairo trading")) { return $null }
    if ($norm.Contains("dubai phone")) { return "dubai_phone" }
    if ($norm.Contains("vodafone")) { return "vodafone_egypt" }
    if ($norm -eq "2b" -or $norm.Contains("2b egypt") -or [regex]::IsMatch($norm, "\b2b\b")) { return "2b_egypt" }
    if ($norm -eq "dream" -or $norm.Contains("dream 2000")) { return "dream_2000" }
    if ($norm -match "\bb[\s.\-]?tech\b") { return "btech" }
    if ($norm -eq "raya" -or $norm.Contains("raya shop") -or [regex]::IsMatch($norm, "\braya\b")) { return "raya" }
    if ($norm.Contains("amazon")) { return "amazon_eg" }
    if ($norm -eq "noon" -or [regex]::IsMatch($norm, "\bnoon\b")) { return "noon_eg" }
    if ($norm.Contains("cairo sales")) { return "cairo_sales" }
    if ($norm.Contains("games2egypt") -or $norm.Contains("games 2 egypt")) { return "games2egypt" }
    if ($norm.Contains("games world")) { return "games_world_eg" }
    if ($norm.Contains("elghazawy") -or $norm.Contains("el ghazawy") -or $norm.Contains("ghazawy")) { return "elghazawy" }
    if ($norm.Contains("raneen")) { return "raneen" }
    if ($norm.Contains("miami center")) { return "miami_center" }
    if ($norm.Contains("carrefour")) { return "carrefour_eg" }
    if ($norm.Contains("switch plus")) { return "switch_plus" }
    if ($norm.Contains("abdelaziz") -or $norm.Contains("abdel aziz")) { return "abdelaziz_stores" }
    if ($norm.Contains("mobilaty")) { return "mobilaty" }
    return $null
}

function Parse-NbeExpiry {
    param([string]$Text)
    if (-not $Text) { return "unknown" }
    $lower = ([regex]::Replace($Text.ToLower(), "\s+", " ")).Trim()
    $monthMap = @{
        "jan" = 1; "january" = 1; "feb" = 2; "february" = 2; "mar" = 3; "march" = 3;
        "apr" = 4; "april" = 4; "may" = 5; "jun" = 6; "june" = 6;
        "jul" = 7; "july" = 7; "aug" = 8; "august" = 8; "sep" = 9; "sept" = 9; "september" = 9;
        "oct" = 10; "october" = 10; "nov" = 11; "november" = 11; "dec" = 12; "december" = 12
    }
    $mEnd = [regex]::Match($lower, "(?:until|to)\s+(?:the\s+)?end\s+of\s+([a-z]+)\s*,?\s*(20\d{2})")
    if ($mEnd.Success -and $monthMap.ContainsKey($mEnd.Groups[1].Value)) {
        $mo = [int]$monthMap[$mEnd.Groups[1].Value]
        $yr = [int]$mEnd.Groups[2].Value
        $days = [DateTime]::DaysInMonth($yr, $mo)
        return ("{0:D4}-{1:D2}-{2:D2}" -f $yr, $mo, $days)
    }
    $mSlash = [regex]::Match($lower, "(?:until|to)\s+(\d{1,2})[/\-.](\d{1,2})[/\-.](20\d{2})")
    if ($mSlash.Success) {
        $d = [int]$mSlash.Groups[1].Value; $mo = [int]$mSlash.Groups[2].Value; $yr = [int]$mSlash.Groups[3].Value
        if ($mo -ge 1 -and $mo -le 12 -and $d -ge 1 -and $d -le 31) {
            return ("{0:D4}-{1:D2}-{2:D2}" -f $yr, $mo, $d)
        }
    }
    $mDayMo = [regex]::Match($lower, "(?:until|to)\s+(?:the\s+)?(\d{1,2})\s+([a-z]+)\s*,?\s*(20\d{2})")
    if ($mDayMo.Success -and $monthMap.ContainsKey($mDayMo.Groups[2].Value)) {
        $d = [int]$mDayMo.Groups[1].Value; $mo = [int]$monthMap[$mDayMo.Groups[2].Value]; $yr = [int]$mDayMo.Groups[3].Value
        if ($d -ge 1 -and $d -le 31) {
            return ("{0:D4}-{1:D2}-{2:D2}" -f $yr, $mo, $d)
        }
    }
    $mMoDay = [regex]::Match($lower, "(?:until|to)\s+([a-z]+)\s+(\d{1,2})\s*,?\s*(20\d{2})")
    if ($mMoDay.Success -and $monthMap.ContainsKey($mMoDay.Groups[1].Value)) {
        $mo = [int]$monthMap[$mMoDay.Groups[1].Value]; $d = [int]$mMoDay.Groups[2].Value; $yr = [int]$mMoDay.Groups[3].Value
        if ($d -ge 1 -and $d -le 31) {
            return ("{0:D4}-{1:D2}-{2:D2}" -f $yr, $mo, $d)
        }
    }
    if ([regex]::IsMatch($lower, "(?:until|valid)\s+(?:through\s+)?dec(?:ember)?\s+31\b")) {
        return "2026-12-31"
    }
    return "unknown"
}

function Parse-NbeOfferSnippet {
    param(
        [string]$Text,
        [string]$MerchantKey,
        [string]$SourceUrl,
        [string]$EligibleCards = "",
        [string]$Channel = ""
    )
    $lower = ([regex]::Replace(($Text + "").ToLower(), "\s+", " ")).Trim()
    $cardsLower = ([regex]::Replace(($EligibleCards + "").ToLower(), "\s+", " ")).Trim()
    if (-not $cardsLower) { $cardsLower = $lower }

    $tenures = @()
    foreach ($t in @(18, 24)) {
        if (Test-TenureMention -LowerText $lower -Months $t) { $tenures += $t }
    }
    $allTenures = New-Object System.Collections.Generic.List[int]
    foreach ($t in $tenures) { $allTenures.Add($t) }
    foreach ($t in @(6, 12)) {
        if (Test-TenureMention -LowerText $lower -Months $t) { $allTenures.Add($t) }
    }

    $hasZeroInterest = [regex]::IsMatch($lower, "0%\s*(?:interest|profit)|zero\s+interest|no\s+interest|without\s+interest|بدون\s+فوائد")
    $hasZeroAdmin = [regex]::IsMatch($lower, "0%\s*admin(?:istrative)?\s*fees?|zero\s+interest\s*/\s*(?:zero\s+)?admin(?:istrative)?\s*fees?|zero\s+admin(?:istrative)?\s*fees?|without\s+admin(?:istrative)?\s*fees?|no\s+admin(?:istrative)?\s*fees?|0%\s*fees|بدون\s+مصاريف")
    $hasZeroDown = [regex]::IsMatch($lower, "0%\s*down\s*payment|zero\s+interest\s*/\s*(?:zero\s+)?admin(?:istrative)?\s*fees?\s*/\s*(?:zero\s+)?down\s*payment|zero\s+down\s*payment|without\s+down\s*payment|no\s+down\s*payment|0%\s*downpayment|بدون\s+مقدم")
    $hasAppliedFee = [regex]::IsMatch($lower, "administrative fees are applied|admin fees are applied|admin fees apply|with admin(?:istrative)? fees|(?:[1-9]\d*(?:\.\d+)?%)\s*admin(?:istrative)?\s*fees?")

    # Split 6M-only Triple Zero guard (e.g. "Pay in 6 monthly installments with Triple Zero ... Or up to 18 months ...")
    $hasSplit6mOnly = $false
    $splitMatch = [regex]::Match($lower, "(?:or\s+pay\s+in\s+installments\s+for\s+)?up\s+to\s+(?:18|24)\s+months?(.*)$")
    if ($splitMatch.Success -and ($allTenures -contains 6)) {
        $tailClause = $splitMatch.Groups[1].Value
        $tailHasZeroAdmin = [regex]::IsMatch($tailClause, "0%\s*(?:admin(?:istrative)?\s*)?fees?|zero\s+admin|without\s+admin|no\s+admin|triple\s*zero")
        if (-not $tailHasZeroAdmin) {
            $hasSplit6mOnly = $true
        }
    }

    $onlyPoints = $cardsLower.Contains("nbe points") -and (-not $cardsLower.Contains("credit")) -and (-not $cardsLower.Contains("all nbe"))
    $onlyDebit = $cardsLower.Contains("debit card") -and (-not $cardsLower.Contains("credit")) -and (-not $cardsLower.Contains("all nbe"))
    $creditCardOk = (-not $onlyPoints) -and (-not $onlyDebit)

    $expiry = Parse-NbeExpiry -Text $lower
    $strictTripleZero = ($hasZeroInterest -and $hasZeroAdmin -and ($hasZeroDown -or $lower.Contains("triple zero") -or $lower.Contains("zero interest / admin")) -and (-not $hasAppliedFee) -and (-not $hasSplit6mOnly) -and $creditCardOk)
    $qualifies = ($tenures.Count -gt 0 -and $strictTripleZero)

    # If 18/24 had fees disclaimer while 6M Triple Zero is valid (Dubai Phone /en/nbe), preserve 6M as non-qualifying
    $nonQualTenures = @()
    if (-not $qualifies) {
        if ($hasAppliedFee -or $hasSplit6mOnly) {
            if ($allTenures -contains 6) { $nonQualTenures = @(6) }
        } else {
            $nonQualTenures = @($allTenures | Where-Object { $_ -ne 18 -and $_ -ne 24 })
        }
    }

    return @{
        merchant_key           = $MerchantKey
        url                    = $SourceUrl
        channel                = $Channel
        tenures                = @($tenures | Sort-Object -Unique)
        all_tenures            = @($allTenures | Sort-Object -Unique)
        non_qualifying_tenures = @($nonQualTenures | Sort-Object -Unique)
        strict_triple_zero     = $strictTripleZero
        expiry                 = $expiry
        qualifies_18_24        = $qualifies
    }
}

function Test-ValidPs5SlimDisc1Tb {
    param(
        [string]$TitleAndSpecs,
        [bool]$IsVerifiedDirect = $false,
        [string]$StoreKey = ""
    )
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
    $hasRejected = $false
    foreach ($term in $rejected) {
        if ($lower.Contains($term)) { $hasRejected = $true; break }
    }
    if (-not $hasRejected -and $lower.Contains("ps4") -and (-not $hasPs5)) { $hasRejected = $true }
    if ($hasRejected) { return $false }
    if ($IsVerifiedDirect) { return $hasPs5 }
    if ($StoreKey -eq "noon_eg" -and $hasPs5 -and $hasSlim -and $hasDisc) { return $true }
    return ($hasPs5 -and $hasSlim -and $has1Tb -and $hasDisc)
}

function Parse-JsonLdProductObjects {
    param([string]$JsonLdLine)
    $list = @()
    if (-not $JsonLdLine) { return $list }
    foreach ($part in ($JsonLdLine -split '\s*\|\s*')) {
        $trim = $part.Trim()
        if (-not $trim) { continue }
        try {
            $obj = $trim | ConvertFrom-Json -ErrorAction Stop
            $list += $obj
        } catch {}
    }
    return $list
}

function Extract-PriceFromBlock {
    param(
        [object[]]$JsonLdObjects,
        [string]$Signals,
        [string]$VisibleText
    )
    foreach ($obj in $JsonLdObjects) {
        foreach ($rawOffer in @($obj.offers)) {
            if (-not $rawOffer) { continue }
            $offerObj = $rawOffer
            if ($rawOffer -is [string]) {
                try { $offerObj = $rawOffer | ConvertFrom-Json -ErrorAction Stop } catch { $offerObj = $null }
            }
            if ($offerObj -and $null -ne $offerObj.price) {
                $clean = ([string]$offerObj.price).Replace(",", "").Trim()
                $val = 0.0
                if ([double]::TryParse($clean, [System.Globalization.NumberStyles]::Any, [System.Globalization.CultureInfo]::InvariantCulture, [ref]$val)) {
                    if ($val -ge 20000 -and $val -le 120000) { return $val }
                }
            }
        }
    }

    $combined = "$Signals $VisibleText"
    $rx = '(?i)(?:egp|le)\s*([0-9]{2},[0-9]{3}(?:\.[0-9]{1,2})?)|([0-9]{2},[0-9]{3}(?:\.[0-9]{1,2})?)\s*(?:egp|le)'
    foreach ($m in [regex]::Matches($combined, $rx)) {
        $raw = if ($m.Groups[1].Value) { $m.Groups[1].Value } else { $m.Groups[2].Value }
        $clean = $raw.Replace(",", "").Trim()
        $val = 0.0
        if ([double]::TryParse($clean, [System.Globalization.NumberStyles]::Any, [System.Globalization.CultureInfo]::InvariantCulture, [ref]$val)) {
            if ($val -ge 25000 -and $val -le 90000) { return $val }
        }
    }
    return $null
}

function Evaluate-ProductBlock {
    param(
        [string]$StoreKey,
        [hashtable]$Block,
        [bool]$IsVerifiedDirect
    )
    $fetchStatus = [string]$Block["FetchStatus"]
    if (-not $fetchStatus -or $fetchStatus.StartsWith("FAILED_TO_FETCH") -or $fetchStatus.StartsWith("BLOCKED_OR_ERROR")) {
        return @{
            reachable    = $false
            fetch_status = "blocked"
            valid_model  = $false
            in_stock     = $false
            stock_channel = "Out of stock"
            price_egp    = $null
            model        = $null
            url          = $Block["Url"]
            evidence     = "FetchStatus=$fetchStatus"
        }
    }

    $title = [string]$Block["Title"]
    $signals = [string]$Block["Price_Stock_Signals"]
    $visible = [string]$Block["VisibleText"]
    $alex = [string]$Block["Alexandria_Branch_Matches"]
    $ldObjs = Parse-JsonLdProductObjects -JsonLdLine ([string]$Block["JsonLd"])

    $ldNames = (@($ldObjs | ForEach-Object { [string]$_.name }) -join " ").Trim()
    $modelLabel = if ($ldNames) { ($ldObjs[0].name) } elseif ($title) { $title } else { $StoreConfig[$StoreKey].Name }
    $identity = "$title $ldNames".Trim()
    if (-not $identity) { $identity = if ($visible.Length -gt 800) { $visible.Substring(0, 800) } else { $visible } }

    $priceEgp = Extract-PriceFromBlock -JsonLdObjects $ldObjs -Signals $signals -VisibleText $visible
    $validModel = Test-ValidPs5SlimDisc1Tb -TitleAndSpecs $identity -IsVerifiedDirect $IsVerifiedDirect -StoreKey $StoreKey
    if ($null -ne $priceEgp -and $priceEgp -lt 30000.0) { $validModel = $false }

    $stockText = ("$signals $visible").ToLower()
    $onlineInStock = $false
    $explicitOosMetaAndNotify = $false

    if ($validModel) {
        $strictOos = @("quantity not available", "this device is out of stock", "currently unavailable", "no stores available", "notify me when available")
        $hitStrictOos = $false
        foreach ($p in $strictOos) { if ($stockText.Contains($p)) { $hitStrictOos = $true; break } }

        $ldAvailability = ""
        foreach ($obj in $ldObjs) {
            foreach ($rawOffer in @($obj.offers)) {
                $of = $rawOffer
                if ($rawOffer -is [string]) { try { $of = $rawOffer | ConvertFrom-Json -ErrorAction Stop } catch { $of = $null } }
                if ($of -and $of.availability) { $ldAvailability += " " + ([string]$of.availability).ToLower() }
            }
        }
        if (($ldAvailability.Contains("outofstock") -or $ldAvailability.Contains("soldout")) -and ($stockText.Contains("notify me") -or $stockText.Contains("quantity not available"))) {
            $explicitOosMetaAndNotify = $true
        }

        if ($hitStrictOos) {
            if ($StoreKey -eq "2b_egypt" -and $stockText.Contains("alexandria") -and (-not $stockText.Contains("portsaid"))) {
                $onlineInStock = $true
            } else {
                $onlineInStock = $false
            }
        } elseif ($ldAvailability.Contains("outofstock") -or $ldAvailability.Contains("soldout")) {
            $onlineInStock = $false
        } elseif ($ldAvailability.Contains("instock")) {
            $onlineInStock = $true
        } elseif ($stockText.Contains("out of stock") -or $stockText.Contains("sold out") -or $stockText.Contains("notify me")) {
            if ($StoreKey -eq "2b_egypt" -and $stockText.Contains("alexandria") -and (-not $stockText.Contains("portsaid"))) {
                $onlineInStock = $true
            } else {
                $onlineInStock = $false
            }
        } elseif ($stockText.Contains("add to cart") -or $stockText.Contains("buy now") -or [regex]::IsMatch($stockText, "\bin stock\b")) {
            $onlineInStock = $true
        }
    }

    $branchPickup = $false
    if ($validModel -and (-not $onlineInStock) -and (-not ($StoreKey -ne "2b_egypt" -and $explicitOosMetaAndNotify))) {
        $alexLower = ([regex]::Replace($alex.ToLower(), "\s+", " ")).Trim()
        $posList = @("in stock", "available now", "available for pickup", "available at", "ready for pick up", "ready for pickup", "متاح في", "متوفر في", "متاح للاستلام")
        $negList = @("no stores available", "not available", "out of stock", "unavailable", "our stores", "all stores", "store locator", "call directions", "hotline", "whatsapp", "غير متاح", "نفد", "نفذ")
        $hasPos = $false; foreach ($p in $posList) { if ($alexLower.Contains($p)) { $hasPos = $true; break } }
        $hasNeg = $false; foreach ($n in $negList) { if ($alexLower.Contains($n)) { $hasNeg = $true; break } }
        if ($hasPos -and (-not $hasNeg)) { $branchPickup = $true }
    }

    $inStock = ($onlineInStock -or $branchPickup)
    $channel = if ($onlineInStock) { "Online / Alexandria Delivery" } elseif ($branchPickup) { "Alexandria Branch Pickup" } else { "Out of stock" }
    $evSignals = if ($signals.Length -gt 240) { $signals.Substring(0, 240) } else { $signals }

    return @{
        reachable     = $true
        fetch_status  = "ok"
        valid_model   = $validModel
        in_stock      = $inStock
        stock_channel = $channel
        price_egp     = $priceEgp
        model         = $modelLabel
        url           = $Block["Url"]
        evidence      = $evSignals
    }
}

if (-not (Test-Path $SnapshotFile)) {
    throw "Missing snapshot file: $SnapshotFile"
}
$StateObj = Get-Content -Path $StateFile -Raw -Encoding UTF8 | ConvertFrom-Json
$SnapLines = Get-Content -Path $SnapshotFile -Encoding UTF8
$TodayCairo = (Get-Date).ToUniversalTime().AddHours(2).ToString("yyyy-MM-dd")

# Parse sections in latest_snapshot.txt
$storeBlocks = @{}
$newAdBlocks = @{}
$qnbPageBlocks = @{}
$qnbPdfStatus = @{}
$qnbPdfHashes = [ordered]@{}
$qnbPdfMeta = [ordered]@{}
$qnbNewsLines = New-Object System.Collections.Generic.List[string]
$qnbNewDocLinks = ""
$qnbAllDocLinksList = New-Object System.Collections.Generic.List[string]
$qnbBrandNewDocLinksList = New-Object System.Collections.Generic.List[string]
$nbePortalBlocks = @{}
$nbePageBlocks = @{}
$nbeNewsLines = New-Object System.Collections.Generic.List[string]

$currentSection = ""
$currentBlock = $null

foreach ($line in $SnapLines) {
    if ($line -match '^=== (.+) ===$') {
        $currentSection = $matches[1].Trim()
        $currentBlock = $null
        continue
    }
    if ($line -match '^--- STORE: ([^\s]+) \((.+)\) ---$') {
        $k = $matches[1].Trim()
        $b = @{ Key = $k; ParentStore = ""; Url = $matches[2].Trim(); FetchStatus = ""; Title = ""; JsonLd = ""; Price_Stock_Signals = ""; PS5_Console_Candidates = ""; Alexandria_Branch_Matches = ""; VisibleText = "" }
        $storeBlocks[$k] = $b
        $currentBlock = $b
        continue
    }
    if ($line -match '^--- NEW_AD_CANDIDATE: ([^\s]+) \((.+)\) ---$') {
        $sKey = $matches[1].Trim()
        $b = @{ Key = $sKey; ParentStore = $sKey; Url = $matches[2].Trim(); FetchStatus = ""; Title = ""; JsonLd = ""; Price_Stock_Signals = ""; Alexandria_Branch_Matches = ""; VisibleText = "" }
        if (-not $newAdBlocks.ContainsKey($sKey)) { $newAdBlocks[$sKey] = New-Object System.Collections.Generic.List[object] }
        $newAdBlocks[$sKey].Add($b)
        $currentBlock = $b
        continue
    }
    if ($line -match '^--- QNB_PAGE: ([^\s]+) \((.+)\) ---$') {
        $qKey = $matches[1].Trim()
        $b = @{ Key = $qKey; Url = $matches[2].Trim(); FetchStatus = ""; QNB_Context = "" }
        $qnbPageBlocks[$qKey] = $b
        $currentBlock = $b
        continue
    }
    if ($line -match '^--- NBE_PORTAL: ([^\s]+) \((.+)\) ---$') {
        $pKey = $matches[1].Trim()
        $b = @{ Key = $pKey; Url = $matches[2].Trim(); FetchStatus = ""; NBE_Target_Rows_Hash = ""; Rows = (New-Object System.Collections.Generic.List[string]) }
        $nbePortalBlocks[$pKey] = $b
        $currentBlock = $b
        continue
    }
    if ($line -match '^--- NBE_PAGE: ([^\s]+) \((.+)\) ---$') {
        $nKey = $matches[1].Trim()
        $b = @{ Key = $nKey; Url = $matches[2].Trim(); FetchStatus = ""; NBE_Context = "" }
        $nbePageBlocks[$nKey] = $b
        $currentBlock = $b
        continue
    }

    if ($currentBlock -ne $null -and $line -match '^(ParentStore|FetchStatus|Title|JsonLd|Price_Stock_Signals|PS5_Console_Candidates|Alexandria_Branch_Matches|VisibleText|QNB_Context|NBE_Context|NBE_Target_Rows_Hash): (.*)$') {
        $currentBlock[$matches[1]] = $matches[2].Trim()
        continue
    }
    if ($currentBlock -ne $null -and $currentSection -eq "NBE OFFICIAL INSTALLMENT PORTALS" -and $line -match '^NBE_ROW: (.*)$') {
        $rVal = $matches[1].Trim()
        if ($rVal -and $rVal -ne "None") { $currentBlock.Rows.Add($rVal) }
        continue
    }
    if ($currentSection -eq "QNB MAIN INSTALLMENT PAGE" -and $line -match '^QNB_New_Doc_Links: (.*)$') {
        $qnbNewDocLinks = $matches[1].Trim()
    } elseif ($currentSection -eq "QNB MAIN INSTALLMENT PAGE" -and $line -match '^QNB_All_Doc_Links: (.*)$') {
        foreach ($u in ($matches[1].Trim() -split ',')) {
            $su = $u.Trim()
            if ($su) { $qnbAllDocLinksList.Add($su) }
        }
    } elseif ($currentSection -eq "QNB MAIN INSTALLMENT PAGE" -and $line -match '^QNB_Brand_New_Doc_Links: (.*)$') {
        foreach ($u in ($matches[1].Trim() -split ',')) {
            $su = $u.Trim()
            if ($su) { $qnbBrandNewDocLinksList.Add($su) }
        }
    } elseif ($currentSection -eq "QNB MERCHANT PDFS" -and $line -match '^([^:]+): (.*)$') {
        $pdfK = $matches[1].Trim()
        $pdfVal = $matches[2].Trim()
        $qnbPdfStatus[$pdfK] = $pdfVal
        if ($pdfVal -match 'HTTP=200\s+Bytes=(\d+)\s+SHA256=([A-Fa-f0-9]+)\s+ChangedSinceLastRun=(True|False)\s+URL=(\S+)') {
            $sha = $matches[2].ToUpperInvariant()
            $qnbPdfHashes[$pdfK] = $sha
            $qnbPdfMeta[$pdfK] = [ordered]@{
                url     = $matches[4].Trim()
                sha256  = $sha
                bytes   = [int64]$matches[1]
                changed = ($matches[3] -eq "True")
            }
        }
    } elseif ($currentSection -eq "QNB DECEMBER 2026 NEWS HEADLINES" -and $line.StartsWith("News:") -and (-not $line.Contains("No QNB December 2026"))) {
        $qnbNewsLines.Add($line)
    } elseif ($currentSection -eq "NBE DECEMBER 2026 NEWS HEADLINES" -and $line.StartsWith("News:") -and (-not $line.Contains("No NBE December 2026"))) {
        $nbeNewsLines.Add($line)
    }
}

# Build QNB Offers (PDFs + Store QNB pages + previous unexpired offers if PDF text is font-encoded & unchanged)
$qualNovSet = New-Object System.Collections.Generic.HashSet[string]
$qualDecSet = New-Object System.Collections.Generic.HashSet[string]
$nonQualSet = New-Object System.Collections.Generic.HashSet[string]
$activeStoreOffers = @{}
$evidenceNotes = New-Object System.Collections.Generic.List[string]

foreach ($raw in @($StateObj.seen_offers.qnb_nov_2026_18_24m)) {
    $parts = ([string]$raw).Split(":")
    if ($parts.Count -ge 3 -and ($parts[1] -eq "unknown" -or $parts[1] -ge $TodayCairo)) {
        $null = $qualNovSet.Add([string]$raw)
        $activeStoreOffers[$parts[0]] = @{ expiry = $parts[1]; tenures = @($parts[2] -split "," | ForEach-Object { [int]$_ }) }
    }
}
foreach ($raw in @($StateObj.seen_offers.qnb_dec_2026_18_24m)) {
    $parts = ([string]$raw).Split(":")
    if ($parts.Count -ge 3 -and ($parts[1] -eq "unknown" -or $parts[1] -ge $TodayCairo)) {
        $null = $qualDecSet.Add([string]$raw)
        $activeStoreOffers[$parts[0]] = @{ expiry = $parts[1]; tenures = @($parts[2] -split "," | ForEach-Object { [int]$_ }) }
    }
}
foreach ($raw in @($StateObj.seen_offers.qnb_dec_2026_non_qualifying)) {
    $parts = ([string]$raw).Split(":")
    if ($parts.Count -ge 3 -and ($parts[1] -eq "unknown" -or $parts[1] -ge $TodayCairo)) {
        $null = $nonQualSet.Add([string]$raw)
    }
}

foreach ($pdfName in $QnbPdfMerchants.Keys) {
    $mKey = $QnbPdfMerchants[$pdfName]
    $pdfPath = Join-Path $PdfDir "$pdfName.pdf"
    $pdfTxt = Extract-PdfPlainText -PdfPath $pdfPath
    if ($pdfTxt -and $pdfTxt.Length -ge 80) {
        $parsedQ = Parse-QnbOfferSnippet -Text $pdfTxt -MerchantKey $mKey -SourceUrl "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/$pdfName"
        if ($parsedQ.expiry -eq "unknown" -or $parsedQ.expiry -ge $TodayCairo) {
            if ($parsedQ.qualifies_18_24) {
                $entryStr = "${mKey}:$($parsedQ.expiry):$(($parsedQ.tenures -join ','))"
                $activeStoreOffers[$mKey] = @{ expiry = $parsedQ.expiry; tenures = $parsedQ.tenures }
                if ($parsedQ.is_dec_2026) { $null = $qualDecSet.Add($entryStr) } else { $null = $qualNovSet.Add($entryStr) }
            } elseif ($parsedQ.all_tenures.Count -gt 0) {
                $nqT = @($parsedQ.all_tenures | Where-Object { $_ -ne 18 -and $_ -ne 24 })
                if ($nqT.Count -gt 0) { $null = $nonQualSet.Add("${mKey}:$($parsedQ.expiry):$(($nqT -join ','))") }
            }
        }
        $evidenceNotes.Add("${pdfName}:parsed($($pdfTxt.Length)ch)")
    } else {
        $evidenceNotes.Add("${pdfName}:$($qnbPdfStatus[$pdfName])")
    }
}

$storeQnbKeyMap = @{ "2b_qnb" = "2b_egypt"; "dubai_phone_qnb" = "dubai_phone"; "dream_2000_qnb" = "dream_2000"; "raya_qnb" = "raya" }
foreach ($qk in $qnbPageBlocks.Keys) {
    $qb = $qnbPageBlocks[$qk]
    if ($qb.FetchStatus -eq "OK" -and $qb.QNB_Context -and (-not $qb.QNB_Context.StartsWith("No QNB mention"))) {
        $mKey = $storeQnbKeyMap[$qk]
        $parsedS = Parse-QnbOfferSnippet -Text $qb.QNB_Context -MerchantKey $mKey -SourceUrl $qb.Url
        if ($parsedS.expiry -eq "unknown" -or $parsedS.expiry -ge $TodayCairo) {
            if ($parsedS.qualifies_18_24) {
                $entryStr = "${mKey}:$($parsedS.expiry):$(($parsedS.tenures -join ','))"
                $activeStoreOffers[$mKey] = @{ expiry = $parsedS.expiry; tenures = $parsedS.tenures }
                if ($parsedS.is_dec_2026) { $null = $qualDecSet.Add($entryStr) } else { $null = $qualNovSet.Add($entryStr) }
            }
        }
    }
}

$newsAlertUrls = New-Object System.Collections.Generic.List[string]
foreach ($nl in $qnbNewsLines) {
    $parts = $nl -split "\|"
    if ($parts.Count -ge 3) { $newsAlertUrls.Add($parts[2].Trim()) }
}

# Build NBE Offers (isolated from QNB, controlled by monitor_config.json -> enable_nbe_monitoring)
$nbeQualDecSet = New-Object System.Collections.Generic.HashSet[string]
$nbeNonQualMap = @{}
$activeNbeStoreOffers = @{}
$nbePageHashes = [ordered]@{}
$nbeChannels = [ordered]@{}
$nbeNewsAlertUrls = New-Object System.Collections.Generic.List[string]
$nbeEvidenceNotes = New-Object System.Collections.Generic.List[string]

if ($EnableNbe) {
    $nbePortalOkCount = 0
    $nbePageOkCount = 0

    foreach ($pk in $nbePortalBlocks.Keys) {
        $pb = $nbePortalBlocks[$pk]
        if ($pb.FetchStatus -eq "OK") {
            $nbePortalOkCount += 1
            if ($pb.NBE_Target_Rows_Hash) {
                $nbePageHashes[$pk] = ([string]$pb.NBE_Target_Rows_Hash).ToUpperInvariant()
            }
            $nbeEvidenceNotes.Add("${pk}:ok($($pb.Rows.Count)rows)")
            foreach ($rowLine in $pb.Rows) {
                $cols = @($rowLine -split '\s*\|\s*')
                if ($cols.Count -lt 2) { continue }
                $mKey = Resolve-NbeMerchantKey -RawName $cols[0]
                if (-not $mKey) { continue }
                $details = if ($cols.Count -ge 2) { $cols[1] } else { "" }
                $cards = if ($cols.Count -ge 3) { $cols[2] } else { "" }
                $validity = if ($cols.Count -ge 4) { $cols[3] } else { "" }
                $channel = if ($cols.Count -ge 5) { $cols[4] } else { "" }
                $parsedN = Parse-NbeOfferSnippet -Text "$details $validity" -MerchantKey $mKey -SourceUrl $pb.Url -EligibleCards $cards -Channel $channel
                if ($parsedN.expiry -eq "unknown" -or $parsedN.expiry -ge $TodayCairo) {
                    if ($parsedN.qualifies_18_24) {
                        $entryStr = "${mKey}:$($parsedN.expiry):$(($parsedN.tenures -join ','))"
                        $null = $nbeQualDecSet.Add($entryStr)
                        $activeNbeStoreOffers[$mKey] = @{ expiry = $parsedN.expiry; tenures = $parsedN.tenures; channel = $channel }
                        if ($channel) { $nbeChannels[$mKey] = $channel }
                    } elseif ($parsedN.non_qualifying_tenures.Count -gt 0) {
                        $nbeNonQualMap[$mKey] = "${mKey}:$($parsedN.expiry):$(($parsedN.non_qualifying_tenures -join ','))"
                    }
                }
            }
        } else {
            $nbeEvidenceNotes.Add("${pk}:$($pb.FetchStatus)")
        }
    }

    $storeNbeKeyMap = @{ "dubai_phone_nbe" = "dubai_phone"; "raya_nbe" = "raya"; "2b_nbe" = "2b_egypt"; "dream_2000_nbe" = "dream_2000" }
    foreach ($nk in $nbePageBlocks.Keys) {
        $nb = $nbePageBlocks[$nk]
        if ($nb.FetchStatus -eq "OK") {
            $nbePageOkCount += 1
            if ($nb.NBE_Context -and (-not $nb.NBE_Context.StartsWith("No NBE mention"))) {
                $mKey = $storeNbeKeyMap[$nk]
                if ($mKey) {
                    $parsedSn = Parse-NbeOfferSnippet -Text $nb.NBE_Context -MerchantKey $mKey -SourceUrl $nb.Url
                    if ($parsedSn.expiry -eq "unknown" -or $parsedSn.expiry -ge $TodayCairo) {
                        if ($parsedSn.qualifies_18_24) {
                            $entryStr = "${mKey}:$($parsedSn.expiry):$(($parsedSn.tenures -join ','))"
                            $null = $nbeQualDecSet.Add($entryStr)
                            $activeNbeStoreOffers[$mKey] = @{ expiry = $parsedSn.expiry; tenures = $parsedSn.tenures; channel = "" }
                        } elseif ($parsedSn.non_qualifying_tenures.Count -gt 0 -and (-not $activeNbeStoreOffers.ContainsKey($mKey))) {
                            $nbeNonQualMap[$mKey] = "${mKey}:$($parsedSn.expiry):$(($parsedSn.non_qualifying_tenures -join ','))"
                        }
                    }
                }
            }
        }
    }

    if ($nbePortalOkCount -eq 0 -and $nbePageOkCount -eq 0 -and $StateObj.seen_offers) {
        if ($StateObj.seen_offers.PSObject.Properties["nbe_dec_2026_18_24m"]) {
            foreach ($raw in @($StateObj.seen_offers.nbe_dec_2026_18_24m)) {
                $parts = ([string]$raw).Split(":")
                if ($parts.Count -ge 3 -and ($parts[1] -eq "unknown" -or $parts[1] -ge $TodayCairo)) {
                    $null = $nbeQualDecSet.Add([string]$raw)
                    $activeNbeStoreOffers[$parts[0]] = @{ expiry = $parts[1]; tenures = @($parts[2] -split "," | ForEach-Object { [int]$_ }) }
                }
            }
        }
        if ($StateObj.seen_offers.PSObject.Properties["nbe_dec_2026_non_qualifying"]) {
            foreach ($raw in @($StateObj.seen_offers.nbe_dec_2026_non_qualifying)) {
                $parts = ([string]$raw).Split(":")
                if ($parts.Count -ge 3 -and ($parts[1] -eq "unknown" -or $parts[1] -ge $TodayCairo) -and (-not $activeNbeStoreOffers.ContainsKey($parts[0]))) {
                    $nbeNonQualMap[$parts[0]] = [string]$raw
                }
            }
        }
    }

    foreach ($nl in $nbeNewsLines) {
        $parts = $nl -split "\|"
        if ($parts.Count -ge 3) { $nbeNewsAlertUrls.Add($parts[2].Trim()) }
    }
}
$nbeNonQualSet = New-Object System.Collections.Generic.HashSet[string]
foreach ($nqk in $nbeNonQualMap.Keys) {
    if (-not $activeNbeStoreOffers.ContainsKey($nqk)) {
        $null = $nbeNonQualSet.Add($nbeNonQualMap[$nqk])
    }
}

# Evaluate all 15 stores across Direct, Saved, NEW_AD_CANDIDATE, and Noon search fallback
$draftStores = [ordered]@{}
$proposedMatches = New-Object System.Collections.Generic.List[object]

foreach ($storeKey in $StoreConfig.Keys) {
    $cfg = $StoreConfig[$storeKey]
    $prevProp = if ($StateObj -and $StateObj.seen_stock) { $StateObj.seen_stock.PSObject.Properties[$storeKey] } else { $null }
    $prevEntry = if ($prevProp) { $prevProp.Value } else { $null }
    $candidates = New-Object System.Collections.Generic.List[object]

    if ($storeBlocks.ContainsKey($storeKey)) {
        $candidates.Add((Evaluate-ProductBlock -StoreKey $storeKey -Block $storeBlocks[$storeKey] -IsVerifiedDirect ($null -ne $cfg.DirectUrl)))
    }
    $savedBlockKey = "${storeKey}_saved"
    if ($storeBlocks.ContainsKey($savedBlockKey)) {
        $candidates.Add((Evaluate-ProductBlock -StoreKey $storeKey -Block $storeBlocks[$savedBlockKey] -IsVerifiedDirect $false))
    }
    if ($newAdBlocks.ContainsKey($storeKey)) {
        foreach ($nb in $newAdBlocks[$storeKey]) {
            $candidates.Add((Evaluate-ProductBlock -StoreKey $storeKey -Block $nb -IsVerifiedDirect $false))
        }
    }

    # Search fallback strictly for Noon when direct URL timed out while noon_search loaded
    $searchBlock = if ($storeBlocks.ContainsKey("${storeKey}_search")) { $storeBlocks["${storeKey}_search"] } elseif ($storeKey -eq "noon_eg" -and $storeBlocks.ContainsKey("noon_search")) { $storeBlocks["noon_search"] } else { $null }
    $anyValidInStock = @($candidates | Where-Object { $_.reachable -and $_.valid_model -and $_.in_stock }).Count -gt 0
    if ($storeKey -eq "noon_eg" -and (-not $anyValidInStock) -and $searchBlock -and $searchBlock.FetchStatus -eq "OK") {
        $candUrls = @($searchBlock.PS5_Console_Candidates -split '\s*\|\s*')
        $chosenCandUrl = $cfg.SearchUrl
        foreach ($cu in $candUrls) {
            $cp = $cu -split " => ", 2
            if ($cp.Count -eq 2 -and (Test-ValidPs5SlimDisc1Tb -TitleAndSpecs ($cp[0] + " " + $cp[1]) -IsVerifiedDirect $false -StoreKey "noon_eg")) {
                $chosenCandUrl = $cp[1].Trim()
                break
            }
        }
        $sSignals = [string]$searchBlock.Price_Stock_Signals
        $sVis = [string]$searchBlock.VisibleText
        $cardPrice = Extract-PriceFromBlock -JsonLdObjects @() -Signals $sSignals -VisibleText $sVis
        $hasLiveCardStock = [regex]::IsMatch("$sSignals $sVis", "(?i)only \d+ left in stock|get it by|add to cart")
        if ($null -ne $cardPrice -and $cardPrice -ge 30000 -and $hasLiveCardStock -and $candUrls.Count -gt 0) {
            $candidates.Add(@{
                reachable     = $true
                fetch_status  = "ok"
                valid_model   = $true
                in_stock      = $true
                stock_channel = "Online / Alexandria Delivery"
                price_egp     = $cardPrice
                model         = "Sony PlayStation 5 Slim Disc 1TB"
                url           = $chosenCandUrl
                evidence      = "Search-card fallback ($cardPrice EGP)"
            })
        }
    }

    # Check if any search/category block for this store loaded cleanly
    $searchBlockReachable = $false
    foreach ($sbKey in $storeBlocks.Keys) {
        if ($sbKey -eq $storeKey -or $sbKey -eq $savedBlockKey) { continue }
        $sb = $storeBlocks[$sbKey]
        $sbParent = if ($sb.ParentStore) { [string]$sb.ParentStore } else { "" }
        $prefixMatch = ($sbParent -eq $storeKey) -or ((-not $sbParent) -and ($sbKey.StartsWith("${storeKey}_") -or ($storeKey -eq "vodafone_egypt" -and $sbKey.StartsWith("vodafone_")) -or ($storeKey -eq "amazon_eg" -and $sbKey.StartsWith("amazon_")) -or ($storeKey -eq "noon_eg" -and $sbKey.StartsWith("noon_")) -or ($storeKey -eq "games_world_eg" -and $sbKey.StartsWith("games_world_")) -or ($storeKey -eq "2b_egypt" -and $sbKey.StartsWith("2b_")) -or ($storeKey -eq "carrefour_eg" -and $sbKey.StartsWith("carrefour_"))))
        if ($prefixMatch -and $sb.FetchStatus -eq "OK" -and ([string]$sb.VisibleText).Length -ge 800) {
            $searchBlockReachable = $true
            break
        }
    }

    $validInStock = @($candidates | Where-Object { $_.valid_model -and $_.in_stock } | Sort-Object { if ($null -ne $_.price_egp) { [double]$_.price_egp } else { 999999.0 } })
    $validAny = @($candidates | Where-Object { $_.valid_model } | Sort-Object { if ($null -ne $_.price_egp) { [double]$_.price_egp } else { 999999.0 } })
    $reachableAny = @($candidates | Where-Object { $_.reachable })

    $winner = $null
    if ($validInStock.Count -gt 0) {
        $winner = $validInStock[0]
    } elseif ($validAny.Count -gt 0) {
        $winner = $validAny[0]
    } elseif ($reachableAny.Count -gt 0) {
        $winner = $reachableAny[0]
    } elseif ($searchBlockReachable -and (-not ($prevEntry -and $prevEntry.in_stock))) {
        $winner = @{
            reachable     = $true
            fetch_status  = "ok"
            valid_model   = $false
            in_stock      = $false
            stock_channel = "Out of stock"
            price_egp     = if ($prevEntry) { $prevEntry.price_egp } else { $null }
            model         = if ($prevEntry -and $prevEntry.model) { $prevEntry.model } else { "No PS5 Slim Disc 1TB listed" }
            url           = if ($prevEntry -and $prevEntry.url) { $prevEntry.url } else { $cfg.DirectUrl }
            evidence      = "Catalog/search page loaded cleanly with no PS5 Slim Disc 1TB listed"
        }
    } else {
        $winner = @{
            reachable     = $false
            fetch_status  = "blocked"
            valid_model   = $false
            in_stock      = if ($prevEntry) { [bool]$prevEntry.in_stock } else { $false }
            stock_channel = if ($prevEntry -and $prevEntry.in_stock) { "Online / Alexandria Delivery" } else { "Out of stock" }
            price_egp     = if ($prevEntry) { $prevEntry.price_egp } else { $null }
            model         = if ($prevEntry -and $prevEntry.model) { $prevEntry.model } else { $null }
            url           = if ($prevEntry -and $prevEntry.url) { $prevEntry.url } else { $cfg.DirectUrl }
            evidence      = "All URLs failed/blocked; preserved previous status"
        }
    }

    # Check if valid listing differs from known direct/saved URLs -> flag is_new_ad
    $winUrlClean = if ($winner.url) { ([string]$winner.url).Split("#")[0] } else { "" }
    $directClean = if ($cfg.DirectUrl) { $cfg.DirectUrl.Split("#")[0] } else { "" }
    $prevUrlClean = if ($prevEntry -and $prevEntry.url) { ([string]$prevEntry.url).Split("#")[0] } else { "" }
    $isNewAd = ($winner.valid_model -and $winUrlClean -and ($winUrlClean -ne $directClean) -and ($winUrlClean -ne $prevUrlClean))

    # Preserve non-PS5 category model/price safely when page had no PS5 Slim Disc 1TB listed
    if ($winner.reachable -and (-not $winner.valid_model)) {
        $winnerModel = if ($prevEntry -and $prevEntry.model) { [string]$prevEntry.model } else { "No PS5 Slim Disc 1TB listed" }
        $winnerPrice = if ($prevEntry) { $prevEntry.price_egp } else { $null }
        $winnerUrl = if ($prevEntry -and $prevEntry.url) { [string]$prevEntry.url } else { $null }
        $winnerInStock = $false
    } else {
        $winnerModel = $winner.model
        $winnerPrice = $winner.price_egp
        $winnerUrl = $winner.url
        $winnerInStock = [bool]$winner.in_stock
    }

    $draftStores[$storeKey] = [ordered]@{
        store_name    = $cfg.Name
        model         = $winnerModel
        price_egp     = $winnerPrice
        valid_model   = [bool]$winner.valid_model
        in_stock      = $winnerInStock
        stock_channel = $winner.stock_channel
        url           = $winnerUrl
        is_new_ad     = [bool]$isNewAd
        fetch_status  = $winner.fetch_status
        evidence      = $winner.evidence
    }

    if ($winnerInStock -and $null -ne $winnerPrice -and [double]$winnerPrice -ge 30000 -and $activeStoreOffers.ContainsKey($storeKey)) {
        $qInfo = $activeStoreOffers[$storeKey]
        foreach ($tenure in @(24, 18)) {
            if ($qInfo.tenures -contains $tenure) {
                $monthly = [Math]::Round(([double]$winnerPrice) / $tenure, 2)
                if ($monthly -lt 3000.0) {
                    $proposedMatches.Add(@{
                        store_key = $storeKey
                        price_egp = $winnerPrice
                        tenure    = $tenure
                        monthly   = $monthly
                        expiry    = $qInfo.expiry
                    })
                    break
                }
            }
        }
    }
}

function New-CleanStringList {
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
    $outList = New-Object System.Collections.Generic.List[string]
    foreach ($a in $arr) { $outList.Add($a) }
    return ,$outList
}

$draft = [ordered]@{
    generated_at_utc             = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    today_cairo                  = $TodayCairo
    pending_github_alert_was     = [bool]$StateObj.pending_github_alert
    pending_github_alert_summary = $StateObj.last_github_alert_summary
    qnb_new_doc_links            = $qnbNewDocLinks
    qnb_all_doc_links            = (New-CleanStringList $qnbAllDocLinksList)
    qnb_brand_new_doc_links      = (New-CleanStringList $qnbBrandNewDocLinksList)
    qnb_pdf_hashes               = $qnbPdfHashes
    qnb_pdf_meta                 = $qnbPdfMeta
    qnb_offers                   = [ordered]@{
        qnb_nov_2026_18_24m         = (New-CleanStringList $qualNovSet)
        qnb_dec_2026_18_24m         = (New-CleanStringList $qualDecSet)
        qnb_dec_2026_non_qualifying = (New-CleanStringList $nonQualSet)
        qnb_news_alerts             = (New-CleanStringList $newsAlertUrls)
        evidence_notes              = ($evidenceNotes -join " | ")
    }
    nbe_enabled                  = [bool]$EnableNbe
    nbe_offers                   = [ordered]@{
        nbe_dec_2026_18_24m         = (New-CleanStringList $nbeQualDecSet)
        nbe_dec_2026_non_qualifying = (New-CleanStringList $nbeNonQualSet)
        nbe_news_alerts             = (New-CleanStringList $nbeNewsAlertUrls)
        nbe_page_hashes             = $nbePageHashes
        nbe_channels                = $nbeChannels
        evidence_notes              = ($nbeEvidenceNotes -join " | ")
    }
    stores                       = $draftStores
    proposed_matches             = $proposedMatches
}

$jsonOut = ($draft | ConvertTo-Json -Depth 10) + "`n"
[System.IO.File]::WriteAllText($DraftFile, $jsonOut, (New-Object System.Text.UTF8Encoding($false)))
Write-Host "Phase 1 Draft written to $DraftFile"
exit 0
