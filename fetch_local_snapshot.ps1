[CmdletBinding()]
param()

$ErrorActionPreference = "Continue"
$RepoRoot = $PSScriptRoot
$LogDir = Join-Path $RepoRoot "logs"
$PdfDir = Join-Path $LogDir "qnb_pdfs"
$SnapshotFile = Join-Path $LogDir "latest_snapshot.txt"
$HashFile = Join-Path $LogDir "qnb_pdf_hashes.json"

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
    param([string]$Html)
    if (-not $Html) { return "" }
    $noScripts = [regex]::Replace($Html, "(?is)<script\b[^>]*>.*?</script>|<style\b[^>]*>.*?</style>|<noscript\b[^>]*>.*?</noscript>", " ")
    $textOnly = [regex]::Replace($noScripts, "(?s)<[^>]+>", " ")
    $decoded = [System.Net.WebUtility]::HtmlDecode($textOnly)
    return [regex]::Replace($decoded, "\s+", " ").Trim()
}

function Clean-HtmlText {
    param(
        [string]$FullText,
        [int]$MaxChars = 3500
    )
    if (-not $FullText) { return "" }
    if ($FullText.Length -gt $MaxChars) {
        return $FullText.Substring(0, $MaxChars)
    }
    return $FullText
}

function Extract-AlexandriaSnippets {
    param([string]$FullText)
    if (-not $FullText) { return @() }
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
        $matches = [regex]::Matches($FullText, $pattern, [System.Text.RegularExpressions.RegexOptions]::IgnoreCase)
        foreach ($m in $matches) {
            $start = [Math]::Max(0, $m.Index - 50)
            $len = [Math]::Min($FullText.Length - $start, 140)
            $snip = $FullText.Substring($start, $len).Trim()
            if ($seen.Add($snip)) {
                $snippets.Add($snip)
                if ($snippets.Count -ge 5) { return $snippets }
            }
        }
    }
    return $snippets
}

function Extract-Metadata {
    param([string]$Html)
    if (-not $Html) { return @{ Title = ""; JsonLd = "" } }
    $titleMatch = [regex]::Match($Html, "(?is)<title\b[^>]*>(.*?)</title>")
    $title = if ($titleMatch.Success) { [System.Net.WebUtility]::HtmlDecode($titleMatch.Groups[1].Value.Trim()) } else { "" }
    $ldMatches = [regex]::Matches($Html, '(?is)<script[^>]*type=["'']application/ld\+json["''][^>]*>(.*?)</script>')
    $ldParts = @()
    foreach ($m in $ldMatches) {
        $raw = $m.Groups[1].Value.Trim()
        if ($raw -match '"Product"' -or $raw -match '"offers"') {
            if ($raw.Length -gt 1200) { $raw = $raw.Substring(0, 1200) }
            $ldParts += $raw
        }
    }
    return @{
        Title  = $title
        JsonLd = ($ldParts -join " | ")
    }
}

function Extract-Ps5Links {
    param(
        [string]$Html,
        [string]$BaseUrl
    )
    if (-not $Html) { return @() }
    $baseUri = [Uri]$BaseUrl
    $links = New-Object System.Collections.Generic.List[string]
    $seen = New-Object System.Collections.Generic.HashSet[string]
    $matches = [regex]::Matches($Html, '(?is)<a\b[^>]*href=["'']([^"'']+)["''][^>]*>(.*?)</a>')
    foreach ($m in $matches) {
        $hrefRaw = [System.Net.WebUtility]::HtmlDecode($m.Groups[1].Value.Trim())
        $inner = [regex]::Replace($m.Groups[2].Value, "(?s)<[^>]+>", " ")
        $inner = [System.Net.WebUtility]::HtmlDecode($inner)
        $inner = [regex]::Replace($inner, "\s+", " ").Trim()
        $combined = "$hrefRaw $inner".ToLower()
        if ($combined -match "playstation|ps5") {
            if ($hrefRaw -match '^(javascript:|#)') { continue }
            try {
                $abs = (New-Object Uri($baseUri, $hrefRaw)).AbsoluteUri
            } catch {
                continue
            }
            if ($seen.Add($abs)) {
                $label = if ($inner.Length -gt 90) { $inner.Substring(0, 90) } else { $inner }
                $links.Add("$label => $abs")
                if ($links.Count -ge 20) { break }
            }
        }
    }
    return $links
}

