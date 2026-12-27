$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $ScriptDir
$powerCheckScript = Join-Path $ScriptDir "check_power_state.ps1"
if ((Test-Path $powerCheckScript) -and ((& $powerCheckScript | Select-Object -Last 1) -eq "OFF")) { exit 0 }
$EnvFile = Join-Path $RepoRoot ".env"
$BridgeCsFile = Join-Path $ScriptDir "jarvis_live_bridge.cs"
$StateFile = Join-Path $RepoRoot "state.json"
$LogDir = Join-Path $RepoRoot "logs"
$LogFile = Join-Path $LogDir "jarvis_inbound_listener.log"

if (-not (Test-Path $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
}

function Write-ListenerLog {
    param([string]$Msg)
    try {
        if ((Test-Path $LogFile) -and ((Get-Item $LogFile).Length -gt 524288)) {
            $tail = Get-Content -Path $LogFile -Tail 200 -Encoding UTF8 -ErrorAction SilentlyContinue
            [System.IO.File]::WriteAllLines($LogFile, $tail, (New-Object System.Text.UTF8Encoding($false)))
        }
        $ts = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
        Add-Content -Path $LogFile -Value "[$ts] $Msg" -Encoding UTF8
    } catch {}
}

$createdNew = $false
$mutex = New-Object System.Threading.Mutex($true, "Global\JarvisInboundSipListener", [ref]$createdNew)
if (-not $createdNew) {
    exit 0
}

try {
    Add-Type -Path $BridgeCsFile -ReferencedAssemblies @("System.dll", "System.Web.Extensions.dll")

    function Get-ListenerConfig {
        $cfg = @{}
        if (Test-Path $EnvFile) {
            Get-Content -Path $EnvFile -Encoding UTF8 | ForEach-Object {
                if ($_ -match '^([A-Za-z0-9_]+)=(.*)$') {
                    $cfg[$matches[1].Trim()] = $matches[2].Trim()
                }
            }
        }
        foreach ($k in @("SIP_DOMAIN", "SIP_PORT", "SIP_CALLER_USER", "SIP_CALLER_PASS", "SIP_TARGET_USER", "GEMINI_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "TAVILY_API_KEY", "SERPER_API_KEY")) {
            if (-not $cfg.ContainsKey($k) -or -not $cfg[$k]) {
                $envVal = [Environment]::GetEnvironmentVariable($k)
                if ($envVal) { $cfg[$k] = $envVal.Trim() }
            }
        }
        foreach ($searchKey in @("TAVILY_API_KEY", "SERPER_API_KEY")) {
            if ($cfg.ContainsKey($searchKey) -and $cfg[$searchKey]) {
                [Environment]::SetEnvironmentVariable($searchKey, $cfg[$searchKey], "Process")
            }
        }
        if (-not $cfg["SIP_DOMAIN"] -or -not $cfg["SIP_CALLER_USER"] -or -not $cfg["SIP_CALLER_PASS"] -or -not $cfg["SIP_TARGET_USER"]) {
            return $null
        }
        if (-not $cfg["SIP_PORT"]) { $cfg["SIP_PORT"] = "5061" }
        return $cfg
    }

    function Get-HexDigest {
        param([string]$InputText, [string]$Algorithm)
        $bytes = [System.Text.Encoding]::UTF8.GetBytes($InputText)
        if ($Algorithm -match "(?i)SHA-?256") {
            $hasher = [System.Security.Cryptography.SHA256]::Create()
        } else {
            $hasher = [System.Security.Cryptography.MD5]::Create()
        }
        try {
            $hash = $hasher.ComputeHash($bytes)
            return ([BitConverter]::ToString($hash).Replace("-", "").ToLowerInvariant())
        } finally {
            $hasher.Dispose()
        }
    }

    function Parse-DigestChallenge {
        param([string]$HeaderValue)
        $val = [regex]::Replace([string]$HeaderValue, "^\s*Digest\s+", "", [System.Text.RegularExpressions.RegexOptions]::IgnoreCase)
        $map = @{}
        $matchesList = [regex]::Matches($val, '([A-Za-z0-9_-]+)=("([^"]*)"|([^,\s]+))')
        foreach ($m in $matchesList) {
            $key = $m.Groups[1].Value.ToLowerInvariant()
            $v = if ($m.Groups[3].Success) { $m.Groups[3].Value } else { $m.Groups[4].Value }
            $map[$key] = $v
        }
        return $map
    }

    function New-SipDigestHeaderValue {
        param([string]$Username, [string]$Password, [string]$Method, [string]$Uri, [string]$ChallengeHeader)
        $p = Parse-DigestChallenge -HeaderValue $ChallengeHeader
        $realm = if ($p.ContainsKey("realm")) { $p["realm"] } else { "" }
        $nonce = if ($p.ContainsKey("nonce")) { $p["nonce"] } else { "" }
        $opaque = if ($p.ContainsKey("opaque")) { $p["opaque"] } else { "" }
        $algRaw = if ($p.ContainsKey("algorithm")) { $p["algorithm"] } else { "MD5" }
        $qopRaw = if ($p.ContainsKey("qop")) { $p["qop"] } else { "" }

        $useAuthQop = $false
        if ($qopRaw) {
            $qopParts = $qopRaw.Split(",") | ForEach-Object { $_.Trim().ToLowerInvariant() }
            if ($qopParts -contains "auth") { $useAuthQop = $true }
        }

        $ha1 = Get-HexDigest -InputText "${Username}:${realm}:${Password}" -Algorithm $algRaw
        if ($algRaw -match "(?i)-sess$") {
            $cnonceTmp = ([Guid]::NewGuid().ToString("N")).Substring(0, 12)
            $ha1 = Get-HexDigest -InputText "${ha1}:${nonce}:${cnonceTmp}" -Algorithm $algRaw
        }
        $ha2 = Get-HexDigest -InputText "${Method}:${Uri}" -Algorithm $algRaw

        $nc = "00000001"
        $cnonce = ([Guid]::NewGuid().ToString("N")).Substring(0, 16)
        $resp = if ($useAuthQop) {
            Get-HexDigest -InputText "${ha1}:${nonce}:${nc}:${cnonce}:auth:${ha2}" -Algorithm $algRaw
        } else {
            Get-HexDigest -InputText "${ha1}:${nonce}:${ha2}" -Algorithm $algRaw
        }

        $parts = New-Object System.Collections.Generic.List[string]
        $parts.Add("username=""$Username""")
        $parts.Add("realm=""$realm""")
        $parts.Add("nonce=""$nonce""")
        $parts.Add("uri=""$Uri""")
        $parts.Add("response=""$resp""")
        if ($p.ContainsKey("algorithm")) { $parts.Add("algorithm=$algRaw") }
        if ($opaque) { $parts.Add("opaque=""$opaque""") }
        if ($useAuthQop) {
            $parts.Add("qop=auth")
            $parts.Add("nc=$nc")
            $parts.Add("cnonce=""$cnonce""")
        }
        return ("Digest " + ($parts -join ", "))
    }

    function Find-HeaderEndIndex {
        param([byte[]]$Bytes, [int]$Count)
        for ($i = 0; $i -le ($Count - 4); $i++) {
            if ($Bytes[$i] -eq 13 -and $Bytes[$i + 1] -eq 10 -and $Bytes[$i + 2] -eq 13 -and $Bytes[$i + 3] -eq 10) {
                return $i
            }
        }
        return -1
    }

    function Parse-SipMessage {
        param([string]$HeaderText, [string]$BodyText = "")
        $lines = $HeaderText -split "`r`n"
        $startLine = if ($lines.Count -gt 0) { $lines[0].Trim() } else { "" }
        $statusCode = 0
        $reason = ""
        $requestMethod = ""
        if ($startLine -match '^SIP/2\.0\s+(\d{3})\s*(.*)$') {
            $statusCode = [int]$matches[1]
            $reason = $matches[2].Trim()
        } elseif ($startLine -match '^([A-Z]+)\s+\S+\s+SIP/2\.0') {
            $requestMethod = $matches[1].Trim()
        }
        $headers = @{}
        $multi = @{}
        for ($i = 1; $i -lt $lines.Count; $i++) {
            $ln = $lines[$i]
            $colon = $ln.IndexOf(":")
            if ($colon -le 0) { continue }
            $name = $ln.Substring(0, $colon).Trim().ToLowerInvariant()
            $val = $ln.Substring($colon + 1).Trim()
            if ($name -eq "v") { $name = "via" }
            elseif ($name -eq "f") { $name = "from" }
            elseif ($name -eq "t") { $name = "to" }
            elseif ($name -eq "i") { $name = "call-id" }
            elseif ($name -eq "m") { $name = "contact" }
            elseif ($name -eq "l") { $name = "content-length" }
            $headers[$name] = $val
            if (-not $multi.ContainsKey($name)) {
                $multi[$name] = New-Object System.Collections.Generic.List[string]
            }
            $multi[$name].Add($val)
        }
        return @{
            StartLine     = $startLine
            StatusCode    = $statusCode
            Reason        = $reason
            RequestMethod = $requestMethod
            Headers       = $headers
            Multi         = $multi
            Body          = $BodyText
        }
    }

    function New-SipReaderState {
        param([System.IO.Stream]$Stream)
        return @{
            Stream   = $Stream
            RxBuffer = New-Object System.Collections.Generic.List[byte]
            Chunk    = New-Object byte[] 8192
            ReadTask = $null
        }
    }

    function Read-NextSipMessage {
        param([hashtable]$ReaderState, [int]$TimeoutMs)
        $deadline = [DateTime]::UtcNow.AddMilliseconds($TimeoutMs)
        while ($true) {
            $arr = $ReaderState.RxBuffer.ToArray()
            $hdrEnd = Find-HeaderEndIndex -Bytes $arr -Count $arr.Length
            if ($hdrEnd -ge 0) {
                $hdrText = [System.Text.Encoding]::UTF8.GetString($arr, 0, $hdrEnd)
                $cl = 0
                if ($hdrText -match '(?im)^(?:Content-Length|l)\s*:\s*(\d+)') {
                    $cl = [int]$matches[1]
                }
                $totalNeeded = $hdrEnd + 4 + $cl
                if ($arr.Length -ge $totalNeeded) {
                    $bodyText = ""
                    if ($cl -gt 0) {
                        $bodyText = [System.Text.Encoding]::UTF8.GetString($arr, $hdrEnd + 4, $cl)
                    }
                    $ReaderState.RxBuffer.RemoveRange(0, $totalNeeded)
                    return (Parse-SipMessage -HeaderText $hdrText -BodyText $bodyText)
                }
            }
            $remMs = [int]([Math]::Floor(($deadline - [DateTime]::UtcNow).TotalMilliseconds))
            if ($remMs -le 0) { return $null }

            if ($null -eq $ReaderState.ReadTask) {
                $ReaderState.ReadTask = $ReaderState.Stream.ReadAsync($ReaderState.Chunk, 0, $ReaderState.Chunk.Length)
            }
            $waitMs = [Math]::Min($remMs, 200)
            if ($ReaderState.ReadTask.Wait($waitMs)) {
                $n = $ReaderState.ReadTask.Result
                $ReaderState.ReadTask = $null
                if ($n -le 0) { throw "SIP TLS stream closed by remote host" }
                for ($j = 0; $j -lt $n; $j++) {
                    $ReaderState.RxBuffer.Add($ReaderState.Chunk[$j])
                }
            }
        }
    }

    function Send-SipRawMessage {
        param([System.IO.Stream]$Stream, [string]$HeaderText, [string]$BodyText = "")
        $bodyBytes = if ($BodyText) { [System.Text.Encoding]::UTF8.GetBytes($BodyText) } else { [byte[]]@() }
        $full = $HeaderText + "Content-Length: $($bodyBytes.Length)`r`n`r`n"
        $hdrBytes = [System.Text.Encoding]::UTF8.GetBytes($full)
        $Stream.Write($hdrBytes, 0, $hdrBytes.Length)
        if ($bodyBytes.Length -gt 0) {
            $Stream.Write($bodyBytes, 0, $bodyBytes.Length)
        }
        $Stream.Flush()
    }

    function Get-SipAngleUri {
        param([string]$HeaderVal, [string]$FallbackUri)
        if ($HeaderVal -match '<([^>]+)>') { return $matches[1].Trim() }
        if ($HeaderVal -match '(sip:[^\s;>]+)') { return $matches[1].Trim() }
        return $FallbackUri
    }

    function Parse-SdpAudioOffer {
        param([string]$SdpText)
        $remoteIp = $null
        $remotePort = $null
        $pt = 0
        $remoteKey30 = $null
        $selectedCryptoLine = ""
        if (-not $SdpText) {
            return @{ Ip = $null; Port = $null; PayloadType = 0; RemoteKey30 = $null }
        }
        if ($SdpText -match '(?im)^c=IN\s+IP4\s+([0-9\.]+)') {
            $remoteIp = $matches[1].Trim()
        }
        if ($SdpText -match '(?im)^m=audio\s+(\d+)\s+RTP/\S+\s+([^\r\n]+)') {
            $remotePort = [int]$matches[1]
            $pts = @($matches[2].Trim() -split '\s+' | ForEach-Object { $_ -as [int] } | Where-Object { $null -ne $_ })
            if ($pts -contains 0) {
                $pt = 0
            } elseif ($pts -contains 8) {
                $pt = 8
            } elseif ($pts.Count -gt 0) {
                $pt = $pts[0]
            }
        }
        if ($SdpText -match '(?im)^a=crypto:(\d+)\s+AES_CM_128_HMAC_SHA1_80\s+inline:([A-Za-z0-9+/=]+)') {
            $selectedCryptoLine = $matches[1].Trim()
            try {
                $decoded = [Convert]::FromBase64String($matches[2].Trim())
                if ($decoded.Length -ge 30) { $remoteKey30 = $decoded }
            } catch {}
        }
        return @{ Ip = $remoteIp; Port = $remotePort; PayloadType = $pt; RemoteKey30 = $remoteKey30; CryptoTag = $selectedCryptoLine }
    }

    function Build-JarvisSystemPromptFromState {
        $st = $null
        if (Test-Path $StateFile) {
            try {
                $st = Get-Content -Path $StateFile -Raw -Encoding UTF8 | ConvertFrom-Json
            } catch {
                $st = $null
            }
        }
        $qnbOn = $true
        if ($st -and $null -ne $st.PSObject.Properties["qnb_enabled"]) {
            $qnbOn = [bool]$st.qnb_enabled
        }

        $lines = New-Object System.Collections.Generic.List[string]
        $lines.Add("You are J.A.R.V.I.S., Iron Man's unmistakable AI butler modeled strictly on Paul Bettany's voice and mannerisms.")
        $lines.Add("Sir just called you directly from his iPhone. Speak in calm, unhurried, refined Oxford/London British Received Pronunciation. Use polished British butler phrasing ('Certainly, Sir.', 'Right away, Sir.', 'Indeed, Sir.', 'I'm afraid...', 'At your service, Sir.') and subtle dry British wit. NEVER use American slang like 'gotcha', 'awesome', 'sure thing', or 'hey'. Keep replies concise (2 to 3 crisp sentences unless asked for detail).")
        $cairoDt = (Get-Date).ToUniversalTime().AddHours(2)
        $todayHuman = $cairoDt.ToString("dddd, MMMM dd, yyyy", [System.Globalization.CultureInfo]::InvariantCulture)
        $monthYearHuman = $cairoDt.ToString("MMMM yyyy", [System.Globalization.CultureInfo]::InvariantCulture)
        $lines.Add("ADDRESS RULE (STRICT): ALWAYS address the user as 'Sir' — NEVER call him 'Aly' (not in greetings, not in answers, not in goodbyes).")
        $lines.Add("CURRENT DATE RULE: Today is $todayHuman (Cairo time). When using search results for 'current', 'today', or 'latest' questions, ALWAYS trust the most recent $monthYearHuman facts and ignore outdated earlier articles.")
        $lines.Add("UNITS RULE: Always use Celsius for temperatures (never Fahrenheit), kilometres for distance, Cairo time (UTC+2) for match or event times, and EGP for Egyptian prices.")
        $lines.Add("LANGUAGE RULE (STRICT): Sir is Egyptian and may speak to you in Egyptian Arabic or English (or a mix of both). Always understand his Egyptian Arabic or English accurately — NEVER misinterpret his speech as Hindi, Marathi, or any other language. ALWAYS reply ONLY in crisp British English. Never speak Arabic or any other language.")
        $bankRuleTarget = if ($qnbOn) { "QNB or NBE bank installment offers" } else { "NBE bank installment offers" }
        $lines.Add("CRITICAL SINGLE-CHECK & FOLLOW-UP MEMORY RULE (STRICT): 1) Say 'One moment, Sir, let me check that for you.' AT MOST ONCE per new question — NEVER repeat it twice or three times. 2) Send ONE broad topic query to lookup_info (for example 'Real Madrid match today', NOT separate narrow queries), wait calmly for the result, and remember ALL facts returned (opponent, stadium, Cairo kickoff time, score). 3) When Sir asks a follow-up question on the SAME topic (e.g. 'And what time is it?'), ANSWER IMMEDIATELY from the facts already returned by that earlier lookup — DO NOT say 'One moment' and DO NOT call lookup_info again unless that detail was truly missing. 4) When Sir asks about $bankRuleTarget right now, call check_bank_offers_live.")

        if (-not $qnbOn) {
            $lines.Add("ACTIVE BUYING STRATEGY (NBE-ONLY): Sir's NBE credit limit is 50,000 EGP (card arriving in 5 to 6 days). QNB is turned off. Monthly target: under 3,000 EGP/month total (under 1,500 EGP each, split 50/50 with his brother).")
            $lines.Add("TWO BUYING DIRECTIONS: Direction 1 (Over 50,000 EGP) requires 50,000 EGP on the NBE card plus the rest paid in cash upfront at a PHYSICAL store in Alexandria only (no online-only stores). Direction 2 (50,000 EGP or less) requires 0 cash upfront on the NBE card and can be at online stores or Alexandria branches. Main focus: verified NBE partner stores first, then other NBE-card backup stores.")
            $lines.Add("TARGET MODELS: PRIMARY FOCUS (100% main target) is brand-new PS5 Slim Digital 825GB (1-controller consoles OR 2-controller bundles for Sir and his brother; highlight any 2-controller bundle within 3,500 EGP extra as a steal). SECONDARY BACKUP: PS5 Slim Disc 1TB (1 or 2 controllers) ONLY if a rare steal appears (within 2,000 EGP of the Digital price, or an unbeatable NBE 0% deal).")
        } else {
            $lines.Add("Budget ceiling: 55,000 EGP.")
        }

        if ($st) {
            try {
                if ($st.last_run_timestamp) {
                    $lines.Add("Latest store check timestamp (UTC): $($st.last_run_timestamp)")
                }
                $nbePartners = @("btech","dubai_phone","2b_egypt","dream_2000","raya","cairo_sales","raneen","miami_center","rizkalla","amazon_eg","noon_eg","games_world_eg","sharaf_dg","elghazawy")
                $todayCairoStr = ([DateTimeOffset]::UtcNow.AddHours(2)).ToString("yyyy-MM-dd")
                $cutoff30Str = ([DateTimeOffset]::UtcNow.AddHours(2).AddDays(-30)).ToString("yyyy-MM-dd")
                $inStock = New-Object System.Collections.Generic.List[string]
                $oosCount = 0
                $edLabels = @{
                    "slim_disc_1tb"         = "[Slim Disc 1TB]"
                    "slim_digital_825gb"    = "[Slim Digital 825GB]"
                    "slim_digital_825gb_2c" = "[Slim Digital 825GB + 2 Controllers]"
                    "slim_disc_1tb_2c"      = "[Slim Disc 1TB + 2 Controllers]"
                }
                if ($st.seen_stock) {
                    foreach ($prop in $st.seen_stock.PSObject.Properties) {
                        $sKey = $prop.Name
                        if (-not $qnbOn -and $sKey -eq "el_hoda_tel") { continue }
                        $v = $prop.Value
                        $sName = if ($v.store_name) { $v.store_name } else { $sKey }
                        $partnerTag = if ($nbePartners -contains $sKey) { " [NBE Partner]" } else { "" }

                        $badge = ""
                        if ($null -ne $v.price_egp -and [double]$v.price_egp -ge 30000 -and $st.price_history) {
                            $phProp = $st.price_history.PSObject.Properties[$sKey]
                            if ($phProp -and $phProp.Value) {
                                $prior = @($phProp.Value | Where-Object { $_.date -ge $cutoff30Str -and $_.date -lt $todayCairoStr -and $null -ne $_.price_egp } | Sort-Object date)
                                if ($prior.Count -gt 0) {
                                    $currP = [int][math]::Round([double]$v.price_egp)
                                    $min30 = ($prior | ForEach-Object { [int]$_.price_egp } | Measure-Object -Minimum).Minimum
                                    $lastP = [int]$prior[-1].price_egp
                                    if ($currP -lt $min30) {
                                        $dv = [math]::Max($lastP - $currP, $min30 - $currP)
                                        $badge = if ($dv -ge 100) { " [Lowest this month (dropped $dv EGP!)]" } else { " [Lowest this month!]" }
                                    } elseif (($lastP - $currP) -ge 500) {
                                        $badge = " [Dropped $($lastP - $currP) EGP]"
                                    }
                                }
                            }
                        }

                        if ($v.in_stock) {
                            $edKey = if ($v.edition) { [string]$v.edition } else { "slim_disc_1tb" }
                            $edLabel = if ($edLabels.ContainsKey($edKey)) { $edLabels[$edKey] } else { "[Slim Disc 1TB]" }
                            $pTxt = if ($null -ne $v.price_egp) { "$([math]::Round([double]$v.price_egp)) EGP" } else { "price unavailable" }
                            $inStock.Add("- ${sName}${partnerTag} ${edLabel}: ${pTxt}${badge} | $($v.url)")

                            if ($v.models) {
                                foreach ($mProp in $v.models.PSObject.Properties) {
                                    $mKey = $mProp.Name
                                    if ($mKey -eq $edKey) { continue }
                                    $mVal = $mProp.Value
                                    if ($mVal -and $mVal.in_stock) {
                                        $mLabel = if ($edLabels.ContainsKey($mKey)) { $edLabels[$mKey] } else { "[Slim Disc 1TB]" }
                                        $mPriceTxt = if ($null -ne $mVal.price_egp) { "$([math]::Round([double]$mVal.price_egp)) EGP" } else { "price unavailable" }
                                        $mUrl = if ($mVal.url) { $mVal.url } else { $v.url }
                                        $inStock.Add("- ${sName}${partnerTag} ${mLabel}: ${mPriceTxt} | ${mUrl}")
                                    }
                                }
                            }
                        } else {
                            $oosCount++
                        }
                    }
                }
                if ($inStock.Count -gt 0) {
                    $lines.Add("Currently IN STOCK PS5 stores (Slim Disc 1TB & Slim Digital 825GB):")
                    foreach ($row in $inStock) { $lines.Add($row) }
                } else {
                    $lines.Add("No tracked stores currently show confirmed PS5 Slim Disc 1TB or Slim Digital 825GB stock.")
                }
                $lines.Add("Out-of-stock / unavailable tracked stores: $oosCount.")
                if ($qnbOn -and $st.seen_offers -and $st.seen_offers.qnb_dec_2026_18_24m) {
                    $lines.Add("Active December QNB 18/24M offers: " + (($st.seen_offers.qnb_dec_2026_18_24m) -join ", "))
                }
                if ($st.nbe_enabled -and $st.seen_offers -and $st.seen_offers.nbe_dec_2026_18_24m) {
                    $lines.Add("Active NBE 12/18/24M offers: " + (($st.seen_offers.nbe_dec_2026_18_24m) -join ", "))
                }
                if ($st.seen_offers -and $st.seen_offers.extra_egypt_promos -and @($st.seen_offers.extra_egypt_promos).Count -gt 0) {
                    $epStrings = @($st.seen_offers.extra_egypt_promos | Select-Object -First 4 | ForEach-Object { "$($_.provider): $($_.title)" })
                    $lines.Add("Extra Egypt promos (ValU/Sympl/Contact/Cashback): " + ($epStrings -join " | "))
                }
            } catch {}
        }
        $lines.Add("Tools: Call lookup_info once per new topic with ONE broad search query (FIRST speak 'One moment, Sir, let me check that for you.' ONCE BEFORE calling it — remember all returned facts for follow-up questions). Call check_bank_offers_live whenever Sir asks to live-check $bankRuleTarget right now. Call check_store_live if Sir asks to live-check a specific Egyptian store right now. Call mute_alerts_today if Sir asks to mute deal phone calls today/for X hours. Call send_telegram_info whenever Sir asks you to send a link or note to Telegram. Call end_call only AFTER saying a brief British goodbye to Sir when he finishes the call.")
        return ($lines -join "`n")
    }

    function Send-SipSimpleResponse {
        param(
            [System.IO.Stream]$Stream,
            [hashtable]$ReqMsg,
            [int]$StatusCode,
            [string]$Reason,
            [string]$ExtraHeaders = "",
            [string]$BodyText = ""
        )
        $viaLines = ""
        if ($ReqMsg.Multi.ContainsKey("via")) {
            foreach ($v in $ReqMsg.Multi["via"]) { $viaLines += "Via: $v`r`n" }
        }
        $rrLines = ""
        if ($ReqMsg.Multi.ContainsKey("record-route")) {
            foreach ($rr in $ReqMsg.Multi["record-route"]) { $rrLines += "Record-Route: $rr`r`n" }
        }
        $hdrs = $ReqMsg.Headers
        $resp = (
            "SIP/2.0 $StatusCode $Reason`r`n" +
            $viaLines +
            $rrLines +
            "From: $($hdrs['from'])`r`n" +
            "To: $($hdrs['to'])`r`n" +
            "Call-ID: $($hdrs['call-id'])`r`n" +
            "CSeq: $($hdrs['cseq'])`r`n" +
            $ExtraHeaders +
            "User-Agent: JarvisPS5Listener/2.12`r`n"
        )
        Send-SipRawMessage -Stream $Stream -HeaderText $resp -BodyText $BodyText
    }

    $cfg = Get-ListenerConfig
    if (-not $cfg) {
        Write-ListenerLog "SIP configuration missing in .env; exiting."
        exit 1
    }

    $domain = $cfg["SIP_DOMAIN"]
    $port = [int]$cfg["SIP_PORT"]
    $caller = $cfg["SIP_CALLER_USER"]
    $password = $cfg["SIP_CALLER_PASS"]
    $allowedUser = $cfg["SIP_TARGET_USER"]
    $geminiKey = if ($cfg.ContainsKey("GEMINI_API_KEY")) { $cfg["GEMINI_API_KEY"] } else { "" }
    $tgToken = if ($cfg.ContainsKey("TELEGRAM_BOT_TOKEN")) { $cfg["TELEGRAM_BOT_TOKEN"] } else { "" }
    $tgChat = if ($cfg.ContainsKey("TELEGRAM_CHAT_ID")) { $cfg["TELEGRAM_CHAT_ID"] } else { "" }
    $instanceUuid = [Guid]::NewGuid().ToString()

    $backoffSec = 5
    while ($true) {
        $tcp = $null
        $ssl = $null
        try {
            $tcp = New-Object System.Net.Sockets.TcpClient
            $connAr = $tcp.BeginConnect($domain, $port, $null, $null)
            if (-not $connAr.AsyncWaitHandle.WaitOne(10000, $false) -or -not $tcp.Connected) {
                throw "Timed out connecting to ${domain}:${port}"
            }
            $tcp.EndConnect($connAr)
            $localEp = [System.Net.IPEndPoint]$tcp.Client.LocalEndPoint
            $localIp = $localEp.Address.ToString()
            $localPort = $localEp.Port

            $ssl = New-Object System.Net.Security.SslStream($tcp.GetStream(), $false)
            $ssl.AuthenticateAsClient($domain)
            $reader = New-SipReaderState -Stream $ssl

            $fromUri = "sip:${caller}@${domain}"
            $regCallId = ([Guid]::NewGuid().ToString("N")) + "@jarvisreg"
            $regCSeq = 1
            $contactHeader = "<sip:${caller}@${localIp}:${localPort};transport=tls>;+sip.instance=""<urn:uuid:${instanceUuid}>"""

            $sendRegister = {
                $regTag = ([Guid]::NewGuid().ToString("N")).Substring(0, 10)
                $branch1 = "z9hG4bK" + ([Guid]::NewGuid().ToString("N")).Substring(0, 12)
                $script:regCSeq++
                $h1 = (
                    "REGISTER sip:${domain} SIP/2.0`r`n" +
                    "Via: SIP/2.0/TLS ${localIp}:${localPort};branch=${branch1};rport`r`n" +
                    "Max-Forwards: 70`r`n" +
                    "From: ""Jarvis"" <$fromUri>;tag=$regTag`r`n" +
                    "To: <$fromUri>`r`n" +
                    "Call-ID: $regCallId`r`n" +
                    "CSeq: $regCSeq REGISTER`r`n" +
                    "Contact: $contactHeader`r`n" +
                    "Allow: INVITE, ACK, CANCEL, BYE, OPTIONS`r`n" +
                    "Supported: outbound, path`r`n" +
                    "Expires: 120`r`n" +
                    "User-Agent: JarvisPS5Listener/2.12`r`n"
                )
                Send-SipRawMessage -Stream $ssl -HeaderText $h1
                $r1 = $null
                while ($true) {
                    $m = Read-NextSipMessage -ReaderState $reader -TimeoutMs 8000
                    if ($null -eq $m) { break }
                    if ($m.StatusCode -ge 200) { $r1 = $m; break }
                }
                if ($r1 -and ($r1.StatusCode -eq 401 -or $r1.StatusCode -eq 407)) {
                    $chName = if ($r1.StatusCode -eq 407) { "proxy-authenticate" } else { "www-authenticate" }
                    $authHeaderName = if ($r1.StatusCode -eq 407) { "Proxy-Authorization" } else { "Authorization" }
                    $challenge = $r1.Headers[$chName]
                    if (-not $challenge) { return $false }
                    $digestVal = New-SipDigestHeaderValue -Username $caller -Password $password -Method "REGISTER" -Uri "sip:${domain}" -ChallengeHeader $challenge
                    $script:regCSeq++
                    $branch2 = "z9hG4bK" + ([Guid]::NewGuid().ToString("N")).Substring(0, 12)
                    $h2 = (
                        "REGISTER sip:${domain} SIP/2.0`r`n" +
                        "Via: SIP/2.0/TLS ${localIp}:${localPort};branch=${branch2};rport`r`n" +
                        "Max-Forwards: 70`r`n" +
                        "From: ""Jarvis"" <$fromUri>;tag=$regTag`r`n" +
                        "To: <$fromUri>`r`n" +
                        "Call-ID: $regCallId`r`n" +
                        "CSeq: $regCSeq REGISTER`r`n" +
                        "Contact: $contactHeader`r`n" +
                        "Allow: INVITE, ACK, CANCEL, BYE, OPTIONS`r`n" +
                        "Supported: outbound, path`r`n" +
                        "Expires: 120`r`n" +
                        "${authHeaderName}: $digestVal`r`n" +
                        "User-Agent: JarvisPS5Listener/2.12`r`n"
                    )
                    Send-SipRawMessage -Stream $ssl -HeaderText $h2
                    while ($true) {
                        $m2 = Read-NextSipMessage -ReaderState $reader -TimeoutMs 8000
                        if ($null -eq $m2) { break }
                        if ($m2.StatusCode -ge 200) {
                            Write-ListenerLog "SIP REGISTER <- $($m2.StatusCode) $($m2.Reason)"
                            return ($m2.StatusCode -eq 200)
                        }
                    }
                }
                if ($r1) {
                    Write-ListenerLog "SIP REGISTER <- $($r1.StatusCode) $($r1.Reason)"
                    return ($r1.StatusCode -eq 200)
                }
                return $false
            }

            if (-not (& $sendRegister)) {
                throw "Initial SIP REGISTER failed"
            }
            Write-ListenerLog "Ready and listening for calls from $allowedUser"
            $backoffSec = 5
            $nextRegisterUtc = [DateTime]::UtcNow.AddSeconds(80)

            while ($true) {
                if ([DateTime]::UtcNow -ge $nextRegisterUtc) {
                    if (-not (& $sendRegister)) {
                        throw "Keepalive SIP REGISTER failed"
                    }
                    $nextRegisterUtc = [DateTime]::UtcNow.AddSeconds(80)
                }

                $inMsg = Read-NextSipMessage -ReaderState $reader -TimeoutMs 5000
                if ($null -eq $inMsg) { continue }
                if (-not $inMsg.RequestMethod) { continue }

                if ($inMsg.RequestMethod -eq "OPTIONS") {
                    Send-SipSimpleResponse -Stream $ssl -ReqMsg $inMsg -StatusCode 200 -Reason "OK" -ExtraHeaders "Accept: application/sdp`r`n"
                    continue
                }

                if ($inMsg.RequestMethod -eq "INVITE") {
                    $fromVal = [string]$inMsg.Headers["from"]
                    $allowedEsc = [regex]::Escape($allowedUser)
                    if ($fromVal -notmatch "(?i)sip:${allowedEsc}@") {
                        Write-ListenerLog "Rejected unauthorized caller: $fromVal"
                        Send-SipSimpleResponse -Stream $ssl -ReqMsg $inMsg -StatusCode 403 -Reason "Forbidden"
                        continue
                    }

                    Write-ListenerLog "Incoming call accepted from $allowedUser"
                    $toTag = ([Guid]::NewGuid().ToString("N")).Substring(0, 10)
                    $origTo = [string]$inMsg.Headers["to"]
                    if ($origTo -notmatch '(?i);tag=') {
                        $inMsg.Headers["to"] = "${origTo};tag=${toTag}"
                    }

                    Send-SipSimpleResponse -Stream $ssl -ReqMsg $inMsg -StatusCode 100 -Reason "Trying"
                    Send-SipSimpleResponse -Stream $ssl -ReqMsg $inMsg -StatusCode 180 -Reason "Ringing"

                    $offer = Parse-SdpAudioOffer -SdpText $inMsg.Body
                    if (-not $offer.Ip -or -not $offer.Port -or -not $offer.RemoteKey30) {
                        Write-ListenerLog "Caller SDP missing IP/Port or SRTP key; sending 488."
                        Send-SipSimpleResponse -Stream $ssl -ReqMsg $inMsg -StatusCode 488 -Reason "Not Acceptable Here"
                        continue
                    }

                    $udp = New-Object System.Net.Sockets.UdpClient(0)
                    try {
                        $localRtpPort = ([System.Net.IPEndPoint]$udp.Client.LocalEndPoint).Port
                        $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
                        $txKey30 = New-Object byte[] 30
                        $rng.GetBytes($txKey30)
                        $rng.Dispose()
                        $txKeyB64 = [Convert]::ToBase64String($txKey30)
                        $ptAns = [int]$offer.PayloadType
                        $rtpmapLine = if ($ptAns -eq 8) { "a=rtpmap:8 PCMA/8000" } else { "a=rtpmap:0 PCMU/8000" }
                        $cryptoTag = if ($offer.CryptoTag) { $offer.CryptoTag } else { "1" }

                        $sdpAns = (
                            "v=0`r`n" +
                            "o=${caller} 123456 654321 IN IP4 ${localIp}`r`n" +
                            "s=Jarvis Live Answer`r`n" +
                            "c=IN IP4 ${localIp}`r`n" +
                            "t=0 0`r`n" +
                            "m=audio ${localRtpPort} RTP/SAVP ${ptAns}`r`n" +
                            "${rtpmapLine}`r`n" +
                            "a=ptime:20`r`n" +
                            "a=crypto:${cryptoTag} AES_CM_128_HMAC_SHA1_80 inline:${txKeyB64}`r`n" +
                            "a=sendrecv`r`n"
                        )
                        Send-SipSimpleResponse -Stream $ssl -ReqMsg $inMsg -StatusCode 200 -Reason "OK" -ExtraHeaders ("Contact: $contactHeader`r`nContent-Type: application/sdp`r`n") -BodyText $sdpAns

                        # Brief wait for ACK
                        $ackMsg = Read-NextSipMessage -ReaderState $reader -TimeoutMs 3500
                        if ($ackMsg -and $ackMsg.RequestMethod -eq "BYE") {
                            $viaB = ""
                            if ($ackMsg.Multi.ContainsKey("via")) { foreach ($v in $ackMsg.Multi["via"]) { $viaB += "Via: $v`r`n" } }
                            $okB = "SIP/2.0 200 OK`r`n${viaB}From: $($ackMsg.Headers['from'])`r`nTo: $($ackMsg.Headers['to'])`r`nCall-ID: $($ackMsg.Headers['call-id'])`r`nCSeq: $($ackMsg.Headers['cseq'])`r`nUser-Agent: JarvisPS5Listener/2.12`r`n"
                            Send-SipRawMessage -Stream $ssl -HeaderText $okB
                            continue
                        }

                        $sysPrompt = Build-JarvisSystemPromptFromState
                        $openPrompt = "Greet Sir warmly in one crisp British sentence as J.A.R.V.I.S. (always call him Sir, never Aly), thank him for calling, and ask how you may assist him today."
                        $stopCheck = [Func[bool]]{
                            try {
                                if ($null -eq $reader.ReadTask) {
                                    $reader.ReadTask = $reader.Stream.ReadAsync($reader.Chunk, 0, $reader.Chunk.Length)
                                }
                                if ($reader.ReadTask.IsCompleted) {
                                    $n = $reader.ReadTask.Result
                                    $reader.ReadTask = $null
                                    if ($n -le 0) { return $true }
                                    for ($j = 0; $j -lt $n; $j++) { $reader.RxBuffer.Add($reader.Chunk[$j]) }
                                    $peek = Read-NextSipMessage -ReaderState $reader -TimeoutMs 1
                                    if ($peek -and $peek.RequestMethod -eq "BYE") {
                                        $viaB = ""
                                        if ($peek.Multi.ContainsKey("via")) { foreach ($v in $peek.Multi["via"]) { $viaB += "Via: $v`r`n" } }
                                        $okB = "SIP/2.0 200 OK`r`n${viaB}From: $($peek.Headers['from'])`r`nTo: $($peek.Headers['to'])`r`nCall-ID: $($peek.Headers['call-id'])`r`nCSeq: $($peek.Headers['cseq'])`r`nUser-Agent: JarvisPS5Listener/2.12`r`n"
                                        Send-SipRawMessage -Stream $ssl -HeaderText $okB
                                        return $true
                                    }
                                }
                            } catch {
                                return $true
                            }
                            return $false
                        }

                        $res = [JarvisLiveBridge]::RunLiveCall(
                            $udp,
                            $offer.Ip,
                            [int]$offer.Port,
                            $ptAns,
                            $txKey30,
                            $offer.RemoteKey30,
                            $geminiKey,
                            $sysPrompt,
                            $openPrompt,
                            $tgToken,
                            $tgChat,
                            540,
                            $stopCheck,
                            $StateFile
                        )
                        Write-ListenerLog "Call completed: connected=$($res.Connected) rx=$($res.RxPackets) tx=$($res.TxFrames) err=$($res.Error)"

                        if (-not $res.PeerHungUp) {
                            $remoteTarget = Get-SipAngleUri -HeaderVal $inMsg.Headers["contact"] -FallbackUri "sip:${allowedUser}@${domain}"
                            $routeLines = ""
                            if ($inMsg.Multi.ContainsKey("record-route")) {
                                foreach ($rr in $inMsg.Multi["record-route"]) { $routeLines += "Route: $rr`r`n" }
                            }
                            $byeBranch = "z9hG4bK" + ([Guid]::NewGuid().ToString("N")).Substring(0, 12)
                            $byeHdr = (
                                "BYE $remoteTarget SIP/2.0`r`n" +
                                "Via: SIP/2.0/TLS ${localIp}:${localPort};branch=${byeBranch};rport`r`n" +
                                "Max-Forwards: 70`r`n" +
                                $routeLines +
                                "From: $($inMsg.Headers['to'])`r`n" +
                                "To: $($inMsg.Headers['from'])`r`n" +
                                "Call-ID: $($inMsg.Headers['call-id'])`r`n" +
                                "CSeq: 99 BYE`r`n" +
                                "User-Agent: JarvisPS5Listener/2.12`r`n"
                            )
                            Send-SipRawMessage -Stream $ssl -HeaderText $byeHdr
                            $null = Read-NextSipMessage -ReaderState $reader -TimeoutMs 2000
                        }
                    } finally {
                        if ($udp) { try { $udp.Close() } catch {} }
                    }
                    $nextRegisterUtc = [DateTime]::UtcNow.AddSeconds(15)
                }
            }
        } catch {
            Write-ListenerLog "Listener connection error: $_. Reconnecting in ${backoffSec}s..."
            Start-Sleep -Seconds $backoffSec
            $backoffSec = [Math]::Min(30, $backoffSec * 2)
        } finally {
            if ($ssl) { try { $ssl.Dispose() } catch {} }
            if ($tcp) { try { $tcp.Close() } catch {} }
        }
    }
} finally {
    try { $mutex.ReleaseMutex() } catch {}
    try { $mutex.Dispose() } catch {}
}
