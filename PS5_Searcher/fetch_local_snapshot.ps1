[CmdletBinding()]
param()

$ErrorActionPreference = "Continue"
$SearcherDir = $PSScriptRoot
$RepoRoot = Split-Path -Parent $SearcherDir
$LogDir = Join-Path $RepoRoot "logs"
$PdfDir = Join-Path $LogDir "qnb_pdfs"
$SnapshotFile = Join-Path $LogDir "latest_snapshot.txt"
$HashFile = Join-Path $LogDir "qnb_pdf_hashes.json"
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

foreach ($d in @($LogDir, $PdfDir)) {
    if (-not (Test-Path $d)) {
        New-Item -ItemType Directory -Path $d -Force | Out-Null
    }
}

$CurlExe = "C:\Windows\System32\curl.exe"
$UserAgent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

$EdgeExe = @(
    "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "C:\Program Files\Microsoft\Edge\Application\msedge.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

$ChromeExe = @(
    "C:\Program Files\Google\Chrome\Application\chrome.exe",
    "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

$PrimaryBrowser = if ($ChromeExe) { $ChromeExe } else { $EdgeExe }

function Decode-FullText {
    param(
        [string]$Html,
        [switch]$StripChrome
    )
    if (-not $Html) { return "" }
    $work = [regex]::Replace($Html, "(?is)<script\b[^>]*>.*?</script>|<style\b[^>]*>.*?</style>|<noscript\b[^>]*>.*?</noscript>|<svg\b[^>]*>.*?</svg>", " ")
    if ($StripChrome) {
        $mainStripped = [regex]::Replace($work, "(?is)<header\b[^>]*>.*?</header>|<nav\b[^>]*>.*?</nav>|<footer\b[^>]*>.*?</footer>", " ")
        $textStripped = [regex]::Replace($mainStripped, "(?s)<[^>]+>", " ")
        $decodedStripped = [regex]::Replace([System.Net.WebUtility]::HtmlDecode($textStripped), "\s+", " ").Trim()
        if ($decodedStripped.Length -ge 400) {
            return $decodedStripped
        }
    }
    $textOnly = [regex]::Replace($work, "(?s)<[^>]+>", " ")
    $decoded = [System.Net.WebUtility]::HtmlDecode($textOnly)
    return [regex]::Replace($decoded, "\s+", " ").Trim()
}

function Clean-HtmlText {
    param(
        [string]$FullText,
        [int]$MaxChars = 6000
    )
    if (-not $FullText) { return "" }
    if ($FullText.Length -gt $MaxChars) {
        return $FullText.Substring(0, $MaxChars)
    }
    return $FullText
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

function Test-BlockedPage {
    param(
        [string]$Html,
        [string]$FullText
    )
    if (-not $FullText -or $FullText.Trim().Length -lt 250) {
        return "empty_or_short_page"
    }
    $combined = ($Html + "`n" + $FullText).ToLower()
    $markers = @(
        "sorry! something went wrong",
        "dogs of amazon",
        "to discuss automated access",
        "enter the characters you see below",
        "type the characters you see in this image",
        "robot check",
        "api-services-support@amazon.com",
        "verify you are human",
        "cf-turnstile",
        "just a moment...",
        "attention required! | cloudflare",
        "checking your browser",
        "enable javascript and cookies to continue",
        "access denied",
        "request blocked",
        "you have been blocked",
        "pardon our interruption",
        "403 forbidden"
    )
    foreach ($m in $markers) {
        if ($combined.Contains($m)) { return "marker:$m" }
    }
    return $null
}

function Collect-JsonLdNodes {
    param(
        [object]$Node,
        [System.Collections.Generic.List[object]]$OutList
    )
    if ($null -eq $Node) { return }
    if ($Node -is [System.Array]) {
        foreach ($item in $Node) { Collect-JsonLdNodes -Node $item -OutList $OutList }
    } elseif ($Node -is [psobject] -or $Node -is [System.Collections.IDictionary]) {
        $OutList.Add($Node)
        if ($Node.PSObject.Properties["@graph"]) {
            Collect-JsonLdNodes -Node $Node."@graph" -OutList $OutList
        }
    }
}

function Extract-Metadata {
    param(
        [string]$Html,
        [string]$BaseUrl
    )
    if (-not $Html) { return @{ Title = ""; JsonLd = ""; ItemListUrls = @() } }
    $titleMatch = [regex]::Match($Html, "(?is)<title\b[^>]*>(.*?)</title>")
    $title = if ($titleMatch.Success) { [System.Net.WebUtility]::HtmlDecode($titleMatch.Groups[1].Value.Trim()) } else { "" }

    $ldMatches = [regex]::Matches($Html, '(?is)<script[^>]*type=["'']application/ld\+json["''][^>]*>(.*?)</script>')
    $ldSummaries = New-Object System.Collections.Generic.List[string]
    $itemListUrls = New-Object System.Collections.Generic.List[string]
    $seenItemUrls = New-Object System.Collections.Generic.HashSet[string]
    $baseUri = $null
    try { $baseUri = [Uri]$BaseUrl } catch {}

    foreach ($m in $ldMatches) {
        $raw = $m.Groups[1].Value.Trim()
        if (-not $raw) { continue }
        try {
            $parsed = $raw | ConvertFrom-Json -ErrorAction Stop
        } catch {
            continue
        }
        $nodes = New-Object System.Collections.Generic.List[object]
        Collect-JsonLdNodes -Node $parsed -OutList $nodes
        foreach ($node in $nodes) {
            $types = @($node."@type") -join ","
            if ($types -match "Product") {
                $offers = @($node.offers)
                $offerSummaries = @()
                foreach ($of in $offers) {
                    if ($null -eq $of) { continue }
                    $offerSummaries += (@{
                        price         = $of.price
                        priceCurrency = $of.priceCurrency
                        availability  = $of.availability
                        itemCondition = $of.itemCondition
                    } | ConvertTo-Json -Compress)
                }
                $compact = [ordered]@{
                    name   = $node.name
                    sku    = $node.sku
                    url    = $node.url
                    offers = $offerSummaries
                } | ConvertTo-Json -Compress
                $ldSummaries.Add($compact)
                if ($node.url -and $baseUri) {
                    try {
                        $abs = (New-Object Uri($baseUri, [string]$node.url)).AbsoluteUri.Split("#")[0]
                        if ($seenItemUrls.Add($abs)) {
                            $itemListUrls.Add("$($node.name) => $abs")
                        }
                    } catch {}
                }
            } elseif ($types -match "ItemList" -and $node.itemListElement) {
                foreach ($el in @($node.itemListElement)) {
                    $itm = if ($el.item) { $el.item } else { $el }
                    $rawU = if ($itm.url) { [string]$itm.url } elseif ($el.url) { [string]$el.url } else { "" }
                    if (-not $rawU -or -not $baseUri) { continue }
                    try {
                        $abs = (New-Object Uri($baseUri, $rawU)).AbsoluteUri.Split("#")[0]
                        if ($seenItemUrls.Add($abs) -and $itemListUrls.Count -lt 25) {
                            $nm = if ($itm.name) { [string]$itm.name } elseif ($el.name) { [string]$el.name } else { "" }
                            $itemListUrls.Add("$nm => $abs")
                        }
                    } catch {}
                }
            }
        }
    }
    return @{
        Title        = $title
        JsonLd       = ($ldSummaries -join " | ")
        ItemListUrls = $itemListUrls.ToArray()
    }
}

function Extract-PriceStockSignals {
    param([string]$FullText)
    if (-not $FullText) { return "" }
    $signals = New-Object System.Collections.Generic.List[string]
    $seen = New-Object System.Collections.Generic.HashSet[string]

    $priceRegex = '(?i)(?:egp|le)\s*[0-9]{2},[0-9]{3}(?:\.[0-9]{1,2})?|[0-9]{2},[0-9]{3}(?:\.[0-9]{1,2})?\s*(?:egp|le)'
    foreach ($m in ([regex]::Matches($FullText, $priceRegex) | Select-Object -First 15)) {
        $start = [Math]::Max(0, $m.Index - 45)
        $len = [Math]::Min($FullText.Length - $start, $m.Length + 90)
        $snip = $FullText.Substring($start, $len).Trim()
        if ($seen.Add("P:$snip")) { $signals.Add("PRICE: $snip") }
    }

    $stockRegex = '(?i)\b(?:add to cart|buy now|in stock|out of stock|sold out|quantity not available|notify me|notify when available|currently unavailable|this device is out of stock|available in nearby stores|only \d+ left)\b'
    foreach ($m in ([regex]::Matches($FullText, $stockRegex) | Select-Object -First 15)) {
        $start = [Math]::Max(0, $m.Index - 45)
        $len = [Math]::Min($FullText.Length - $start, $m.Length + 90)
        $snip = $FullText.Substring($start, $len).Trim()
        if ($seen.Add("S:$snip")) { $signals.Add("STOCK: $snip") }
    }
    return ($signals -join " || ")
}

function Extract-AlexandriaSnippets {
    param(
        [string]$FullText,
        [string]$BodyText = ""
    )
    $srcText = if ($BodyText) { $BodyText } else { $FullText }
    if (-not $srcText) { return @() }
    $keywords = @(
        "alexandria", "smouha", "semouha", "san stefano", "sanstefano",
        "city centre", "gleem", "louran", "stanley", "sidi gaber",
        "miami", "roushdy", "kafr abdo", "mandara", "agamy",
        "الإسكندرية", "الاسكندرية", "سموحة", "سان ستيفانو", "سيدي جابر", "ميامي", "رشدي", "لوران", "جليم"
    )
    $snippets = New-Object System.Collections.Generic.List[string]
    $seen = New-Object System.Collections.Generic.HashSet[string]
    foreach ($kw in $keywords) {
        $pattern = [regex]::Escape($kw)
        $matches = [regex]::Matches($srcText, $pattern, [System.Text.RegularExpressions.RegexOptions]::IgnoreCase)
        foreach ($m in $matches) {
            $start = [Math]::Max(0, $m.Index - 50)
            $len = [Math]::Min($srcText.Length - $start, 140)
            $snip = $srcText.Substring($start, $len).Trim()
            if ($snip -match "(?i)all stores|our stores|store locator|call directions|hotline") { continue }
            if ($seen.Add($snip)) {
                $snippets.Add($snip)
                if ($snippets.Count -ge 6) { return $snippets }
            }
        }
    }
    return $snippets
}

function Extract-Ps5Candidates {
    param(
        [string]$Html,
        [string]$BaseUrl,
        [string[]]$ItemListUrls = @()
    )
    if (-not $Html) { return @() }
    $baseUri = [Uri]$BaseUrl
    $links = New-Object System.Collections.Generic.List[string]
    $seen = New-Object System.Collections.Generic.HashSet[string]

    foreach ($entry in $ItemListUrls) {
        $parts = $entry -split " => ", 2
        if ($parts.Count -eq 2) {
            $abs = $parts[1].Trim()
            $low = ($parts[0] + " " + $abs).ToLower()
            if ($low -match "playstation|ps5" -and $low -notmatch "digital|825|ps5 pro|ps5-pro|playstation 5 pro|playstation-5-pro|playstation 4|playstation-4|playstation4|\bps4\b|digital-console|digital console|controller-for|charging|cooling|\bstand\b|cover|headset|ssd|vr2|portal|psn|fc-27|fc24|fifa|wolverine|onimusha|control-resonant|used|open sealed|open-sealed|opensealed|open-box|display unit|display-unit|demo unit|demo-unit|floor model|pre owned|preowned|like new|second hand|secondhand|مفتوح|جهاز عرض|قطعة عرض|كسر زيرو") {
                if ($seen.Add($abs)) { $links.Add($entry) }
            }
        }
    }

    $matches = [regex]::Matches($Html, '(?is)<a\b([^>]*)>(.*?)</a>')
    foreach ($m in $matches) {
        $attrs = $m.Groups[1].Value
        $hrefMatch = [regex]::Match($attrs, '(?is)\bhref=["'']([^"'']+)["'']')
        if (-not $hrefMatch.Success) { continue }
        $hrefRaw = [System.Net.WebUtility]::HtmlDecode($hrefMatch.Groups[1].Value.Trim())
        if ($hrefRaw -match '^(javascript:|#|mailto:)') { continue }
        try {
            $abs = (New-Object Uri($baseUri, $hrefRaw)).AbsoluteUri.Split("#")[0]
        } catch {
            continue
        }
        $lowUrl = $abs.ToLower()
        if ($lowUrl -match 'ap/signin|ap/register|customerreviews|/ar/|members/login|\brh=|\bordered=|\bsort=|search\?page=|/category/|/sub-category/|/collections/|/product-category/|\$store|typedqueryurl|/ps5-games|/ps5-used-games|/digital-card/') { continue }

        $altMatches = [regex]::Matches($m.Groups[2].Value, '(?is)\balt=["'']([^"'']+)["'']')
        $altText = ($altMatches | ForEach-Object { [System.Net.WebUtility]::HtmlDecode($_.Groups[1].Value.Trim()) }) -join " "
        $inner = [regex]::Replace($m.Groups[2].Value, "(?s)<[^>]+>", " ")
        $inner = [regex]::Replace([System.Net.WebUtility]::HtmlDecode($inner), "\s+", " ").Trim()
        $slug = [System.Net.WebUtility]::UrlDecode(([Uri]$abs).AbsolutePath).Replace("-", " ").Replace("_", " ")
        $combined = "$inner $altText $slug".ToLower()

        if ($combined -notmatch "playstation 5|playstation-5|ps5|بلايستيشن 5") { continue }
        if ($combined -match "digital edition|digital-edition|825gb|825 gb|825-gb|ps5 pro|ps5-pro|playstation 5 pro|playstation-5-pro|playstation 4|playstation-4|playstation4|\bps4\b|digital-console|digital console|refurbished|pre-owned|used|open box|open sealed|open-sealed|opensealed|open-box|display unit|display-unit|demo unit|demo-unit|floor model|pre owned|preowned|like new|second hand|secondhand|controller for|controller-for|charging|cooling|\bstand\b|plate|cover|headset|portable ssd|external ssd|sandisk|vr2|ps-vr2|portal|psn|gift card|lunchbox|fc 27|fc24|fifa|wolverine|onimusha|control resonant|gran turismo|sackboy|uncharted|ratchet|xbox|nintendo|switch|meta quest|مستعمل|ديجيتال|مفتوح|جهاز عرض|قطعة عرض|كسر زيرو") { continue }
        if ($combined -notmatch "console|slim|cfi-2|cfi2|1tb|1 tb|standard|disc|cd|جهاز|سليم|1 تيرا|1تيرا|الاقراص|أقراص") { continue }

        if ($seen.Add($abs)) {
            $labelSrc = if ($inner) { $inner } elseif ($altText) { $altText } else { $slug.Trim() }
            $label = if ($labelSrc.Length -gt 100) { $labelSrc.Substring(0, 100) } else { $labelSrc }
            $links.Add("$label => $abs")
            if ($links.Count -ge 25) { break }
        }
    }
    return $links
}

function Extract-QnbContextSnippets {
    param(
        [string]$FullText,
        [int]$Window = 450
    )
    if (-not $FullText) { return "" }
    $lower = $FullText.ToLower()
    $snippets = New-Object System.Collections.Generic.List[string]
    $idx = $lower.IndexOf("qnb")
    $lastEnd = -1
    while ($idx -ne -1) {
        $start = [Math]::Max(0, $idx - $Window)
        $end = [Math]::Min($FullText.Length, $idx + $Window)
        if ($start -le $lastEnd -and $snippets.Count -gt 0) {
            $snippets[$snippets.Count - 1] = $snippets[$snippets.Count - 1] + $FullText.Substring($lastEnd, $end - $lastEnd)
        } else {
            $snippets.Add($FullText.Substring($start, $end - $start))
        }
        $lastEnd = $end
        $idx = $lower.IndexOf("qnb", $idx + 3)
        if ($snippets.Count -ge 6) { break }
    }
    return ($snippets -join " ... ")
}

function Extract-NbeContextSnippets {
    param(
        [string]$FullText,
        [int]$Window = 450
    )
    if (-not $FullText) { return "" }
    $rx = [regex]'(?i)\b(?:nbe|national bank of egypt)\b|ahly|الأهلي'
    $matches = $rx.Matches($FullText)
    if ($matches.Count -eq 0) { return "" }
    $snippets = New-Object System.Collections.Generic.List[string]
    $lastEnd = -1
    foreach ($m in $matches) {
        $start = [Math]::Max(0, $m.Index - $Window)
        $end = [Math]::Min($FullText.Length, $m.Index + $m.Length + $Window)
        if ($start -le $lastEnd -and $snippets.Count -gt 0) {
            $snippets[$snippets.Count - 1] = $snippets[$snippets.Count - 1] + $FullText.Substring($lastEnd, $end - $lastEnd)
        } else {
            $snippets.Add($FullText.Substring($start, $end - $start))
        }
        $lastEnd = $end
        if ($snippets.Count -ge 6) { break }
    }
    return ($snippets -join " ... ")
}

function Resolve-SnapshotNbeMerchantKey {
    param([string]$MerchantCell)
    if (-not $MerchantCell) { return $null }
    $norm = ([regex]::Replace($MerchantCell.ToLower(), "\s+", " ")).Trim()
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

function Extract-NbeTableRows {
    param([string]$Html)
    $rowsOut = New-Object System.Collections.Generic.List[string]
    if (-not $Html) { return @{ Rows = @(); Hash = "" } }
    foreach ($tr in [regex]::Matches($Html, '(?is)<tr\b[^>]*>(.*?)</tr>')) {
        $cells = @()
        foreach ($td in [regex]::Matches($tr.Groups[1].Value, '(?is)<td\b[^>]*>(.*?)</td>')) {
            $cellTxt = [System.Net.WebUtility]::HtmlDecode(([regex]::Replace($td.Groups[1].Value, '(?is)<[^>]+>', ' ')))
            $cellTxt = ([regex]::Replace($cellTxt, '\s+', ' ')).Replace('|', '/').Trim()
            $cells += $cellTxt
        }
        if ($cells.Count -lt 2) { continue }
        $mKey = Resolve-SnapshotNbeMerchantKey -MerchantCell $cells[0]
        if (-not $mKey) { continue }
        $rowsOut.Add(($cells -join " | "))
    }
    $sorted = @($rowsOut | Sort-Object -Unique)
    $joined = $sorted -join "`n"
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $bytes = [System.Text.Encoding]::UTF8.GetBytes($joined)
        $hashBytes = $sha.ComputeHash($bytes)
        $hashHex = ([System.BitConverter]::ToString($hashBytes)).Replace("-", "").ToUpperInvariant()
    } finally {
        $sha.Dispose()
    }
    return @{ Rows = $sorted; Hash = $hashHex }
}

function Get-RenderedDom {
    param(
        [string]$Url,
        [int]$TimeoutMs = 22000,
        [int]$BudgetMs = 8000,
        [string]$BrowserPath = $PrimaryBrowser,
        [bool]$AllowHttp2 = $false
    )
    if (-not $BrowserPath) { return $null }
    $http2Flag = if ($AllowHttp2) { "" } else { "--disable-http2 " }
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $BrowserPath
    $psi.Arguments = "--headless=new --disable-gpu --no-first-run --disable-extensions ${http2Flag}--disable-blink-features=AutomationControlled --user-agent=`"$UserAgent`" --window-size=1366,900 --virtual-time-budget=$BudgetMs --dump-dom `"$Url`""
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8

    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $psi
    $null = $proc.Start()
    $outTask = $proc.StandardOutput.ReadToEndAsync()
    $errTask = $proc.StandardError.ReadToEndAsync()

    if (-not $proc.WaitForExit($TimeoutMs)) {
        try { & taskkill.exe /PID $proc.Id /T /F 2>$null | Out-Null } catch {}
        try { $proc.Kill() } catch {}
        return $null
    }
    $null = $outTask.Wait(2000)
    $null = $errTask.Wait(1000)
    return $outTask.Result
}

function Invoke-ParallelDomBatch {
    param(
        [object[]]$Jobs,
        [int]$BatchSize = 3
    )
    $results = @{}
    if (-not $Jobs -or $Jobs.Count -eq 0) { return $results }

    $jsOnlyRegex = '(?i)(nbe\.com\.eg|eshop\.vodafone\.com\.eg|noon\.com|carrefouregypt\.com|dubaiphone\.net|rayashop\.com)'
    $httpCandidates = New-Object System.Collections.Generic.List[object]
    $chromeQueue = New-Object System.Collections.Generic.List[object]
    $skippedHttpKeys = New-Object System.Collections.Generic.HashSet[string]

    foreach ($j in $Jobs) {
        if ([string]$j.Url -match $jsOnlyRegex) {
            $null = $skippedHttpKeys.Add([string]$j.Key)
            $chromeQueue.Add($j)
        } else {
            $httpCandidates.Add($j)
        }
    }

    # Pass 1: Fast Parallel HTTP via curl.exe (8 concurrent, 9s cap)
    $httpBatchSize = 8
    for ($hIdx = 0; $hIdx -lt $httpCandidates.Count; $hIdx += $httpBatchSize) {
        $hEnd = [Math]::Min($httpCandidates.Count - 1, $hIdx + $httpBatchSize - 1)
        $hBatch = @($httpCandidates[$hIdx..$hEnd])
        $hProcs = @()

        foreach ($j in $hBatch) {
            $psi = New-Object System.Diagnostics.ProcessStartInfo
            $psi.FileName = $CurlExe
            $psi.Arguments = "-sSL --max-time 9 -A `"$UserAgent`" `"$($j.Url)`""
            $psi.RedirectStandardOutput = $true
            $psi.RedirectStandardError = $true
            $psi.UseShellExecute = $false
            $psi.CreateNoWindow = $true
            $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8

            $p = New-Object System.Diagnostics.Process
            $p.StartInfo = $psi
            $null = $p.Start()
            $hProcs += @{
                Key     = $j.Key
                Job     = $j
                Proc    = $p
                OutTask = $p.StandardOutput.ReadToEndAsync()
                ErrTask = $p.StandardError.ReadToEndAsync()
                Start   = Get-Date
            }
        }

        foreach ($item in $hProcs) {
            $j = $item.Job
            $html = $null
            $elapsed = ((Get-Date) - $item.Start).TotalMilliseconds
            $remMs = [Math]::Max(500, [int](11000 - $elapsed))
            if (-not $item.Proc.WaitForExit($remMs)) {
                try { & taskkill.exe /PID $item.Proc.Id /T /F 2>$null | Out-Null } catch {}
                try { $item.Proc.Kill() } catch {}
            } else {
                $null = $item.OutTask.Wait(1500)
                $null = $item.ErrTask.Wait(500)
                $html = $item.OutTask.Result
            }
            $accepted = $false
            if ($html -and $html.Length -ge 4000) {
                $txt = Decode-FullText -Html $html
                $blk = Test-BlockedPage -Html $html -FullText $txt
                if ($null -eq $blk) {
                    $results[$j.Key] = $html
                    $accepted = $true
                }
            }
            if (-not $accepted) {
                $chromeQueue.Add($j)
            }
        }
    }

    # Pass 2: Selective Headless Chrome (max 3 concurrent, clean tree-kill on timeout)
    $chromeBatchSize = [Math]::Min(3, [Math]::Max(1, $BatchSize))
    for ($i = 0; $i -lt $chromeQueue.Count; $i += $chromeBatchSize) {
        $endIdx = [Math]::Min($chromeQueue.Count - 1, $i + $chromeBatchSize - 1)
        $batch = @($chromeQueue[$i..$endIdx])
        $procs = @()

        foreach ($j in $batch) {
            if (-not $PrimaryBrowser) {
                $procs += @{ Key = $j.Key; Job = $j; Proc = $null; OutTask = $null; Html = $null }
                continue
            }
            $useHttp2 = [bool]$j.AllowHttp2
            $http2Flag = if ($useHttp2) { "" } else { "--disable-http2 " }
            $psi = New-Object System.Diagnostics.ProcessStartInfo
            $psi.FileName = $PrimaryBrowser
            $psi.Arguments = "--headless=new --disable-gpu --no-first-run --disable-extensions ${http2Flag}--disable-blink-features=AutomationControlled --user-agent=`"$UserAgent`" --window-size=1366,900 --virtual-time-budget=$($j.Budget) --dump-dom `"$($j.Url)`""
            $psi.RedirectStandardOutput = $true
            $psi.RedirectStandardError = $true
            $psi.UseShellExecute = $false
            $psi.CreateNoWindow = $true
            $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8

            $p = New-Object System.Diagnostics.Process
            $p.StartInfo = $psi
            $null = $p.Start()
            $procs += @{
                Key     = $j.Key
                Job     = $j
                Proc    = $p
                OutTask = $p.StandardOutput.ReadToEndAsync()
                ErrTask = $p.StandardError.ReadToEndAsync()
                Start   = Get-Date
            }
        }

        foreach ($item in $procs) {
            $j = $item.Job
            $html = $null
            if ($item.Proc) {
                $elapsed = ((Get-Date) - $item.Start).TotalMilliseconds
                $remaining = [Math]::Max(500, [int]($j.Timeout - $elapsed))
                if (-not $item.Proc.WaitForExit($remaining)) {
                    try { & taskkill.exe /PID $item.Proc.Id /T /F 2>$null | Out-Null } catch {}
                    try { $item.Proc.Kill() } catch {}
                } else {
                    $null = $item.OutTask.Wait(2000)
                    $null = $item.ErrTask.Wait(1000)
                    $html = $item.OutTask.Result
                }
            }
            if ((-not $html -or $html.Length -lt 500) -and -not $j.NoFallback -and $skippedHttpKeys.Contains([string]$j.Key)) {
                $html = (& $CurlExe -sSL --max-time 9 -A $UserAgent $j.Url 2>$null) -join "`n"
            }
            $results[$item.Key] = $html
        }
    }
    return $results
}

$lines = New-Object System.Collections.Generic.List[string]
$lines.Add("=== LOCAL SNAPSHOT GENERATED AT $((Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')) ===")
$lines.Add("PrimaryBrowser: $PrimaryBrowser | EdgeFallback: $EdgeExe")
$lines.Add("")

# Load QNB baseline hashes & doc links from state.json (fallback to logs/qnb_pdf_hashes.json)
$stateObj = $null
$stateKnownDocLinks = New-Object System.Collections.Generic.HashSet[string]
$prevHashes = @{}
if (Test-Path $StateFile) {
    try {
        $stateObj = Get-Content -Path $StateFile -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($stateObj -and $stateObj.seen_offers) {
            if ($stateObj.seen_offers.qnb_known_doc_links) {
                foreach ($u in @($stateObj.seen_offers.qnb_known_doc_links)) {
                    $su = ([string]$u).Trim()
                    if ($su) { $null = $stateKnownDocLinks.Add($su) }
                }
            }
            if ($stateObj.seen_offers.qnb_pdf_hashes) {
                foreach ($p in $stateObj.seen_offers.qnb_pdf_hashes.PSObject.Properties) {
                    $prevHashes[$p.Name] = ([string]$p.Value).ToUpperInvariant()
                }
            }
        }
    } catch {}
}
if ($prevHashes.Count -eq 0 -and (Test-Path $HashFile)) {
    try {
        $prevObj = Get-Content -Path $HashFile -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($p in $prevObj.PSObject.Properties) {
            $prevHashes[$p.Name] = ([string]$p.Value).ToUpperInvariant()
        }
    } catch {}
}

# 1. QNB Main Page
$lines.Add("=== QNB MAIN INSTALLMENT PAGE ===")
$qnbMainUrl = "https://www.qnb.com.eg/sites/qnb/qnbegypt/page/en/enfreeinstall.html"
$qnbHtml = (& $CurlExe -sSL --max-time 15 -A $UserAgent $qnbMainUrl 2>$null) -join "`n"
if (-not $qnbHtml -or $qnbHtml.Length -lt 500) {
    $qnbHtml = Get-RenderedDom -Url $qnbMainUrl
}
$knownPdfDocs = @(
    "enfreeinstallment", "envodaf", "endubaiphone", "endream2000", "en2B",
    "enraya", "enbtech", "enAmazon", "encairosales", "enSwitchPlus",
    "enraneenn", "enpaymo",
    "enGeideaInstallments", "enMobilaty", "enLinkem", "enelaraby", "enabdelazizstores", "enfresh"
)
$brandNewDocLinks = New-Object System.Collections.Generic.List[string]
if ($qnbHtml) {
    $qnbBaseUri = [Uri]$qnbMainUrl
    $allDocUrlsList = New-Object System.Collections.Generic.List[string]
    $seenDocUrls = New-Object System.Collections.Generic.HashSet[string]
    foreach ($dm in [regex]::Matches($qnbHtml, '(?is)href=["'']([^"'']*?/document/en/[^"'']+)["'']')) {
        $rawHref = [System.Net.WebUtility]::HtmlDecode($dm.Groups[1].Value.Trim())
        try {
            $absDoc = (New-Object Uri($qnbBaseUri, $rawHref)).AbsoluteUri.Split("#")[0]
            if ($seenDocUrls.Add($absDoc)) { $allDocUrlsList.Add($absDoc) }
        } catch {}
    }
    $newDocLinks = @($allDocUrlsList | Where-Object {
        $slug = ($_ -split "/")[-1]
        ($knownPdfDocs -notcontains $slug)
    })
    if ($stateKnownDocLinks.Count -gt 0) {
        foreach ($du in $allDocUrlsList) {
            if (-not $stateKnownDocLinks.Contains($du)) { $brandNewDocLinks.Add($du) }
        }
    }
    $lines.Add("QNB_Doc_Links: " + ($allDocUrlsList -join ", "))
    $lines.Add("QNB_All_Doc_Links: " + ($allDocUrlsList -join ", "))
    if ($newDocLinks.Count -gt 0) {
        $lines.Add("QNB_New_Doc_Links: " + ($newDocLinks -join ", "))
    }
    if ($brandNewDocLinks.Count -gt 0) {
        $lines.Add("QNB_Brand_New_Doc_Links: " + ($brandNewDocLinks -join ", "))
    }
    $qnbFullText = Decode-FullText -Html $qnbHtml -StripChrome
    $lines.Add("QNB_Page_Text: " + (Clean-HtmlText -FullText $qnbFullText -MaxChars 4500))
} else {
    $lines.Add("QNB_Page_Status: FAILED_TO_FETCH")
}
$lines.Add("")

# 2. QNB Merchant PDFs (hash & size diff check)
$newHashes = @{}

$qnbDocs = [ordered]@{
    "enfreeinstallment" = "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enfreeinstallment"
    "envodaf"           = "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/envodaf"
    "endubaiphone"      = "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/endubaiphone"
    "endream2000"       = "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/endream2000"
    "en2B"              = "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/en2B"
    "enraya"            = "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enraya"
    "enbtech"           = "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enbtech"
    "enAmazon"          = "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enAmazon"
    "encairosales"      = "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/encairosales"
    "enSwitchPlus"      = "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enSwitchPlus"
    "enraneenn"         = "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enraneenn"
    "enpaymo"           = "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enpaymo"
    "enabdelazizstores" = "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enabdelazizstores"
    "enMobilaty"        = "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enMobilaty"
}

$lines.Add("=== QNB MERCHANT PDFS ===")
foreach ($k in $qnbDocs.Keys) {
    $pdfUrl = $qnbDocs[$k]
    $pdfPath = Join-Path $PdfDir "$k.pdf"
    $tmpPath = "$pdfPath.tmp"
    $httpCode = ""
    $validPdf = $false
    for ($attempt = 1; $attempt -le 2; $attempt++) {
        if (Test-Path $tmpPath) { Remove-Item -Path $tmpPath -Force -ErrorAction SilentlyContinue }
        $httpCode = (& $CurlExe -sSL --max-time 15 -A $UserAgent -w "%{http_code}" -o $tmpPath $pdfUrl 2>$null)
        if ($httpCode -eq "200" -and (Test-ValidPdfFile -Path $tmpPath)) {
            $validPdf = $true
            break
        }
        if ($attempt -eq 1) { Start-Sleep -Seconds 2 }
    }
    if ($validPdf) {
        Move-Item -Path $tmpPath -Destination $pdfPath -Force
        $len = (Get-Item $pdfPath).Length
        $hash = (Get-FileHash -Path $pdfPath -Algorithm SHA256).Hash.ToUpperInvariant()
        $newHashes[$k] = $hash
        $changed = ($prevHashes.ContainsKey($k) -and [string]$prevHashes[$k] -and ($prevHashes[$k].ToUpperInvariant() -ne $hash))
        $lines.Add("${k}: HTTP=200 Bytes=$len SHA256=$hash ChangedSinceLastRun=$changed URL=$pdfUrl")
    } else {
        if (Test-Path $tmpPath) { Remove-Item -Path $tmpPath -Force -ErrorAction SilentlyContinue }
        if ($prevHashes.ContainsKey($k)) { $newHashes[$k] = $prevHashes[$k] }
        $lines.Add("${k}: HTTP=$httpCode INVALID_PDF_SKIPPED URL=$pdfUrl")
    }
}
if ($brandNewDocLinks.Count -gt 0) {
    $dlCount = 0
    foreach ($newDocUrl in $brandNewDocLinks) {
        if ($dlCount -ge 5) { break }
        $rawSlug = ($newDocUrl -split "/")[-1]
        $safeSlug = [regex]::Replace($rawSlug, '[^A-Za-z0-9_\-]', '')
        if (-not $safeSlug -or $qnbDocs.Contains($safeSlug)) { continue }
        $dlCount += 1
        $newPdfPath = Join-Path $PdfDir "$safeSlug.pdf"
        $tmpNewPath = "$newPdfPath.tmp"
        $httpCode = (& $CurlExe -sSL --max-time 15 -A $UserAgent -w "%{http_code}" -o $tmpNewPath $newDocUrl 2>$null)
        if ($httpCode -eq "200" -and (Test-ValidPdfFile -Path $tmpNewPath)) {
            Move-Item -Path $tmpNewPath -Destination $newPdfPath -Force
            $len = (Get-Item $newPdfPath).Length
            $hash = (Get-FileHash -Path $newPdfPath -Algorithm SHA256).Hash.ToUpperInvariant()
            $newHashes[$safeSlug] = $hash
            $lines.Add("${safeSlug}: HTTP=200 Bytes=$len SHA256=$hash ChangedSinceLastRun=True URL=$newDocUrl")
        } else {
            if (Test-Path $tmpNewPath) { Remove-Item -Path $tmpNewPath -Force -ErrorAction SilentlyContinue }
        }
    }
}
$newHashesJson = ($newHashes | ConvertTo-Json)
[System.IO.File]::WriteAllText($HashFile, $newHashesJson, (New-Object System.Text.UTF8Encoding($false)))
$lines.Add("")

# 3. Store Bank Installment Pages (QNB Context)
$storeQnbJobs = @(
    @{ Key = "2b_qnb"; Url = "https://2b.com.eg/en/bank-installment"; Timeout = 22000; Budget = 8000; NoFallback = $false },
    @{ Key = "dubai_phone_qnb"; Url = "https://www.dubaiphone.net/en/qnb"; Timeout = 22000; Budget = 8000; NoFallback = $false },
    @{ Key = "dream_2000_qnb"; Url = "https://dream2000.com/en/pages/new-installment-design"; Timeout = 22000; Budget = 8000; NoFallback = $false },
    @{ Key = "raya_qnb"; Url = "https://www.rayashop.com/en/installment-with-qnb-triple-zero"; Timeout = 22000; Budget = 8000; NoFallback = $false }
)
$storeQnbHtmlMap = Invoke-ParallelDomBatch -Jobs $storeQnbJobs -BatchSize 4
$lines.Add("=== STORE BANK INSTALLMENT PAGES (QNB CONTEXT) ===")
foreach ($sj in $storeQnbJobs) {
    $qHtml = $storeQnbHtmlMap[$sj.Key]
    $lines.Add("--- QNB_PAGE: $($sj.Key) ($($sj.Url)) ---")
    if ($qHtml) {
        $qRaw = Decode-FullText -Html $qHtml
        $block = Test-BlockedPage -Html $qHtml -FullText $qRaw
        if ($block) {
            $lines.Add("FetchStatus: BLOCKED_OR_ERROR ($block)")
        } else {
            $ctx = Extract-QnbContextSnippets -FullText $qRaw -Window 450
            $lines.Add("FetchStatus: OK")
            if ($ctx) { $lines.Add("QNB_Context: $ctx") } else { $lines.Add("QNB_Context: No QNB mention found on page") }
        }
    } else {
        $lines.Add("FetchStatus: FAILED_TO_FETCH")
    }
}
$lines.Add("")

# 4. QNB December 2026 News / Early Announcement RSS Feeds
$lines.Add("=== QNB DECEMBER 2026 NEWS HEADLINES ===")
$rssFeeds = @(
    "https://news.google.com/rss/search?q=QNB+Egypt+installment+December+2026+OR+0%25&hl=en-EG&gl=EG&ceid=EG:en",
    "https://news.google.com/rss/search?q=%D8%AA%D9%82%D8%B3%D9%8A%D8%B7+QNB+%D8%AF%D9%8A%D8%B3%D9%85%D8%A8%D8%B1+2026&hl=ar&gl=EG&ceid=EG:ar"
)
$newsAdded = 0
foreach ($feed in $rssFeeds) {
    try {
        $xmlRaw = (& $CurlExe -sSL --max-time 10 -A $UserAgent $feed 2>$null) -join "`n"
        if ($xmlRaw) {
            [xml]$rssXml = $xmlRaw
            foreach ($item in ($rssXml.rss.channel.item | Select-Object -First 8)) {
                $t = "$($item.title)".Trim()
                $hasInstallment = $t -match "(?i)installment|تقسيط|بدون فوائد|triple zero|free installment"
                $hasDec = ($t -match "(?i)december|dec|ديسمبر") -or ($t -match "2026" -and $hasInstallment)
                $hasZeroOrStore = $t -match "(?i)0%|zero|بدون فوائد|بدون مصاريف|\b18\b|\b24\b|vodafone|dubai phone|\b2b\b|dream 2000|raya|b\.?tech|amazon|noon|cairo sales|switch plus|games2egypt|elghazawy|raneen|miami center|carrefour|abdelaziz|mobilaty"
                if ($t -match "(?i)qnb" -and $hasDec -and $hasInstallment -and $hasZeroOrStore) {
                    $lines.Add("News: $t | $($item.pubDate) | $($item.link)")
                    $newsAdded += 1
                    if ($newsAdded -ge 10) { break }
                }
            }
        }
    } catch {}
    if ($newsAdded -ge 10) { break }
}
if ($newsAdded -eq 0) {
    $lines.Add("News: No QNB December 2026 installment headlines found in RSS.")
}
$lines.Add("")

if ($EnableNbe) {
    # 4b. NBE Official Installment Portals
    $nbePortalJobs = @(
        @{ Key = "nbe_monthly"; Url = "https://www.nbe.com.eg/NBE/E/#/EN/ProductCategory?inParams=%7B%22CategoryID%22%3A%22MonthlyOffers%22%7D"; Timeout = 28000; Budget = 12000; NoFallback = $false; AllowHttp2 = $false },
        @{ Key = "nbe_seasonal"; Url = "https://www.nbe.com.eg/NBE/E/#/EN/ProductCategory?inParams=%7B%22CategoryID%22%3A%22BlackFridayOffers%22%7D"; Timeout = 28000; Budget = 12000; NoFallback = $false; AllowHttp2 = $false }
    )
    $nbePortalHtmlMap = Invoke-ParallelDomBatch -Jobs $nbePortalJobs -BatchSize 2
    $lines.Add("=== NBE OFFICIAL INSTALLMENT PORTALS ===")
    foreach ($nj in $nbePortalJobs) {
        $nHtml = $nbePortalHtmlMap[$nj.Key]
        $lines.Add("--- NBE_PORTAL: $($nj.Key) ($($nj.Url)) ---")
        if ($nHtml) {
            $nRaw = Decode-FullText -Html $nHtml
            $block = Test-BlockedPage -Html $nHtml -FullText $nRaw
            if ($block) {
                $lines.Add("FetchStatus: BLOCKED_OR_ERROR ($block)")
            } else {
                $tbl = Extract-NbeTableRows -Html $nHtml
                $lines.Add("FetchStatus: OK")
                $lines.Add("NBE_Target_Rows_Hash: $($tbl.Hash)")
                if ($tbl.Rows.Count -gt 0) {
                    foreach ($rowLine in $tbl.Rows) {
                        $lines.Add("NBE_ROW: $rowLine")
                    }
                } else {
                    $lines.Add("NBE_ROW: None")
                }
            }
        } else {
            $lines.Add("FetchStatus: FAILED_TO_FETCH")
        }
    }
    $lines.Add("")

    # 4c. Store Bank Installment Pages (NBE Context)
    $storeNbeJobs = @(
        @{ Key = "dubai_phone_nbe"; Url = "https://www.dubaiphone.net/en/nbe"; Timeout = 24000; Budget = 8000; NoFallback = $false; AllowHttp2 = $false },
        @{ Key = "raya_nbe"; Url = "https://www.rayashop.com/en/installment-with-nbe-triple-zero"; Timeout = 24000; Budget = 8000; NoFallback = $false; AllowHttp2 = $false }
    )
    $storeNbeHtmlMap = Invoke-ParallelDomBatch -Jobs $storeNbeJobs -BatchSize 2
    $allStoreNbeEntries = @(
        @{ Key = "dubai_phone_nbe"; Url = "https://www.dubaiphone.net/en/nbe"; Html = $storeNbeHtmlMap["dubai_phone_nbe"] },
        @{ Key = "raya_nbe"; Url = "https://www.rayashop.com/en/installment-with-nbe-triple-zero"; Html = $storeNbeHtmlMap["raya_nbe"] },
        @{ Key = "2b_nbe"; Url = "https://2b.com.eg/en/bank-installment"; Html = $storeQnbHtmlMap["2b_qnb"] },
        @{ Key = "dream_2000_nbe"; Url = "https://dream2000.com/en/pages/new-installment-design"; Html = $storeQnbHtmlMap["dream_2000_qnb"] }
    )
    $lines.Add("=== STORE BANK INSTALLMENT PAGES (NBE CONTEXT) ===")
    foreach ($sn in $allStoreNbeEntries) {
        $nHtml = $sn.Html
        $lines.Add("--- NBE_PAGE: $($sn.Key) ($($sn.Url)) ---")
        if ($nHtml) {
            $nRaw = Decode-FullText -Html $nHtml
            $block = Test-BlockedPage -Html $nHtml -FullText $nRaw
            if ($block) {
                $lines.Add("FetchStatus: BLOCKED_OR_ERROR ($block)")
            } else {
                $nCtx = Extract-NbeContextSnippets -FullText $nRaw -Window 450
                $lines.Add("FetchStatus: OK")
                if ($nCtx) { $lines.Add("NBE_Context: $nCtx") } else { $lines.Add("NBE_Context: No NBE mention found on page") }
            }
        } else {
            $lines.Add("FetchStatus: FAILED_TO_FETCH")
        }
    }
    $lines.Add("")

    # 4d. NBE December 2026 News Headlines
    $lines.Add("=== NBE DECEMBER 2026 NEWS HEADLINES ===")
    $nbeRssFeeds = @(
        "https://news.google.com/rss/search?q=%22National+Bank+of+Egypt%22+OR+NBE+installment+0%25+December+2026&hl=en-EG&gl=EG&ceid=EG:en",
        "https://news.google.com/rss/search?q=%D8%AA%D9%82%D8%B3%D9%8A%D8%B7+%22%D8%A7%D9%84%D8%A8%D9%86%D9%83+%D8%A7%D9%84%D8%A3%D9%87%D9%84%D9%8A%22+%D8%AF%D9%8A%D8%B3%D9%85%D8%A8%D8%B1+2026&hl=ar&gl=EG&ceid=EG:ar"
    )
    $nbeNewsAdded = 0
    foreach ($feed in $nbeRssFeeds) {
        try {
            $xmlRaw = (& $CurlExe -sSL --max-time 10 -A $UserAgent $feed 2>$null) -join "`n"
            if ($xmlRaw) {
                [xml]$rssXml = $xmlRaw
                foreach ($item in ($rssXml.rss.channel.item | Select-Object -First 8)) {
                    $t = "$($item.title)".Trim()
                    $hasNbe = $t -match "(?i)\b(?:nbe|national bank of egypt)\b|الأهلي"
                    $hasInst = $t -match "(?i)installment|تقسيط|بدون فوائد|triple zero|ahly installments"
                    $hasDec = ($t -match "(?i)december|dec|ديسمبر") -or ($t -match "2026" -and $hasInst)
                    $hasZeroOrStore = $t -match "(?i)0%|zero|بدون فوائد|بدون مصاريف|\b18\b|\b24\b|vodafone|dubai phone|\b2b\b|dream 2000|raya|b\.?tech|amazon|noon|cairo sales|switch plus|games2egypt|elghazawy|raneen|miami center|carrefour|abdelaziz|mobilaty"
                    if ($hasNbe -and $hasDec -and $hasInst -and $hasZeroOrStore) {
                        $lines.Add("News: $t | $($item.pubDate) | $($item.link)")
                        $nbeNewsAdded += 1
                        if ($nbeNewsAdded -ge 10) { break }
                    }
                }
            }
        } catch {}
        if ($nbeNewsAdded -ge 10) { break }
    }
    if ($nbeNewsAdded -eq 0) {
        $lines.Add("News: No NBE December 2026 installment headlines found in RSS.")
    }
    $lines.Add("")
}

# 5. Store Pages: Direct URLs + Saved Discovered URLs + Category/Search Pages across all 12 stores
$stores = [ordered]@{
    "dubai_phone"           = @{ Store = "dubai_phone"; Url = "https://www.dubaiphone.net/en/shop/sony-playstation-5-slim-standard-edition-1tb-with-wireless-controller-(ibs)"; Timeout = 22000; Budget = 8000; IsSearch = $false; NoFallback = $false; AllowHttp2 = $false }
    "dubai_phone_search"    = @{ Store = "dubai_phone"; Url = "https://www.dubaiphone.net/en/shop?search=playstation+5"; Timeout = 22000; Budget = 8000; IsSearch = $true; NoFallback = $false; AllowHttp2 = $false }
    "vodafone_search"       = @{ Store = "vodafone_egypt"; Url = "https://eshop.vodafone.com.eg/en/list?categoryUrls=%2Fgaming"; Timeout = 30000; Budget = 6000; IsSearch = $true; NoFallback = $false; AllowHttp2 = $true }
    "2b_egypt"              = @{ Store = "2b_egypt"; Url = "https://2b.com.eg/en/sony-playstation-5-standard-slim.html"; Timeout = 16000; Budget = 5500; IsSearch = $false; NoFallback = $false; AllowHttp2 = $false }
    "2b_category"           = @{ Store = "2b_egypt"; Url = "https://2b.com.eg/en/gaming/playstation.html"; Timeout = 16000; Budget = 5500; IsSearch = $true; NoFallback = $false; AllowHttp2 = $false }
    "2b_search"             = @{ Store = "2b_egypt"; Url = "https://2b.com.eg/en/catalogsearch/result/?q=playstation+5+slim"; Timeout = 16000; Budget = 5500; IsSearch = $true; NoFallback = $false; AllowHttp2 = $false }
    "dream_2000"            = @{ Store = "dream_2000"; Url = "https://dream2000.com/en/products/sony-playstation-5-slim-edition-console-1tb-hard-disk-cd-version"; Timeout = 16000; Budget = 5500; IsSearch = $false; NoFallback = $false; AllowHttp2 = $false }
    "dream_2000_collection" = @{ Store = "dream_2000"; Url = "https://dream2000.com/en/collections/playstation-5"; Timeout = 16000; Budget = 5500; IsSearch = $true; NoFallback = $false; AllowHttp2 = $false }
    "dream_2000_search"     = @{ Store = "dream_2000"; Url = "https://dream2000.com/en/search?q=playstation+5"; Timeout = 16000; Budget = 5500; IsSearch = $true; NoFallback = $false; AllowHttp2 = $false }
    "btech"                 = @{ Store = "btech"; Url = "https://btech.com/en/p/sony-playstation-5-slim-1tb-ssd-with-dualsense-wireless-controller-white"; Timeout = 16000; Budget = 5500; IsSearch = $false; NoFallback = $false; AllowHttp2 = $false }
    "btech_search"          = @{ Store = "btech"; Url = "https://btech.com/en/s?q=PlayStation+5+Slim+Disc+1TB"; Timeout = 16000; Budget = 5500; IsSearch = $true; NoFallback = $false; AllowHttp2 = $false }
    "raya"                  = @{ Store = "raya"; Url = "https://www.rayashop.com/en/game-consoles"; Timeout = 16000; Budget = 5500; IsSearch = $true; NoFallback = $false; AllowHttp2 = $false }
    "amazon_eg"             = @{ Store = "amazon_eg"; Url = "https://www.amazon.eg/-/en/Sony-PlayStation-SLIM-Disc-Model/dp/B0CKYM15RJ"; Timeout = 16000; Budget = 5500; IsSearch = $false; NoFallback = $false; AllowHttp2 = $false }
    "amazon_search"         = @{ Store = "amazon_eg"; Url = "https://www.amazon.eg/s?k=PlayStation+5+Slim+Disc+1TB&language=en"; Timeout = 16000; Budget = 5500; IsSearch = $true; NoFallback = $false; AllowHttp2 = $false }
    "noon_eg"               = @{ Store = "noon_eg"; Url = "https://www.noon.com/egypt-en/playstation-5-slim-console-international-version-disc-version-with-controller-new-model-2023/N70022609V/p/?o=fe603ba873644aab"; Timeout = 25000; Budget = 10000; IsSearch = $false; NoFallback = $false; AllowHttp2 = $false }
    "noon_search"           = @{ Store = "noon_eg"; Url = "https://www.noon.com/egypt-en/search/?q=PlayStation+5+Slim+Disc+1TB"; Timeout = 25000; Budget = 10000; IsSearch = $true; NoFallback = $false; AllowHttp2 = $false }
    "cairo_sales"           = @{ Store = "cairo_sales"; Url = "https://cairosales.com/en/find?search_query=PlayStation+5&orderby=quantity&orderway=desc"; Timeout = 16000; Budget = 5500; IsSearch = $true; NoFallback = $false; AllowHttp2 = $false }
    "games2egypt"           = @{ Store = "games2egypt"; Url = "https://www.games2egypt.com/Product/35796/sony-playstation-5-slim-console-disc-edition-1tb-1y-warranty"; Timeout = 16000; Budget = 5500; IsSearch = $false; NoFallback = $false; AllowHttp2 = $false }
    "games2egypt_consoles"  = @{ Store = "games2egypt"; Url = "https://www.games2egypt.com/Category/3289/ps5-consoles"; Timeout = 16000; Budget = 5500; IsSearch = $true; NoFallback = $false; AllowHttp2 = $false }
    "games2egypt_search"    = @{ Store = "games2egypt"; Url = "https://www.games2egypt.com/playstation-5"; Timeout = 16000; Budget = 5500; IsSearch = $true; NoFallback = $false; AllowHttp2 = $false }
    "games_world_eg"        = @{ Store = "games_world_eg"; Url = "https://www.gamesworldegypt.com/devices-accessories/ps/playstation-console/sony-playstation-5-slim-console-(disc-edition)-1tb-ibs-1y-warranty"; Timeout = 16000; Budget = 5500; IsSearch = $false; NoFallback = $false; AllowHttp2 = $false }
    "games_world_search"    = @{ Store = "games_world_eg"; Url = "https://www.gamesworldegypt.com/devices-accessories/ps/playstation-console"; Timeout = 16000; Budget = 5500; IsSearch = $true; NoFallback = $false; AllowHttp2 = $false }
    "elghazawy"             = @{ Store = "elghazawy"; Url = "https://elghazawy.com/en/product/38074270287171/Sony+Playstation+5+PS5+Slim+%2C+1TB+SSD+Storage+%2C+4K+120Hz+TVs+%2C+8K+TVs+%2C+%28+International+Warranty%29+%2C+White+%2C+CFI-2000+A01"; Timeout = 16000; Budget = 5500; IsSearch = $false; NoFallback = $false; AllowHttp2 = $false }
    "elghazawy_category"    = @{ Store = "elghazawy"; Url = "https://elghazawy.com/en/sub-category/playstation"; Timeout = 16000; Budget = 5500; IsSearch = $true; NoFallback = $false; AllowHttp2 = $false }
    "elghazawy_search"      = @{ Store = "elghazawy"; Url = "https://elghazawy.com/en/search?keyword=PlayStation+5+Slim"; Timeout = 16000; Budget = 5500; IsSearch = $true; NoFallback = $false; AllowHttp2 = $false }
    "raneen"                = @{ Store = "raneen"; Url = "https://www.raneen.com/en/sony-playstation-5-slim-disc-edition-console-with-controller-1tb-ssd-uae-version-cfi-2000-white"; Timeout = 18000; Budget = 6500; IsSearch = $false; NoFallback = $false; AllowHttp2 = $false }
    "raneen_search"         = @{ Store = "raneen"; Url = "https://www.raneen.com/en/catalogsearch/result/?q=playstation+5+slim"; Timeout = 18000; Budget = 6500; IsSearch = $true; NoFallback = $false; AllowHttp2 = $false }
    "miami_center_category" = @{ Store = "miami_center"; Url = "https://miamicenters.com/product-category/gameconsoles/playstation/"; Timeout = 16000; Budget = 5500; IsSearch = $true; NoFallback = $false; AllowHttp2 = $false }
    "miami_center_search"   = @{ Store = "miami_center"; Url = "https://miamicenters.com/?s=playstation+5&post_type=product"; Timeout = 16000; Budget = 5500; IsSearch = $true; NoFallback = $false; AllowHttp2 = $false }
    "carrefour_search"      = @{ Store = "carrefour_eg"; Url = "https://www.carrefouregypt.com/mafegy/en/v4/search?keyword=playstation%205%20slim"; Timeout = 18000; Budget = 6500; IsSearch = $true; NoFallback = $false; AllowHttp2 = $false }
    "vodafone_egypt"        = @{ Store = "vodafone_egypt"; Url = "https://eshop.vodafone.com.eg/en/prod/play-station-5-slim-edition-console-1-years-official-warranty"; Timeout = 25000; Budget = 6000; IsSearch = $false; NoFallback = $false; AllowHttp2 = $true }
}

$knownUrls = New-Object System.Collections.Generic.HashSet[string]
foreach ($v in $stores.Values) { $null = $knownUrls.Add(($v.Url -split "#")[0]) }

if ($stateObj -and $stateObj.seen_stock) {
    foreach ($prop in $stateObj.seen_stock.PSObject.Properties) {
        $savedUrl = [string]$prop.Value.url
        if ($savedUrl -and $savedUrl.StartsWith("http")) {
            $cleanSaved = ($savedUrl -split "#")[0]
            if ($knownUrls.Add($cleanSaved)) {
                $isVf = ($prop.Name -eq "vodafone_egypt")
                $stores["$($prop.Name)_saved"] = @{
                    Store      = $prop.Name
                    Url        = $savedUrl
                    Timeout    = if ($isVf) { 22000 } else { 16000 }
                    Budget     = if ($isVf) { 6000 } else { 5500 }
                    IsSearch   = $false
                    NoFallback = $false
                    AllowHttp2 = $isVf
                }
            }
        }
    }
}

$vodafoneFirstJobs = @()
$parallelJobs = @()
$vodafoneLastJobs = @()
foreach ($k in $stores.Keys) {
    $cfg = $stores[$k]
    $job = @{
        Key        = $k
        Url        = $cfg.Url
        Timeout    = $cfg.Timeout
        Budget     = $cfg.Budget
        NoFallback = [bool]$cfg.NoFallback
        AllowHttp2 = [bool]$cfg.AllowHttp2
    }
    if ($k -eq "vodafone_search") {
        $vodafoneFirstJobs += $job
    } elseif ($cfg.Store -eq "vodafone_egypt") {
        $vodafoneLastJobs += $job
    } else {
        $parallelJobs += $job
    }
}

$storeHtmlMap = @{}
if ($vodafoneFirstJobs.Count -gt 0) {
    $m1 = Invoke-ParallelDomBatch -Jobs $vodafoneFirstJobs -BatchSize 1
    foreach ($ek in $m1.Keys) { $storeHtmlMap[$ek] = $m1[$ek] }
}
if ($parallelJobs.Count -gt 0) {
    $m2 = Invoke-ParallelDomBatch -Jobs $parallelJobs -BatchSize 3
    foreach ($ek in $m2.Keys) { $storeHtmlMap[$ek] = $m2[$ek] }
}
if ($vodafoneLastJobs.Count -gt 0) {
    $m3 = Invoke-ParallelDomBatch -Jobs $vodafoneLastJobs -BatchSize 1
    foreach ($ek in $m3.Keys) { $storeHtmlMap[$ek] = $m3[$ek] }
}

$discoveredNewAds = New-Object System.Collections.Generic.List[object]
$perStoreCandidateCount = @{}

$lines.Add("=== TARGET STORE LIVE PAGES (DIRECT + CATEGORY/SEARCH) ===")
foreach ($storeKey in $stores.Keys) {
    $cfg = $stores[$storeKey]
    $storeUrl = $cfg.Url
    $html = $storeHtmlMap[$storeKey]
    $lines.Add("--- STORE: $storeKey ($storeUrl) ---")
    $lines.Add("ParentStore: $($cfg.Store)")
    if ($html) {
        $fullTextRaw = Decode-FullText -Html $html
        $blockReason = Test-BlockedPage -Html $html -FullText $fullTextRaw
        if ($blockReason) {
            $lines.Add("FetchStatus: BLOCKED_OR_ERROR ($blockReason)")
            $lines.Add("VisibleText: " + (Clean-HtmlText -FullText $fullTextRaw -MaxChars 1200))
        } else {
            $meta = Extract-Metadata -Html $html -BaseUrl $storeUrl
            $cleanBody = Decode-FullText -Html $html -StripChrome
            $signals = Extract-PriceStockSignals -FullText $fullTextRaw
            $lines.Add("FetchStatus: OK")
            $lines.Add("Title: $($meta.Title)")
            if ($meta.JsonLd) { $lines.Add("JsonLd: $($meta.JsonLd)") }
            if ($signals) { $lines.Add("Price_Stock_Signals: $signals") }
            if ($cfg.IsSearch) {
                $ps5Cands = Extract-Ps5Candidates -Html $html -BaseUrl $storeUrl -ItemListUrls $meta.ItemListUrls
                if ($ps5Cands.Count -gt 0) {
                    $lines.Add("PS5_Console_Candidates: " + ($ps5Cands -join " | "))
                    $parentStore = $cfg.Store
                    if (-not $perStoreCandidateCount.ContainsKey($parentStore)) { $perStoreCandidateCount[$parentStore] = 0 }
                    foreach ($entry in $ps5Cands) {
                        if ($discoveredNewAds.Count -ge 6) { break }
                        if ($perStoreCandidateCount[$parentStore] -ge 2) { break }
                        $parts = $entry -split " => ", 2
                        if ($parts.Count -eq 2) {
                            $candLabel = $parts[0].Trim()
                            $candUrl = ($parts[1].Trim() -split "#")[0]
                            $candCheck = "$candLabel $candUrl"
                            if ($candCheck -match '(?i)\b(digital|825\s*gb|pro\s*2\s*tb|controller|dualsense|headset|charging|stand|cooling|cover|skin|case|ssd|nvme|fifa|fc\s*2[456]|spider[\s\-]*man|uncharted|gta|cod|call of duty|ps4|pre[\s\-]*owned|used|refurbished)\b') {
                                continue
                            }
                            if ($knownUrls.Add($candUrl)) {
                                $perStoreCandidateCount[$parentStore] += 1
                                    $isVfCand = ($parentStore -eq "vodafone_egypt")
                                    $discoveredNewAds.Add(@{
                                        Key        = "newad_${parentStore}_$($perStoreCandidateCount[$parentStore])"
                                        Store      = $parentStore
                                        Url        = $candUrl
                                        Timeout    = if ($isVfCand) { 22000 } else { 16000 }
                                        Budget     = if ($isVfCand) { 6000 } else { 5500 }
                                        NoFallback = $false
                                        AllowHttp2 = $isVfCand
                                    })
                            }
                        }
                    }
                }
            }
            $alexMatches = Extract-AlexandriaSnippets -FullText $fullTextRaw -BodyText $cleanBody
            if ($alexMatches.Count -gt 0) {
                $lines.Add("Alexandria_Branch_Matches: " + ($alexMatches -join " || "))
            }
            $lines.Add("VisibleText: " + (Clean-HtmlText -FullText $cleanBody -MaxChars 6000))
        }
    } else {
        $lines.Add("FetchStatus: FAILED_TO_FETCH")
    }
    $lines.Add("")
}

$lines.Add("=== NEWLY DISCOVERED AD CANDIDATES ===")
if ($discoveredNewAds.Count -eq 0) {
    $lines.Add("None beyond already fetched direct/saved URLs.")
} else {
    $newAdHtmlMap = Invoke-ParallelDomBatch -Jobs $discoveredNewAds.ToArray() -BatchSize 3
    foreach ($na in $discoveredNewAds) {
        $html = $newAdHtmlMap[$na.Key]
        $lines.Add("--- NEW_AD_CANDIDATE: $($na.Store) ($($na.Url)) ---")
        if ($html) {
            $fullTextRaw = Decode-FullText -Html $html
            $blockReason = Test-BlockedPage -Html $html -FullText $fullTextRaw
            if ($blockReason) {
                $lines.Add("FetchStatus: BLOCKED_OR_ERROR ($blockReason)")
            } else {
                $meta = Extract-Metadata -Html $html -BaseUrl $na.Url
                $cleanBody = Decode-FullText -Html $html -StripChrome
                $signals = Extract-PriceStockSignals -FullText $fullTextRaw
                $alexMatches = Extract-AlexandriaSnippets -FullText $fullTextRaw -BodyText $cleanBody
                $lines.Add("FetchStatus: OK")
                $lines.Add("Title: $($meta.Title)")
                if ($meta.JsonLd) { $lines.Add("JsonLd: $($meta.JsonLd)") }
                if ($signals) { $lines.Add("Price_Stock_Signals: $signals") }
                if ($alexMatches.Count -gt 0) {
                    $lines.Add("Alexandria_Branch_Matches: " + ($alexMatches -join " || "))
                }
                $lines.Add("VisibleText: " + (Clean-HtmlText -FullText $cleanBody -MaxChars 6000))
            }
        } else {
            $lines.Add("FetchStatus: FAILED_TO_FETCH")
        }
        $lines.Add("")
    }
}

$lines | Set-Content -Path $SnapshotFile -Encoding UTF8
Write-Host "Snapshot written to $SnapshotFile"
exit 0