function Get-RenderedDom {
    param(
        [string]$Url,
        [int]$TimeoutMs = 22000,
        [int]$BudgetMs = 8000,
        [string]$BrowserPath = $PrimaryBrowser
    )
    if (-not $BrowserPath) {
        return $null
    }
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $BrowserPath
    $psi.Arguments = "--headless=new --disable-gpu --no-first-run --disable-extensions --disable-http2 --disable-blink-features=AutomationControlled --user-agent=`"$UserAgent`" --window-size=1366,900 --virtual-time-budget=$BudgetMs --dump-dom `"$Url`""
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

$lines = New-Object System.Collections.Generic.List[string]
$lines.Add("=== LOCAL SNAPSHOT GENERATED AT $((Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')) ===")
$lines.Add("PrimaryBrowser: $PrimaryBrowser | EdgeFallback: $EdgeExe")
$lines.Add("")

# 1. QNB Main Page
$lines.Add("=== QNB MAIN INSTALLMENT PAGE ===")
$qnbMainUrl = "https://www.qnb.com.eg/sites/qnb/qnbegypt/page/en/enfreeinstall.html"
$qnbHtml = (& $CurlExe -sSL --max-time 15 -A $UserAgent $qnbMainUrl 2>$null) -join "`n"
if (-not $qnbHtml -or $qnbHtml.Length -lt 500) {
    $qnbHtml = Get-RenderedDom -Url $qnbMainUrl
}
if ($qnbHtml) {
    $docLinks = [regex]::Matches($qnbHtml, '(?is)href=["'']([^"'']*?/document/en/[^"'']+)["'']') |
        ForEach-Object { $_.Groups[1].Value } | Select-Object -Unique
    $lines.Add("QNB_Doc_Links: " + ($docLinks -join ", "))
    $qnbFullText = Decode-FullText -Html $qnbHtml
    $lines.Add("QNB_Page_Text: " + (Clean-HtmlText -FullText $qnbFullText -MaxChars 2500))
} else {
    $lines.Add("QNB_Page_Status: FAILED_TO_FETCH")
}
$lines.Add("")

# 2. QNB Merchant PDFs (hash & size diff check)
$prevHashes = @{}
if (Test-Path $HashFile) {
    try {
        $prevObj = Get-Content -Path $HashFile -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($p in $prevObj.PSObject.Properties) {
            $prevHashes[$p.Name] = $p.Value
        }
    } catch {}
}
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
}

$lines.Add("=== QNB MERCHANT PDFS ===")
foreach ($k in $qnbDocs.Keys) {
    $pdfUrl = $qnbDocs[$k]
    $pdfPath = Join-Path $PdfDir "$k.pdf"
    $httpCode = (& $CurlExe -sSL --max-time 15 -A $UserAgent -w "%{http_code}" -o $pdfPath $pdfUrl 2>$null)
    if ($httpCode -eq "200" -and (Test-Path $pdfPath)) {
        $len = (Get-Item $pdfPath).Length
        $hash = (Get-FileHash -Path $pdfPath -Algorithm SHA256).Hash
        $newHashes[$k] = $hash
        $changed = ($prevHashes[$k] -ne $hash)
        $lines.Add("${k}: HTTP=200 Bytes=$len SHA256=$hash ChangedSinceLastRun=$changed URL=$pdfUrl")
    } else {
        if ($prevHashes.ContainsKey($k)) { $newHashes[$k] = $prevHashes[$k] }
        $lines.Add("${k}: HTTP=$httpCode FAILED URL=$pdfUrl")
    }
}
$newHashes | ConvertTo-Json | Set-Content -Path $HashFile -Encoding UTF8
$lines.Add("")

