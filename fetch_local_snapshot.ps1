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

$PrimaryBrowser = if ($EdgeExe) { $EdgeExe } else { $ChromeExe }

function Clean-HtmlText {
    param(
        [string]$Html,
        [int]$MaxChars = 3500
    )
    if (-not $Html) { return "" }
    $noScripts = [regex]::Replace($Html, "(?is)<script\b[^>]*>.*?</script>|<style\b[^>]*>.*?</style>|<noscript\b[^>]*>.*?</noscript>", " ")
    $textOnly = [regex]::Replace($noScripts, "(?s)<[^>]+>", " ")
    $decoded = [System.Net.WebUtility]::HtmlDecode($textOnly)
    $collapsed = [regex]::Replace($decoded, "\s+", " ").Trim()
    if ($collapsed.Length -gt $MaxChars) {
        return $collapsed.Substring(0, $MaxChars)
    }
    return $collapsed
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
        [int]$TimeoutMs = 20000,
        [int]$BudgetMs = 7000,
        [string]$BrowserPath = $PrimaryBrowser
    )
    if (-not $BrowserPath) {
        return $null
    }
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $BrowserPath
    $psi.Arguments = "--headless=new --disable-gpu --no-first-run --disable-extensions --virtual-time-budget=$BudgetMs --dump-dom `"$Url`""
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
$lines.Add("PrimaryBrowser: $PrimaryBrowser | FallbackChrome: $ChromeExe")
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
    $lines.Add("QNB_Page_Text: " + (Clean-HtmlText -Html $qnbHtml -MaxChars 2500))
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

# 3. Store Pages: BOTH direct product links AND live store search/catalog pages for all 9 stores
$stores = [ordered]@{
    "dubai_phone"        = @{ Url = "https://www.dubaiphone.net/en/shop/sony-playstation-5-slim-standard-edition-1tb-with-wireless-controller-(ibs)"; Timeout = 20000; Budget = 7000; IsSearch = $false }
    "dubai_phone_search" = @{ Url = "https://www.dubaiphone.net/en/shop?search=playstation+5"; Timeout = 20000; Budget = 7000; IsSearch = $true }
    "vodafone_egypt"     = @{ Url = "https://eshop.vodafone.com.eg/en/prod/play-station-5-slim-edition-console-1-years-official-warranty"; Timeout = 35000; Budget = 12000; IsSearch = $false }
    "vodafone_search"    = @{ Url = "https://eshop.vodafone.com.eg/en/list?categoryUrls=%2Fgaming"; Timeout = 35000; Budget = 12000; IsSearch = $true }
    "2b_egypt"           = @{ Url = "https://2b.com.eg/en/sony-playstation-5-standard-slim.html"; Timeout = 20000; Budget = 7000; IsSearch = $false }
    "2b_search"          = @{ Url = "https://2b.com.eg/en/catalogsearch/result/?q=playstation+5+slim"; Timeout = 20000; Budget = 7000; IsSearch = $true }
    "dream_2000"         = @{ Url = "https://dream2000.com/en/products/sony-playstation-5-slim-edition-console-1tb-hard-disk-cd-version"; Timeout = 20000; Budget = 7000; IsSearch = $false }
    "dream_2000_search"  = @{ Url = "https://dream2000.com/en/search?q=playstation+5"; Timeout = 20000; Budget = 7000; IsSearch = $true }
    "btech"              = @{ Url = "https://btech.com/en/p/sony-playstation-5-slim-1tb-ssd-with-dualsense-wireless-controller-white"; Timeout = 20000; Budget = 7000; IsSearch = $false }
    "btech_search"       = @{ Url = "https://btech.com/en/s?q=PlayStation+5+Slim+Disc+1TB"; Timeout = 20000; Budget = 7000; IsSearch = $true }
    "raya"               = @{ Url = "https://www.rayashop.com/en/game-consoles"; Timeout = 20000; Budget = 7000; IsSearch = $true }
    "raya_search"        = @{ Url = "https://www.rayashop.com/en/search?q=PlayStation+5"; Timeout = 20000; Budget = 7000; IsSearch = $true }
    "amazon_eg"          = @{ Url = "https://www.amazon.eg/-/en/Sony-PlayStation-SLIM-Disc-Model/dp/B0CKYM15RJ"; Timeout = 20000; Budget = 7000; IsSearch = $false }
    "amazon_search"      = @{ Url = "https://www.amazon.eg/s?k=PlayStation+5+Slim+Disc+1TB&language=en"; Timeout = 20000; Budget = 7000; IsSearch = $true }
    "noon_eg"            = @{ Url = "https://www.noon.com/egypt-en/playstation-5-slim-console-international-version-disc-version-with-controller-new-model-2023/N70022609V/p/?o=fe603ba873644aab"; Timeout = 25000; Budget = 9000; IsSearch = $false }
    "noon_search"        = @{ Url = "https://www.noon.com/egypt-en/search/?q=PlayStation+5+Slim+Disc+1TB"; Timeout = 25000; Budget = 9000; IsSearch = $true }
    "cairo_sales"        = @{ Url = "https://cairosales.com/en/find?search_query=PlayStation+5&orderby=quantity&orderway=desc"; Timeout = 20000; Budget = 7000; IsSearch = $true }
}

$lines.Add("=== TARGET STORE LIVE PAGES (DIRECT + SEARCH) ===")
foreach ($storeKey in $stores.Keys) {
    $cfg = $stores[$storeKey]
    $storeUrl = $cfg.Url
    $html = Get-RenderedDom -Url $storeUrl -TimeoutMs $cfg.Timeout -BudgetMs $cfg.Budget -BrowserPath $PrimaryBrowser
    if ((-not $html -or $html.Length -lt 500) -and $ChromeExe -and $ChromeExe -ne $PrimaryBrowser) {
        $html = Get-RenderedDom -Url $storeUrl -TimeoutMs $cfg.Timeout -BudgetMs $cfg.Budget -BrowserPath $ChromeExe
    }
    if (-not $html -or $html.Length -lt 500) {
        $html = (& $CurlExe -sSL --max-time 15 -A $UserAgent $storeUrl 2>$null) -join "`n"
    }
    $lines.Add("--- STORE: $storeKey ($storeUrl) ---")
    if ($html) {
        $meta = Extract-Metadata -Html $html
        $lines.Add("Title: $($meta.Title)")
        if ($meta.JsonLd) { $lines.Add("JsonLd: $($meta.JsonLd)") }
        if ($cfg.IsSearch) {
            $ps5Links = Extract-Ps5Links -Html $html -BaseUrl $storeUrl
            if ($ps5Links.Count -gt 0) {
                $lines.Add("PS5_Links: " + ($ps5Links -join " | "))
            }
        }
        $lines.Add("VisibleText: " + (Clean-HtmlText -Html $html -MaxChars 3500))
    } else {
        $lines.Add("Status: FAILED_TO_FETCH")
    }
    $lines.Add("")
}

$lines | Set-Content -Path $SnapshotFile -Encoding UTF8
Write-Host "Snapshot written to $SnapshotFile"
exit 0
