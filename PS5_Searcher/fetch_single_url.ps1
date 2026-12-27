[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Url,
    [int]$TimeoutMs = 22000,
    [int]$BudgetMs = 8000,
    [switch]$IsSearch,
    [switch]$AllowHttp2
)

$ErrorActionPreference = "Continue"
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

function Get-RenderedDom {
    param(
        [string]$Url,
        [int]$TimeoutMs = 22000,
        [int]$BudgetMs = 8000,
        [string]$BrowserPath = $PrimaryBrowser,
        [bool]$UseHttp2 = $false
    )
    if (-not $BrowserPath) { return $null }
    $http2Flag = if ($UseHttp2) { "" } else { "--disable-http2 " }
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
        try { $proc.Kill() } catch {}
        return $null
    }
    $null = $outTask.Wait(2000)
    $null = $errTask.Wait(1000)
    return $outTask.Result
}

$useHttp2 = $AllowHttp2.IsPresent -or ($Url -match "vodafone\.com\.eg")
$effTimeout = if ($Url -match "vodafone\.com\.eg" -and $TimeoutMs -lt 30000) { 30000 } else { $TimeoutMs }
$effBudget = if ($Url -match "vodafone\.com\.eg" -and $BudgetMs -gt 6000) { 6000 } else { $BudgetMs }

$html = Get-RenderedDom -Url $Url -TimeoutMs $effTimeout -BudgetMs $effBudget -BrowserPath $PrimaryBrowser -UseHttp2 $useHttp2
if ((-not $html -or $html.Length -lt 500) -and $EdgeExe -and $EdgeExe -ne $PrimaryBrowser) {
    $html = Get-RenderedDom -Url $Url -TimeoutMs $effTimeout -BudgetMs $effBudget -BrowserPath $EdgeExe -UseHttp2 $useHttp2
}
if (-not $html -or $html.Length -lt 500) {
    $html = (& $CurlExe -sSL --max-time 15 -A $UserAgent $Url 2>$null) -join "`n"
}

Write-Output "URL: $Url"
if (-not $html) {
    Write-Output "FetchStatus: FAILED_TO_FETCH"
    exit 0
}

$fullTextRaw = Decode-FullText -Html $html
$blockReason = Test-BlockedPage -Html $html -FullText $fullTextRaw
if ($blockReason) {
    Write-Output "FetchStatus: BLOCKED_OR_ERROR ($blockReason)"
    Write-Output "VisibleText: $(Clean-HtmlText -FullText $fullTextRaw -MaxChars 1200)"
    exit 0
}

$meta = Extract-Metadata -Html $html -BaseUrl $Url
$cleanBody = Decode-FullText -Html $html -StripChrome
$signals = Extract-PriceStockSignals -FullText $fullTextRaw
$alexMatches = Extract-AlexandriaSnippets -FullText $fullTextRaw -BodyText $cleanBody

Write-Output "FetchStatus: OK"
Write-Output "Title: $($meta.Title)"
if ($meta.JsonLd) { Write-Output "JsonLd: $($meta.JsonLd)" }
if ($signals) { Write-Output "Price_Stock_Signals: $signals" }
if ($IsSearch) {
    $cands = Extract-Ps5Candidates -Html $html -BaseUrl $Url -ItemListUrls $meta.ItemListUrls
    if ($cands.Count -gt 0) {
        Write-Output ("PS5_Console_Candidates: " + ($cands -join " | "))
    }
}
if ($alexMatches.Count -gt 0) {
    Write-Output ("Alexandria_Branch_Matches: " + ($alexMatches -join " || "))
}
Write-Output "VisibleText: $(Clean-HtmlText -FullText $cleanBody -MaxChars 6000)"
exit 0