# 3. QNB December 2026 News / Early Announcement RSS Feeds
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
                $hasZeroOrStore = $t -match "(?i)0%|zero|بدون فوائد|بدون مصاريف|\b18\b|\b24\b|vodafone|dubai phone|\b2b\b|dream 2000|raya|b\.?tech|amazon|noon|cairo sales|switch plus"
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

# 4. Store Pages: BOTH direct product links AND live store search/catalog pages for all 9 stores
$stores = [ordered]@{
    "dubai_phone"        = @{ Url = "https://www.dubaiphone.net/en/shop/sony-playstation-5-slim-standard-edition-1tb-with-wireless-controller-(ibs)"; Timeout = 22000; Budget = 8000; IsSearch = $false; NoFallback = $false }
    "dubai_phone_search" = @{ Url = "https://www.dubaiphone.net/en/shop?search=playstation+5"; Timeout = 22000; Budget = 8000; IsSearch = $true; NoFallback = $false }
    "vodafone_egypt"     = @{ Url = "https://eshop.vodafone.com.eg/en/prod/play-station-5-slim-edition-console-1-years-official-warranty"; Timeout = 15000; Budget = 5000; IsSearch = $false; NoFallback = $true }
    "vodafone_search"    = @{ Url = "https://eshop.vodafone.com.eg/en/list?categoryUrls=%2Fgaming"; Timeout = 15000; Budget = 5000; IsSearch = $true; NoFallback = $true }
    "2b_egypt"           = @{ Url = "https://2b.com.eg/en/sony-playstation-5-standard-slim.html"; Timeout = 22000; Budget = 8000; IsSearch = $false; NoFallback = $false }
    "2b_search"          = @{ Url = "https://2b.com.eg/en/catalogsearch/result/?q=playstation+5+slim"; Timeout = 22000; Budget = 8000; IsSearch = $true; NoFallback = $false }
    "dream_2000"         = @{ Url = "https://dream2000.com/en/products/sony-playstation-5-slim-edition-console-1tb-hard-disk-cd-version"; Timeout = 22000; Budget = 8000; IsSearch = $false; NoFallback = $false }
    "dream_2000_search"  = @{ Url = "https://dream2000.com/en/search?q=playstation+5"; Timeout = 22000; Budget = 8000; IsSearch = $true; NoFallback = $false }
    "btech"              = @{ Url = "https://btech.com/en/p/sony-playstation-5-slim-1tb-ssd-with-dualsense-wireless-controller-white"; Timeout = 22000; Budget = 8000; IsSearch = $false; NoFallback = $false }
    "btech_search"       = @{ Url = "https://btech.com/en/s?q=PlayStation+5+Slim+Disc+1TB"; Timeout = 22000; Budget = 8000; IsSearch = $true; NoFallback = $false }
    "raya"               = @{ Url = "https://www.rayashop.com/en/game-consoles"; Timeout = 22000; Budget = 8000; IsSearch = $true; NoFallback = $false }
    "raya_search"        = @{ Url = "https://www.rayashop.com/en/search?q=PlayStation+5"; Timeout = 22000; Budget = 8000; IsSearch = $true; NoFallback = $false }
    "amazon_eg"          = @{ Url = "https://www.amazon.eg/-/en/Sony-PlayStation-SLIM-Disc-Model/dp/B0CKYM15RJ"; Timeout = 22000; Budget = 8000; IsSearch = $false; NoFallback = $false }
    "amazon_search"      = @{ Url = "https://www.amazon.eg/s?k=PlayStation+5+Slim+Disc+1TB&language=en"; Timeout = 22000; Budget = 8000; IsSearch = $true; NoFallback = $false }
    "noon_eg"            = @{ Url = "https://www.noon.com/egypt-en/playstation-5-slim-console-international-version-disc-version-with-controller-new-model-2023/N70022609V/p/?o=fe603ba873644aab"; Timeout = 25000; Budget = 10000; IsSearch = $false; NoFallback = $false }
    "noon_search"        = @{ Url = "https://www.noon.com/egypt-en/search/?q=PlayStation+5+Slim+Disc+1TB"; Timeout = 25000; Budget = 10000; IsSearch = $true; NoFallback = $false }
    "cairo_sales"        = @{ Url = "https://cairosales.com/en/find?search_query=PlayStation+5&orderby=quantity&orderway=desc"; Timeout = 22000; Budget = 8000; IsSearch = $true; NoFallback = $false }
    "games2egypt"        = @{ Url = "https://www.games2egypt.com/Product/35796/sony-playstation-5-slim-console-disc-edition-1tb-1y-warranty"; Timeout = 22000; Budget = 8000; IsSearch = $false; NoFallback = $false }
    "games2egypt_search" = @{ Url = "https://www.games2egypt.com/playstation-5"; Timeout = 22000; Budget = 8000; IsSearch = $true; NoFallback = $false }
    "games_world_eg"     = @{ Url = "https://www.gamesworldegypt.com/devices-accessories/ps/playstation-console/sony-playstation-5-slim-console-(disc-edition)-1tb-ibs-1y-warranty"; Timeout = 22000; Budget = 8000; IsSearch = $false; NoFallback = $false }
    "games_world_search" = @{ Url = "https://www.gamesworldegypt.com/devices-accessories/ps/playstation-console"; Timeout = 22000; Budget = 8000; IsSearch = $true; NoFallback = $false }
    "elghazawy"          = @{ Url = "https://elghazawy.com/en/product/38074270287171/Sony+Playstation+5+PS5+Slim+%2C+1TB+SSD+Storage+%2C+4K+120Hz+TVs+%2C+8K+TVs+%2C+%28+International+Warranty%29+%2C+White+%2C+CFI-2000+A01"; Timeout = 22000; Budget = 8000; IsSearch = $false; NoFallback = $false }
    "elghazawy_search"   = @{ Url = "https://elghazawy.com/en/search?keyword=PlayStation+5+Slim"; Timeout = 22000; Budget = 8000; IsSearch = $true; NoFallback = $false }
}

