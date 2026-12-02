param(
    [string]$DisplayName = "PS5 PERFECT DEAL",
    [int]$RingSeconds = 25,
    [int]$MaxAttempts = 3,
    [int]$RetryDelaySeconds = 15
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$EnvFile = Join-Path $ScriptDir ".env"

function Get-SipConfig {
    $cfg = @{}
    if (Test-Path $EnvFile) {
        Get-Content -Path $EnvFile -Encoding UTF8 | ForEach-Object {
            if ($_ -match '^([A-Za-z0-9_]+)=(.*)$') {
                $cfg[$matches[1].Trim()] = $matches[2].Trim()
            }
        }
    }
    foreach ($k in @("SIP_DOMAIN", "SIP_PORT", "SIP_CALLER_USER", "SIP_CALLER_PASS", "SIP_TARGET_USER")) {
        if (-not $cfg.ContainsKey($k) -or -not $cfg[$k]) {
            $envVal = [Environment]::GetEnvironmentVariable($k)
            if ($envVal) { $cfg[$k] = $envVal.Trim() }
        }
    }
    if (-not $cfg["SIP_DOMAIN"] -or -not $cfg["SIP_CALLER_USER"] -or -not $cfg["SIP_CALLER_PASS"] -or -not $cfg["SIP_TARGET_USER"]) {
        return $null
    }
    if (-not $cfg["SIP_PORT"]) { $cfg["SIP_PORT"] = "5061" }
    return $cfg
}

function Get-SanitizedDisplayName {
    param([string]$Name)
    $clean = [regex]::Replace([string]$Name, "[^A-Za-z0-9 \-]", " ")
    $clean = ([regex]::Replace($clean, "\s+", " ")).Trim()
    if (-not $clean) { $clean = "PS5 PERFECT DEAL" }
    if ($clean.Length -gt 32) { $clean = $clean.Substring(0, 32).Trim() }
    return $clean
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
    param(
        [string]$Username,
        [string]$Password,
        [string]$Method,
        [string]$Uri,
        [string]$ChallengeHeader
    )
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
    if ($useAuthQop) {
        $resp = Get-HexDigest -InputText "${ha1}:${nonce}:${nc}:${cnonce}:auth:${ha2}" -Algorithm $algRaw
    } else {
        $resp = Get-HexDigest -InputText "${ha1}:${nonce}:${ha2}" -Algorithm $algRaw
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
    param([string]$HeaderText)
    $lines = $HeaderText -split "`r`n"
    $startLine = if ($lines.Count -gt 0) { $lines[0].Trim() } else { "" }
    $statusCode = 0
    $reason = ""
    if ($startLine -match '^SIP/2\.0\s+(\d{3})\s*(.*)$') {
        $statusCode = [int]$matches[1]
        $reason = $matches[2].Trim()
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
        StartLine  = $startLine
        StatusCode = $statusCode
        Reason     = $reason
        Headers    = $headers
        Multi      = $multi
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
                $ReaderState.RxBuffer.RemoveRange(0, $totalNeeded)
                return (Parse-SipMessage -HeaderText $hdrText)
            }
        }

        $remMs = [int]([Math]::Floor(($deadline - [DateTime]::UtcNow).TotalMilliseconds))
        if ($remMs -le 0) { return $null }

        if ($null -eq $ReaderState.ReadTask) {
            $ReaderState.ReadTask = $ReaderState.Stream.ReadAsync($ReaderState.Chunk, 0, $ReaderState.Chunk.Length)
        }
        $waitMs = [Math]::Min($remMs, 500)
        if ($ReaderState.ReadTask.Wait($waitMs)) {
            $n = $ReaderState.ReadTask.Result
            $ReaderState.ReadTask = $null
            if ($n -le 0) { return $null }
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

function Invoke-SingleSipCallAttempt {
    param(
        [string]$Domain,
        [int]$Port,
        [string]$Caller,
        [string]$Password,
        [string]$Target,
        [string]$SafeDisplay,
        [int]$RingSec
    )

    $tcp = $null
    $ssl = $null
    try {
        $tcp = New-Object System.Net.Sockets.TcpClient
        $connAr = $tcp.BeginConnect($Domain, $Port, $null, $null)
        if (-not $connAr.AsyncWaitHandle.WaitOne(10000, $false) -or -not $tcp.Connected) {
            throw "Timed out connecting to ${Domain}:${Port}"
        }
        $tcp.EndConnect($connAr)

        $localEp = [System.Net.IPEndPoint]$tcp.Client.LocalEndPoint
        $localIp = $localEp.Address.ToString()
        $localPort = $localEp.Port

        $ssl = New-Object System.Net.Security.SslStream($tcp.GetStream(), $false)
        $ssl.AuthenticateAsClient($Domain)
        $reader = New-SipReaderState -Stream $ssl

        $fromUri = "sip:${Caller}@${Domain}"
        $targetUri = "sip:${Target}@${Domain}"
        $contactHeader = "<sip:${Caller}@${localIp}:${localPort};transport=tls>"
        $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
        $key30 = New-Object byte[] 30
        $rng.GetBytes($key30)
        $key30B64 = [Convert]::ToBase64String($key30)
        $key46 = New-Object byte[] 46
        $rng.GetBytes($key46)
        $key46B64 = [Convert]::ToBase64String($key46)
        $rng.Dispose()

        $sdpBody = (
            "v=0`r`n" +
            "o=${Caller} 123456 654321 IN IP4 ${localIp}`r`n" +
            "s=PS5 Monitor Call`r`n" +
            "c=IN IP4 ${localIp}`r`n" +
            "t=0 0`r`n" +
            "m=audio 40000 RTP/SAVP 96 0 8 101`r`n" +
            "a=rtpmap:96 opus/48000/2`r`n" +
            "a=fmtp:96 useinbandfec=1`r`n" +
            "a=rtpmap:0 PCMU/8000`r`n" +
            "a=rtpmap:8 PCMA/8000`r`n" +
            "a=rtpmap:101 telephone-event/8000`r`n" +
            "a=crypto:1 AES_CM_128_HMAC_SHA1_80 inline:${key30B64}`r`n" +
            "a=crypto:2 AES_256_CM_HMAC_SHA1_80 inline:${key46B64}`r`n" +
            "a=sendrecv`r`n"
        )

        $invokeRegister = {
            $regCallId = ([Guid]::NewGuid().ToString("N")) + "@ps5reg"
            $regTag = ([Guid]::NewGuid().ToString("N")).Substring(0, 10)
            $regBranch1 = "z9hG4bK" + ([Guid]::NewGuid().ToString("N")).Substring(0, 12)
            $regHdr1 = (
                "REGISTER sip:${Domain} SIP/2.0`r`n" +
                "Via: SIP/2.0/TLS ${localIp}:${localPort};branch=${regBranch1};rport`r`n" +
                "Max-Forwards: 70`r`n" +
                "From: ""$SafeDisplay"" <$fromUri>;tag=$regTag`r`n" +
                "To: <$fromUri>`r`n" +
                "Call-ID: $regCallId`r`n" +
                "CSeq: 1 REGISTER`r`n" +
                "Contact: $contactHeader`r`n" +
                "Expires: 120`r`n" +
                "User-Agent: JarvisPS5Monitor/2.10`r`n"
            )
            Send-SipRawMessage -Stream $ssl -HeaderText $regHdr1
            $r1 = $null
            while ($true) {
                $m = Read-NextSipMessage -ReaderState $reader -TimeoutMs 8000
                if ($null -eq $m) { break }
                Write-Host "SIP REGISTER <- $($m.StatusCode) $($m.Reason)"
                if ($m.StatusCode -ge 200) { $r1 = $m; break }
            }
            if ($r1 -and ($r1.StatusCode -eq 401 -or $r1.StatusCode -eq 407)) {
                $chName = if ($r1.StatusCode -eq 407) { "proxy-authenticate" } else { "www-authenticate" }
                $authHeaderName = if ($r1.StatusCode -eq 407) { "Proxy-Authorization" } else { "Authorization" }
                $challenge = $r1.Headers[$chName]
                if (-not $challenge) { return $false }
                $digestVal = New-SipDigestHeaderValue -Username $Caller -Password $Password -Method "REGISTER" -Uri "sip:${Domain}" -ChallengeHeader $challenge
                $regBranch2 = "z9hG4bK" + ([Guid]::NewGuid().ToString("N")).Substring(0, 12)
                $regHdr2 = (
                    "REGISTER sip:${Domain} SIP/2.0`r`n" +
                    "Via: SIP/2.0/TLS ${localIp}:${localPort};branch=${regBranch2};rport`r`n" +
                    "Max-Forwards: 70`r`n" +
                    "From: ""$SafeDisplay"" <$fromUri>;tag=$regTag`r`n" +
                    "To: <$fromUri>`r`n" +
                    "Call-ID: $regCallId`r`n" +
                    "CSeq: 2 REGISTER`r`n" +
                    "Contact: $contactHeader`r`n" +
                    "Expires: 120`r`n" +
                    "${authHeaderName}: $digestVal`r`n" +
                    "User-Agent: JarvisPS5Monitor/2.10`r`n"
                )
                Send-SipRawMessage -Stream $ssl -HeaderText $regHdr2
                while ($true) {
                    $m2 = Read-NextSipMessage -ReaderState $reader -TimeoutMs 8000
                    if ($null -eq $m2) { break }
                    Write-Host "SIP REGISTER <- $($m2.StatusCode) $($m2.Reason)"
                    if ($m2.StatusCode -ge 200) { return ($m2.StatusCode -eq 200) }
                }
            }
            return ($r1 -and $r1.StatusCode -eq 200)
        }

        $didRegister = $false
        $outcome = "error"

        for ($attempt = 1; $attempt -le 2; $attempt++) {
            $callId = ([Guid]::NewGuid().ToString("N")) + "@ps5monitor"
            $fromTag = ([Guid]::NewGuid().ToString("N")).Substring(0, 10)
            $cseq = 1
            $branch = "z9hG4bK" + ([Guid]::NewGuid().ToString("N")).Substring(0, 12)

            $inv1 = (
                "INVITE $targetUri SIP/2.0`r`n" +
                "Via: SIP/2.0/TLS ${localIp}:${localPort};branch=${branch};rport`r`n" +
                "Max-Forwards: 70`r`n" +
                "From: ""$SafeDisplay"" <$fromUri>;tag=$fromTag`r`n" +
                "To: <$targetUri>`r`n" +
                "Call-ID: $callId`r`n" +
                "CSeq: $cseq INVITE`r`n" +
                "Contact: $contactHeader`r`n" +
                "Allow: INVITE, ACK, CANCEL, BYE, OPTIONS`r`n" +
                "Supported: outbound`r`n" +
                "User-Agent: JarvisPS5Monitor/2.10`r`n" +
                "Content-Type: application/sdp`r`n"
            )
            Send-SipRawMessage -Stream $ssl -HeaderText $inv1 -BodyText $sdpBody

            $ringSeen = $false
            $needRegisterRetry = $false
            $ringDeadline = [DateTime]::UtcNow.AddSeconds($RingSec)

            while ([DateTime]::UtcNow -lt $ringDeadline) {
                $remMs = [int]([Math]::Max(500, ($ringDeadline - [DateTime]::UtcNow).TotalMilliseconds))
                $msg = Read-NextSipMessage -ReaderState $reader -TimeoutMs $remMs
                if ($null -eq $msg) { continue }
                if ($msg.StatusCode -eq 0) { continue }

                Write-Host "SIP <- $($msg.StatusCode) $($msg.Reason)"
                $toHdr = if ($msg.Headers.ContainsKey("to")) { $msg.Headers["to"] } else { "<$targetUri>" }

                if ($msg.StatusCode -eq 100 -or $msg.StatusCode -eq 110) {
                    continue
                }
                if ($msg.StatusCode -eq 180 -or $msg.StatusCode -eq 183) {
                    $ringSeen = $true
                    continue
                }

                if ($msg.StatusCode -eq 407 -or $msg.StatusCode -eq 401) {
                    $ackHdr = (
                        "ACK $targetUri SIP/2.0`r`n" +
                        "Via: SIP/2.0/TLS ${localIp}:${localPort};branch=${branch};rport`r`n" +
                        "Max-Forwards: 70`r`n" +
                        "From: ""$SafeDisplay"" <$fromUri>;tag=$fromTag`r`n" +
                        "To: $toHdr`r`n" +
                        "Call-ID: $callId`r`n" +
                        "CSeq: $cseq ACK`r`n" +
                        "User-Agent: JarvisPS5Monitor/2.10`r`n"
                    )
                    Send-SipRawMessage -Stream $ssl -HeaderText $ackHdr

                    if ($cseq -ge 2) {
                        Write-Host "SIP authentication failed on second challenge ($($msg.StatusCode))."
                        $outcome = "error"
                        break
                    }

                    $chKey = if ($msg.StatusCode -eq 407) { "proxy-authenticate" } else { "www-authenticate" }
                    $authName = if ($msg.StatusCode -eq 407) { "Proxy-Authorization" } else { "Authorization" }
                    $challenge = $msg.Headers[$chKey]
                    if (-not $challenge) {
                        $outcome = "error"
                        break
                    }
                    $digestVal = New-SipDigestHeaderValue -Username $Caller -Password $Password -Method "INVITE" -Uri $targetUri -ChallengeHeader $challenge

                    $cseq++
                    $branch = "z9hG4bK" + ([Guid]::NewGuid().ToString("N")).Substring(0, 12)
                    $inv2 = (
                        "INVITE $targetUri SIP/2.0`r`n" +
                        "Via: SIP/2.0/TLS ${localIp}:${localPort};branch=${branch};rport`r`n" +
                        "Max-Forwards: 70`r`n" +
                        "From: ""$SafeDisplay"" <$fromUri>;tag=$fromTag`r`n" +
                        "To: <$targetUri>`r`n" +
                        "Call-ID: $callId`r`n" +
                        "CSeq: $cseq INVITE`r`n" +
                        "Contact: $contactHeader`r`n" +
                        "${authName}: $digestVal`r`n" +
                        "Allow: INVITE, ACK, CANCEL, BYE, OPTIONS`r`n" +
                        "Supported: outbound`r`n" +
                        "User-Agent: JarvisPS5Monitor/2.10`r`n" +
                        "Content-Type: application/sdp`r`n"
                    )
                    Send-SipRawMessage -Stream $ssl -HeaderText $inv2 -BodyText $sdpBody
                    $ringDeadline = [DateTime]::UtcNow.AddSeconds($RingSec)
                    continue
                }

                if ($msg.StatusCode -eq 403 -and (-not $didRegister) -and $attempt -eq 1) {
                    $ackHdr = (
                        "ACK $targetUri SIP/2.0`r`n" +
                        "Via: SIP/2.0/TLS ${localIp}:${localPort};branch=${branch};rport`r`n" +
                        "Max-Forwards: 70`r`n" +
                        "From: ""$SafeDisplay"" <$fromUri>;tag=$fromTag`r`n" +
                        "To: $toHdr`r`n" +
                        "Call-ID: $callId`r`n" +
                        "CSeq: $cseq ACK`r`n" +
                        "User-Agent: JarvisPS5Monitor/2.10`r`n"
                    )
                    Send-SipRawMessage -Stream $ssl -HeaderText $ackHdr
                    Write-Host "SIP 403 received; registering $Caller first before retrying INVITE..."
                    $didRegister = & $invokeRegister
                    $needRegisterRetry = $didRegister
                    break
                }

                if ($msg.StatusCode -eq 200) {
                    $remoteTarget = Get-SipAngleUri -HeaderVal $msg.Headers["contact"] -FallbackUri $targetUri
                    $routeLines = ""
                    if ($msg.Multi.ContainsKey("record-route")) {
                        $rrList = @($msg.Multi["record-route"])
                        [Array]::Reverse($rrList)
                        foreach ($rr in $rrList) { $routeLines += "Route: $rr`r`n" }
                    }
                    $ackBranch = "z9hG4bK" + ([Guid]::NewGuid().ToString("N")).Substring(0, 12)
                    $ackOk = (
                        "ACK $remoteTarget SIP/2.0`r`n" +
                        "Via: SIP/2.0/TLS ${localIp}:${localPort};branch=${ackBranch};rport`r`n" +
                        "Max-Forwards: 70`r`n" +
                        $routeLines +
                        "From: ""$SafeDisplay"" <$fromUri>;tag=$fromTag`r`n" +
                        "To: $toHdr`r`n" +
                        "Call-ID: $callId`r`n" +
                        "CSeq: $cseq ACK`r`n" +
                        "User-Agent: JarvisPS5Monitor/2.10`r`n"
                    )
                    Send-SipRawMessage -Stream $ssl -HeaderText $ackOk
                    Start-Sleep -Seconds 3

                    $byeSeq = $cseq + 1
                    $byeBranch = "z9hG4bK" + ([Guid]::NewGuid().ToString("N")).Substring(0, 12)
                    $byeHdr = (
                        "BYE $remoteTarget SIP/2.0`r`n" +
                        "Via: SIP/2.0/TLS ${localIp}:${localPort};branch=${byeBranch};rport`r`n" +
                        "Max-Forwards: 70`r`n" +
                        $routeLines +
                        "From: ""$SafeDisplay"" <$fromUri>;tag=$fromTag`r`n" +
                        "To: $toHdr`r`n" +
                        "Call-ID: $callId`r`n" +
                        "CSeq: $byeSeq BYE`r`n" +
                        "User-Agent: JarvisPS5Monitor/2.10`r`n"
                    )
                    Send-SipRawMessage -Stream $ssl -HeaderText $byeHdr
                    $null = Read-NextSipMessage -ReaderState $reader -TimeoutMs 2500
                    $outcome = "answered_or_declined"
                    break
                }

                if ($msg.StatusCode -ge 300) {
                    if ($msg.Headers.ContainsKey("warning")) { Write-Host "SIP Warning: $($msg.Headers['warning'])" }
                    if ($msg.Headers.ContainsKey("reason")) { Write-Host "SIP Reason: $($msg.Headers['reason'])" }
                    $ackErr = (
                        "ACK $targetUri SIP/2.0`r`n" +
                        "Via: SIP/2.0/TLS ${localIp}:${localPort};branch=${branch};rport`r`n" +
                        "Max-Forwards: 70`r`n" +
                        "From: ""$SafeDisplay"" <$fromUri>;tag=$fromTag`r`n" +
                        "To: $toHdr`r`n" +
                        "Call-ID: $callId`r`n" +
                        "CSeq: $cseq ACK`r`n" +
                        "User-Agent: JarvisPS5Monitor/2.10`r`n"
                    )
                    Send-SipRawMessage -Stream $ssl -HeaderText $ackErr
                    if ($msg.StatusCode -eq 486 -or $msg.StatusCode -eq 603) {
                        $outcome = "answered_or_declined"
                    } elseif ($msg.StatusCode -eq 480 -or $msg.StatusCode -eq 404) {
                        $outcome = if ($ringSeen) { "ring_unanswered" } else { "offline" }
                    } else {
                        $outcome = if ($ringSeen) { "ring_unanswered" } else { "error" }
                    }
                    break
                }
            }

            if ($needRegisterRetry) { continue }

            if ([DateTime]::UtcNow -ge $ringDeadline) {
                $cancelHdr = (
                    "CANCEL $targetUri SIP/2.0`r`n" +
                    "Via: SIP/2.0/TLS ${localIp}:${localPort};branch=${branch};rport`r`n" +
                    "Max-Forwards: 70`r`n" +
                    "From: ""$SafeDisplay"" <$fromUri>;tag=$fromTag`r`n" +
                    "To: <$targetUri>`r`n" +
                    "Call-ID: $callId`r`n" +
                    "CSeq: $cseq CANCEL`r`n" +
                    "User-Agent: JarvisPS5Monitor/2.10`r`n"
                )
                Send-SipRawMessage -Stream $ssl -HeaderText $cancelHdr
                for ($k = 0; $k -lt 3; $k++) {
                    $cm = Read-NextSipMessage -ReaderState $reader -TimeoutMs 2500
                    if ($null -eq $cm) { break }
                    Write-Host "SIP <- $($cm.StatusCode) $($cm.Reason)"
                    if ($cm.StatusCode -eq 487) {
                        $to487 = if ($cm.Headers.ContainsKey("to")) { $cm.Headers["to"] } else { "<$targetUri>" }
                        $ack487 = (
                            "ACK $targetUri SIP/2.0`r`n" +
                            "Via: SIP/2.0/TLS ${localIp}:${localPort};branch=${branch};rport`r`n" +
                            "Max-Forwards: 70`r`n" +
                            "From: ""$SafeDisplay"" <$fromUri>;tag=$fromTag`r`n" +
                            "To: $to487`r`n" +
                            "Call-ID: $callId`r`n" +
                            "CSeq: $cseq ACK`r`n" +
                            "User-Agent: JarvisPS5Monitor/2.10`r`n"
                        )
                        Send-SipRawMessage -Stream $ssl -HeaderText $ack487
                        break
                    }
                }
                $outcome = if ($ringSeen) { "ring_unanswered" } else { "offline" }
            }
            break
        }

        return $outcome
    } catch {
        Write-Host "SIP call error: $_"
        return "error"
    } finally {
        if ($ssl) { try { $ssl.Dispose() } catch {} }
        if ($tcp) { try { $tcp.Close() } catch {} }
    }
}

$cfg = Get-SipConfig
if (-not $cfg) {
    Write-Host "SIP config missing in .env; skipping direct username call."
    exit 1
}

$domain = $cfg["SIP_DOMAIN"]
$port = [int]$cfg["SIP_PORT"]
$caller = $cfg["SIP_CALLER_USER"]
$pass = $cfg["SIP_CALLER_PASS"]
$target = $cfg["SIP_TARGET_USER"]
$safeDisplay = Get-SanitizedDisplayName -Name $DisplayName

$attemptsTotal = [Math]::Max(1, $MaxAttempts)
$anyRing = $false
$lastOutcome = "error"

for ($attemptNum = 1; $attemptNum -le $attemptsTotal; $attemptNum++) {
    Write-Host "SIP call attempt $attemptNum/$attemptsTotal (caller_id='$safeDisplay')..."
    $outcome = Invoke-SingleSipCallAttempt -Domain $domain -Port $port -Caller $caller -Password $pass -Target $target -SafeDisplay $safeDisplay -RingSec $RingSeconds
    $lastOutcome = $outcome
    if ($outcome -eq "answered_or_declined") {
        Write-Host "SIP call reached user ($outcome); stopping redial."
        exit 0
    }
    if ($outcome -eq "ring_unanswered") {
        $anyRing = $true
    } elseif ($outcome -eq "error") {
        break
    }
    if ($attemptNum -lt $attemptsTotal -and $RetryDelaySeconds -gt 0) {
        Write-Host "Attempt $attemptNum/$attemptsTotal ($outcome); redialing in ${RetryDelaySeconds}s..."
        Start-Sleep -Seconds $RetryDelaySeconds
    }
}

if ($anyRing) { exit 0 }
if ($lastOutcome -eq "offline") { exit 2 }
exit 1