$lines.Add("=== TARGET STORE LIVE PAGES (DIRECT + SEARCH) ===")
foreach ($storeKey in $stores.Keys) {
    $cfg = $stores[$storeKey]
    $storeUrl = $cfg.Url
    $html = Get-RenderedDom -Url $storeUrl -TimeoutMs $cfg.Timeout -BudgetMs $cfg.Budget -BrowserPath $PrimaryBrowser
    if ((-not $html -or $html.Length -lt 500) -and -not $cfg.NoFallback -and $EdgeExe -and $EdgeExe -ne $PrimaryBrowser) {
        $html = Get-RenderedDom -Url $storeUrl -TimeoutMs $cfg.Timeout -BudgetMs $cfg.Budget -BrowserPath $EdgeExe
    }
    if ((-not $html -or $html.Length -lt 500) -and -not $cfg.NoFallback) {
        $html = (& $CurlExe -sSL --max-time 15 -A $UserAgent $storeUrl 2>$null) -join "`n"
    }
    $lines.Add("--- STORE: $storeKey ($storeUrl) ---")
    if ($html) {
        $meta = Extract-Metadata -Html $html
        $fullText = Decode-FullText -Html $html
        $lines.Add("Title: $($meta.Title)")
        if ($meta.JsonLd) { $lines.Add("JsonLd: $($meta.JsonLd)") }
        if ($cfg.IsSearch) {
            $ps5Links = Extract-Ps5Links -Html $html -BaseUrl $storeUrl
            if ($ps5Links.Count -gt 0) {
                $lines.Add("PS5_Links: " + ($ps5Links -join " | "))
            }
        }
        $alexMatches = Extract-AlexandriaSnippets -FullText $fullText
        if ($alexMatches.Count -gt 0) {
            $lines.Add("Alexandria_Branch_Matches: " + ($alexMatches -join " || "))
        }
        $lines.Add("VisibleText: " + (Clean-HtmlText -FullText $fullText -MaxChars 3500))
    } else {
        $lines.Add("Status: FAILED_TO_FETCH")
    }
    $lines.Add("")
}

$lines | Set-Content -Path $SnapshotFile -Encoding UTF8
Write-Host "Snapshot written to $SnapshotFile"
exit 0
