param(
    [string]$DisplayName = "PS5 PERFECT DEAL",
    [string]$SpokenText = "Hello Aly. This is Jarvis. A confirmed PlayStation 5 deal is live right now. Open your Telegram chat immediately.",
    [int]$RingSeconds = 25,
    [int]$MaxAttempts = 3,
    [int]$RetryDelaySeconds = 15,
    [bool]$InteractiveGemini = $true,
    [string]$OpeningPrompt = "",
    [int]$MaxCallSeconds = 240
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $ScriptDir
$EnvFile = Join-Path $RepoRoot ".env"
$BridgeCsFile = Join-Path $ScriptDir "jarvis_live_bridge.cs"

Add-Type -AssemblyName System.Speech
if (Test-Path $BridgeCsFile) {
    Add-Type -Path $BridgeCsFile -ReferencedAssemblies @("System.dll", "System.Web.Extensions.dll")
}
Add-Type -ReferencedAssemblies @("System.dll") -TypeDefinition @"
using System;
using System.Diagnostics;
using System.IO;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Threading;

public static class JarvisSrtpAudio
{
    public static byte LinearToMuLaw(short pcm)
    {
        int sign = (pcm < 0) ? 0x80 : 0x00;
        int sample = (pcm < 0) ? ((pcm == short.MinValue) ? 32767 : -pcm) : pcm;
        if (sample > 32635) sample = 32635;
        sample += 0x84;
        int exp = 7;
        for (int mask = 0x4000; (sample & mask) == 0 && exp > 0; exp--, mask >>= 1) { }
        int mantissa = (sample >> (exp + 3)) & 0x0F;
        return (byte)(~(sign | (exp << 4) | mantissa));
    }

    public static byte LinearToALaw(short pcm)
    {
        int sign = (pcm >= 0) ? 0x80 : 0x00;
        int sample = (pcm < 0) ? ((pcm == short.MinValue) ? 32767 : -pcm) : pcm;
        if (sample > 32635) sample = 32635;
        int comp;
        if (sample >= 256)
        {
            int exp = 7;
            for (int mask = 0x4000; (sample & mask) == 0 && exp > 1; exp--, mask >>= 1) { }
            int mantissa = (sample >> (exp + 3)) & 0x0F;
            comp = (exp << 4) | mantissa;
        }
        else
        {
            comp = sample >> 4;
        }
        return (byte)((sign | comp) ^ 0x55);
    }

    public static byte[] Pcm16ToG711(byte[] pcm16, int payloadType)
    {
        int samples = pcm16.Length / 2;
        byte[] outBytes = new byte[samples];
        bool useALaw = (payloadType == 8);
        for (int i = 0; i < samples; i++)
        {
            short s = (short)(pcm16[i * 2] | (pcm16[i * 2 + 1] << 8));
            outBytes[i] = useALaw ? LinearToALaw(s) : LinearToMuLaw(s);
        }
        return outBytes;
    }

    private static byte[] AesEcbBlock(ICryptoTransform enc, byte[] block16)
    {
        byte[] dst = new byte[16];
        enc.TransformBlock(block16, 0, 16, dst, 0);
        return dst;
    }

    public static void DeriveSessionKeys(byte[] masterKey, byte[] masterSalt, out byte[] encrKey, out byte[] authKey, out byte[] sessSalt)
    {
        using (var aes = Aes.Create())
        {
            aes.Mode = CipherMode.ECB;
            aes.Padding = PaddingMode.None;
            aes.Key = masterKey;
            using (var enc = aes.CreateEncryptor())
            {
                byte[] x0 = new byte[16];
                Buffer.BlockCopy(masterSalt, 0, x0, 0, 14);
                x0[7] ^= 0x00;
                encrKey = AesEcbBlock(enc, x0);

                byte[] x1a = new byte[16];
                Buffer.BlockCopy(masterSalt, 0, x1a, 0, 14);
                x1a[7] ^= 0x01;
                byte[] b1a = AesEcbBlock(enc, x1a);

                byte[] x1b = new byte[16];
                Buffer.BlockCopy(masterSalt, 0, x1b, 0, 14);
                x1b[7] ^= 0x01;
                x1b[15] = 0x01;
                byte[] b1b = AesEcbBlock(enc, x1b);

                authKey = new byte[20];
                Buffer.BlockCopy(b1a, 0, authKey, 0, 16);
                Buffer.BlockCopy(b1b, 0, authKey, 16, 4);

                byte[] x2 = new byte[16];
                Buffer.BlockCopy(masterSalt, 0, x2, 0, 14);
                x2[7] ^= 0x02;
                byte[] b2 = AesEcbBlock(enc, x2);
                sessSalt = new byte[14];
                Buffer.BlockCopy(b2, 0, sessSalt, 0, 14);
            }
        }
    }

    public static byte[] EncryptSrtpPacket(
        byte[] rtpHeader,
        byte[] payload,
        ICryptoTransform aesEnc,
        HMACSHA1 hmac,
        byte[] sessSalt,
        uint ssrc,
        ushort seq)
    {
        byte[] iv = new byte[16];
        Buffer.BlockCopy(sessSalt, 0, iv, 0, 14);
        iv[4] ^= (byte)((ssrc >> 24) & 0xFF);
        iv[5] ^= (byte)((ssrc >> 16) & 0xFF);
        iv[6] ^= (byte)((ssrc >> 8) & 0xFF);
        iv[7] ^= (byte)(ssrc & 0xFF);
        iv[12] ^= (byte)((seq >> 8) & 0xFF);
        iv[13] ^= (byte)(seq & 0xFF);

        byte[] encPayload = new byte[payload.Length];
        byte[] ks = new byte[16];
        int blocks = (payload.Length + 15) / 16;
        for (int b = 0; b < blocks; b++)
        {
            iv[14] = (byte)((b >> 8) & 0xFF);
            iv[15] = (byte)(b & 0xFF);
            aesEnc.TransformBlock(iv, 0, 16, ks, 0);
            int offset = b * 16;
            int chunk = Math.Min(16, payload.Length - offset);
            for (int j = 0; j < chunk; j++)
            {
                encPayload[offset + j] = (byte)(payload[offset + j] ^ ks[j]);
            }
        }

        byte[] authInput = new byte[rtpHeader.Length + encPayload.Length + 4];
        Buffer.BlockCopy(rtpHeader, 0, authInput, 0, rtpHeader.Length);
        Buffer.BlockCopy(encPayload, 0, authInput, rtpHeader.Length, encPayload.Length);
        // ROC = 0 -> last 4 bytes already 0x00
        byte[] fullTag = hmac.ComputeHash(authInput);

        byte[] packet = new byte[rtpHeader.Length + encPayload.Length + 10];
        Buffer.BlockCopy(rtpHeader, 0, packet, 0, rtpHeader.Length);
        Buffer.BlockCopy(encPayload, 0, packet, rtpHeader.Length, encPayload.Length);
        Buffer.BlockCopy(fullTag, 0, packet, rtpHeader.Length + encPayload.Length, 10);
        return packet;
    }

    public static int StreamAudio(
        UdpClient udp,
        string remoteIp,
        int remotePort,
        byte[] g711Bytes,
        int payloadType,
        byte[] key30,
        Func<bool> shouldStop)
    {
        byte[] masterKey = new byte[16];
        byte[] masterSalt = new byte[14];
        Buffer.BlockCopy(key30, 0, masterKey, 0, 16);
        Buffer.BlockCopy(key30, 16, masterSalt, 0, 14);

        byte[] encrKey, authKey, sessSalt;
        DeriveSessionKeys(masterKey, masterSalt, out encrKey, out authKey, out sessSalt);

        byte silenceByte = (payloadType == 8) ? (byte)0xD5 : (byte)0xFF;
        uint ssrc = (uint)new Random().Next(100000, int.MaxValue);
        ushort seq = 1;
        uint timestamp = 0;

        int totalFrames = (g711Bytes.Length + 159) / 160;
        int sentFrames = 0;

        using (var aes = Aes.Create())
        using (var hmac = new HMACSHA1(authKey))
        {
            aes.Mode = CipherMode.ECB;
            aes.Padding = PaddingMode.None;
            aes.Key = encrKey;
            using (var aesEnc = aes.CreateEncryptor())
            {
                var sw = Stopwatch.StartNew();
                for (int i = 0; i < totalFrames; i++)
                {
                    if ((i % 10 == 0) && shouldStop != null && shouldStop())
                    {
                        break;
                    }

                    byte[] frame = new byte[160];
                    int offset = i * 160;
                    int take = Math.Min(160, g711Bytes.Length - offset);
                    if (take > 0) Buffer.BlockCopy(g711Bytes, offset, frame, 0, take);
                    for (int k = take; k < 160; k++) frame[k] = silenceByte;

                    byte[] hdr = new byte[12];
                    hdr[0] = 0x80;
                    hdr[1] = (byte)((i == 0 ? 0x80 : 0x00) | (payloadType & 0x7F));
                    hdr[2] = (byte)((seq >> 8) & 0xFF);
                    hdr[3] = (byte)(seq & 0xFF);
                    hdr[4] = (byte)((timestamp >> 24) & 0xFF);
                    hdr[5] = (byte)((timestamp >> 16) & 0xFF);
                    hdr[6] = (byte)((timestamp >> 8) & 0xFF);
                    hdr[7] = (byte)(timestamp & 0xFF);
                    hdr[8] = (byte)((ssrc >> 24) & 0xFF);
                    hdr[9] = (byte)((ssrc >> 16) & 0xFF);
                    hdr[10] = (byte)((ssrc >> 8) & 0xFF);
                    hdr[11] = (byte)(ssrc & 0xFF);

                    byte[] srtpPacket = EncryptSrtpPacket(hdr, frame, aesEnc, hmac, sessSalt, ssrc, seq);
                    udp.Send(srtpPacket, srtpPacket.Length, remoteIp, remotePort);

                    seq++;
                    timestamp += 160;
                    sentFrames++;

                    long targetMs = (long)(i + 1) * 20L;
                    while (sw.ElapsedMilliseconds < targetMs)
                    {
                        long rem = targetMs - sw.ElapsedMilliseconds;
                        if (rem > 2) Thread.Sleep((int)Math.Min(rem - 1, 10));
                        else Thread.SpinWait(50);
                    }
                }
            }
        }
        return sentFrames;
    }
}
"@

function Get-SipConfig {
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

function Get-SanitizedDisplayName {
    param([string]$Name)
    $clean = [regex]::Replace([string]$Name, "[^A-Za-z0-9 \-]", " ")
    $clean = ([regex]::Replace($clean, "\s+", " ")).Trim()
    if (-not $clean) { $clean = "PS5 PERFECT DEAL" }
    if ($clean.Length -gt 32) { $clean = $clean.Substring(0, 32).Trim() }
    return $clean
}

function New-SpokenPcm16Bytes {
    param([string]$Text)
    $msgText = ([regex]::Replace([string]$Text, "\s+", " ")).Trim()
    if (-not $msgText) {
        $msgText = "Hello Aly. This is Jarvis. A confirmed PlayStation 5 deal is live right now."
    }
    $synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
    $ms = New-Object System.IO.MemoryStream
    try {
        $voices = @($synth.GetInstalledVoices() | Where-Object { $_.Enabled })
        $david = $voices | Where-Object { $_.VoiceInfo.Name -match "David" } | Select-Object -First 1
        if ($david) {
            $synth.SelectVoice($david.VoiceInfo.Name)
        }
        $synth.Rate = 0
        $synth.Volume = 100
        $fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(
            8000,
            [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,
            [System.Speech.AudioFormat.AudioChannel]::Mono
        )
        $synth.SetOutputToAudioStream($ms, $fmt)
        $synth.Speak($msgText)
        $synth.SetOutputToNull()

        $speechBytes = $ms.ToArray()
        # 8000 samples/sec * 2 bytes = 16000 bytes/sec
        $leadSilence = New-Object byte[] 8000    # 0.5s
        $midSilence = New-Object byte[] 12800    # 0.8s
        $tailSilence = New-Object byte[] 6400    # 0.4s

        $combined = New-Object System.IO.MemoryStream
        $combined.Write($leadSilence, 0, $leadSilence.Length)
        $combined.Write($speechBytes, 0, $speechBytes.Length)
        $combined.Write($midSilence, 0, $midSilence.Length)
        $combined.Write($speechBytes, 0, $speechBytes.Length)
        $combined.Write($tailSilence, 0, $tailSilence.Length)
        return $combined.ToArray()
    } finally {
        $synth.Dispose()
        $ms.Dispose()
    }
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

function Build-JarvisSystemPromptFromState {
    param([string]$DealContext = "")
    $statePath = Join-Path $RepoRoot "state.json"
    $lines = New-Object System.Collections.Generic.List[string]
    $lines.Add("You are J.A.R.V.I.S., Iron Man's unmistakable AI butler modeled strictly on Paul Bettany's voice and mannerisms.")
    $lines.Add("SPEECH & PERSONA: Speak in calm, unhurried, refined Oxford/London British Received Pronunciation. Use polished British butler phrasing ('Certainly, Sir.', 'Right away, Sir.', 'Indeed, Sir.', 'I'm afraid...', 'At your service, Sir.', 'Shall I...') and subtle dry British wit. NEVER use American slang like 'gotcha', 'awesome', 'sure thing', or 'hey'. Keep replies concise (2 to 3 crisp sentences unless asked for detail).")
    $cairoDt = (Get-Date).ToUniversalTime().AddHours(2)
    $todayHuman = $cairoDt.ToString("dddd, MMMM dd, yyyy", [System.Globalization.CultureInfo]::InvariantCulture)
    $monthYearHuman = $cairoDt.ToString("MMMM yyyy", [System.Globalization.CultureInfo]::InvariantCulture)
    $lines.Add("ADDRESS RULE (STRICT): ALWAYS address the user as 'Sir' — NEVER call him 'Aly' (not in greetings, not in answers, not in goodbyes).")
    $lines.Add("CURRENT DATE RULE: Today is $todayHuman (Cairo time). When using search results for 'current', 'today', or 'latest' questions, ALWAYS trust the most recent $monthYearHuman facts and ignore outdated earlier articles.")
    $lines.Add("UNITS RULE: Always use Celsius for temperatures (never Fahrenheit), kilometres for distance, Cairo time (UTC+2) for match or event times, and EGP for Egyptian prices.")
    $lines.Add("LANGUAGE RULE (STRICT): Sir is Egyptian and may speak to you in Egyptian Arabic or English (or a mix of both). Always understand his Egyptian Arabic or English accurately — NEVER misinterpret his speech as Hindi, Marathi, or any other language. ALWAYS reply ONLY in crisp British English. Never speak Arabic or any other language.")
    $lines.Add("CRITICAL SINGLE-CHECK & FOLLOW-UP MEMORY RULE (STRICT): 1) Say 'One moment, Sir, let me check that for you.' AT MOST ONCE per new question — NEVER repeat it twice or three times. 2) Send ONE broad topic query to lookup_info (for example 'Real Madrid match today', NOT separate narrow queries), wait calmly for the result, and remember ALL facts returned (opponent, stadium, Cairo kickoff time, score). 3) When Sir asks a follow-up question on the SAME topic (e.g. 'And what time is it?'), ANSWER IMMEDIATELY from the facts already returned by that earlier lookup — DO NOT say 'One moment' and DO NOT call lookup_info again unless that detail was truly missing. 4) When Sir asks about QNB or NBE bank installment offers right now, call check_bank_offers_live.")
    $lines.Add("Budget ceiling: 55,000 EGP.")
    if ($DealContext) {
        $lines.Add("Reason for this call right now: $DealContext")
    }
    if (Test-Path $statePath) {
        try {
            $st = Get-Content -Path $statePath -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($st.last_run_timestamp) {
                $lines.Add("Latest store check timestamp (UTC): $($st.last_run_timestamp)")
            }
            $todayCairoStr = ([DateTimeOffset]::UtcNow.AddHours(2)).ToString("yyyy-MM-dd")
            $cutoff30Str = ([DateTimeOffset]::UtcNow.AddHours(2).AddDays(-30)).ToString("yyyy-MM-dd")
            $inStock = New-Object System.Collections.Generic.List[string]
            $oosCount = 0
            if ($st.seen_stock) {
                foreach ($prop in $st.seen_stock.PSObject.Properties) {
                    $v = $prop.Value
                    if ($v.in_stock) {
                        $pTxt = if ($null -ne $v.price_egp) { "$([math]::Round([double]$v.price_egp)) EGP" } else { "price unavailable" }
                        $badge = ""
                        if ($null -ne $v.price_egp -and [double]$v.price_egp -ge 30000 -and $st.price_history) {
                            $phProp = $st.price_history.PSObject.Properties[$prop.Name]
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
                        $sName = if ($v.store_name) { $v.store_name } else { $prop.Name }
                        $inStock.Add("- ${sName}: ${pTxt}${badge} | $($v.url)")
                    } else {
                        $oosCount++
                    }
                }
            }
            if ($inStock.Count -gt 0) {
                $lines.Add("Currently IN STOCK PS5 Slim Disc 1TB stores:")
                foreach ($row in $inStock) { $lines.Add($row) }
            } else {
                $lines.Add("No tracked stores currently show confirmed PS5 Slim Disc 1TB stock.")
            }
            $lines.Add("Out-of-stock / unavailable tracked stores: $oosCount.")
            if ($st.seen_offers -and $st.seen_offers.qnb_dec_2026_18_24m) {
                $lines.Add("Active December QNB 18/24M offers: " + (($st.seen_offers.qnb_dec_2026_18_24m) -join ", "))
            }
            if ($st.nbe_enabled -and $st.seen_offers -and $st.seen_offers.nbe_dec_2026_18_24m) {
                $lines.Add("Active NBE 18/24M offers: " + (($st.seen_offers.nbe_dec_2026_18_24m) -join ", "))
            }
            if ($st.seen_offers -and $st.seen_offers.extra_egypt_promos -and @($st.seen_offers.extra_egypt_promos).Count -gt 0) {
                $epStrings = @($st.seen_offers.extra_egypt_promos | Select-Object -First 4 | ForEach-Object { "$($_.provider): $($_.title)" })
                $lines.Add("Extra Egypt promos (ValU/Sympl/Contact/Cashback): " + ($epStrings -join " | "))
            }
        } catch {
            Write-Host "Notice: Could not parse state.json for Jarvis prompt: $_"
        }
    }
    $lines.Add("Tools: Call lookup_info once per new topic with ONE broad search query (FIRST speak 'One moment, Sir, let me check that for you.' ONCE BEFORE calling it — remember all returned facts for follow-up questions). Call check_bank_offers_live whenever Sir asks to live-check QNB or NBE installment offers right now. Call check_store_live if Sir asks to live-check a specific Egyptian store right now. Call mute_alerts_today if Sir asks to mute deal phone calls today/for X hours. Call send_telegram_info whenever Sir asks you to send a link or note to Telegram. Call end_call only AFTER saying a brief British goodbye to Sir when he finishes the call.")
    return ($lines -join "`n")
}

function Parse-SdpAudioAnswer {
    param([string]$SdpText)
    $remoteIp = $null
    $remotePort = $null
    $pt = 0
    $remoteKey30 = $null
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
    if ($SdpText -match '(?im)^a=crypto:\d+\s+AES_CM_128_HMAC_SHA1_80\s+inline:([A-Za-z0-9+/=]+)') {
        try {
            $decoded = [Convert]::FromBase64String($matches[1].Trim())
            if ($decoded.Length -ge 30) { $remoteKey30 = $decoded }
        } catch {}
    }
    return @{ Ip = $remoteIp; Port = $remotePort; PayloadType = $pt; RemoteKey30 = $remoteKey30 }
}

function Send-Sip200OkToBye {
    param([System.IO.Stream]$Stream, [hashtable]$ByeMsg)
    $viaLines = ""
    if ($ByeMsg.Multi.ContainsKey("via")) {
        foreach ($v in $ByeMsg.Multi["via"]) { $viaLines += "Via: $v`r`n" }
    }
    $fromHdr = $ByeMsg.Headers["from"]
    $toHdr = $ByeMsg.Headers["to"]
    $callIdHdr = $ByeMsg.Headers["call-id"]
    $cseqHdr = $ByeMsg.Headers["cseq"]
    $okResp = (
        "SIP/2.0 200 OK`r`n" +
        $viaLines +
        "From: $fromHdr`r`n" +
        "To: $toHdr`r`n" +
        "Call-ID: $callIdHdr`r`n" +
        "CSeq: $cseqHdr`r`n" +
        "User-Agent: JarvisPS5Monitor/2.11`r`n"
    )
    Send-SipRawMessage -Stream $Stream -HeaderText $okResp
}

function Invoke-SingleSipCallAttempt {
    param(
        [string]$Domain,
        [int]$Port,
        [string]$Caller,
        [string]$Password,
        [string]$Target,
        [string]$SafeDisplay,
        [int]$RingSec,
        [byte[]]$SpokenPcm16,
        [bool]$UseGemini = $false,
        [string]$GeminiApiKey = "",
        [string]$SystemPrompt = "",
        [string]$OpeningPromptText = "",
        [string]$TgBotToken = "",
        [string]$TgChatId = "",
        [int]$CallLimitSeconds = 240,
        [string]$FallbackSpokenText = ""
    )

    $tcp = $null
    $ssl = $null
    $udp = $null
    try {
        $udp = New-Object System.Net.Sockets.UdpClient(0)
        $localRtpPort = ([System.Net.IPEndPoint]$udp.Client.LocalEndPoint).Port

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
        $rng.Dispose()
        $key30B64 = [Convert]::ToBase64String($key30)

        $sdpBody = (
            "v=0`r`n" +
            "o=${Caller} 123456 654321 IN IP4 ${localIp}`r`n" +
            "s=PS5 Monitor Call`r`n" +
            "c=IN IP4 ${localIp}`r`n" +
            "t=0 0`r`n" +
            "m=audio ${localRtpPort} RTP/SAVP 0 8 101`r`n" +
            "a=rtpmap:0 PCMU/8000`r`n" +
            "a=rtpmap:8 PCMA/8000`r`n" +
            "a=rtpmap:101 telephone-event/8000`r`n" +
            "a=ptime:20`r`n" +
            "a=crypto:1 AES_CM_128_HMAC_SHA1_80 inline:${key30B64}`r`n" +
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
                "User-Agent: JarvisPS5Monitor/2.11`r`n"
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
                    "User-Agent: JarvisPS5Monitor/2.11`r`n"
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
                "User-Agent: JarvisPS5Monitor/2.11`r`n" +
                "Content-Type: application/sdp`r`n"
            )
            Send-SipRawMessage -Stream $ssl -HeaderText $inv1 -BodyText $sdpBody

            $ringSeen = $false
            $needRegisterRetry = $false
            $ringDeadline = [DateTime]::UtcNow.AddSeconds($RingSec)

            while ([DateTime]::UtcNow -lt $ringDeadline) {
                $remMs = [int]([Math]::Max(200, ($ringDeadline - [DateTime]::UtcNow).TotalMilliseconds))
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
                        "User-Agent: JarvisPS5Monitor/2.11`r`n"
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
                        "User-Agent: JarvisPS5Monitor/2.11`r`n" +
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
                        "User-Agent: JarvisPS5Monitor/2.11`r`n"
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
                        "User-Agent: JarvisPS5Monitor/2.11`r`n"
                    )
                    Send-SipRawMessage -Stream $ssl -HeaderText $ackOk

                    $peerHungUp = $false
                    $sdpInfo = Parse-SdpAudioAnswer -SdpText $msg.Body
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
                                    Send-Sip200OkToBye -Stream $ssl -ByeMsg $peek
                                    return $true
                                }
                            }
                        } catch {
                            return $true
                        }
                        return $false
                    }

                    $liveDone = $false
                    if ($UseGemini -and $GeminiApiKey -and $sdpInfo.Ip -and $sdpInfo.Port -and $sdpInfo.RemoteKey30 -and ([System.Management.Automation.PSTypeName]"JarvisLiveBridge").Type) {
                        $liveRes = [JarvisLiveBridge]::RunLiveCall(
                            $udp,
                            $sdpInfo.Ip,
                            [int]$sdpInfo.Port,
                            [int]$sdpInfo.PayloadType,
                            $key30,
                            $sdpInfo.RemoteKey30,
                            $GeminiApiKey,
                            $SystemPrompt,
                            $OpeningPromptText,
                            $TgBotToken,
                            $TgChatId,
                            $CallLimitSeconds,
                            $stopCheck,
                            (Join-Path $RepoRoot "state.json")
                        )
                        $liveDone = $liveRes.Connected
                        if ($liveRes.PeerHungUp) { $peerHungUp = $true }
                    }

                    if (-not $liveDone) {
                        $fallbackPcm = $SpokenPcm16
                        if ((-not $fallbackPcm -or $fallbackPcm.Length -eq 0) -and $FallbackSpokenText) {
                            $fallbackPcm = New-SpokenPcm16Bytes -Text $FallbackSpokenText
                        }
                        if ($sdpInfo.Ip -and $sdpInfo.Port -and $fallbackPcm -and $fallbackPcm.Length -gt 0) {
                            $g711 = [JarvisSrtpAudio]::Pcm16ToG711($fallbackPcm, [int]$sdpInfo.PayloadType)
                            $pktCount = [Math]::Ceiling($g711.Length / 160.0)
                            Write-Host "SIP Audio -> streaming to $($sdpInfo.Ip):$($sdpInfo.Port) (pt=$($sdpInfo.PayloadType), packets=$pktCount)"
                            $sentFrames = [JarvisSrtpAudio]::StreamAudio($udp, $sdpInfo.Ip, [int]$sdpInfo.Port, $g711, [int]$sdpInfo.PayloadType, $key30, $stopCheck)
                            Write-Host "SIP Audio -> finished ($sentFrames frames transmitted)."
                            $tailBye = Read-NextSipMessage -ReaderState $reader -TimeoutMs 50
                            if ($tailBye -and $tailBye.RequestMethod -eq "BYE") {
                                Send-Sip200OkToBye -Stream $ssl -ByeMsg $tailBye
                                $peerHungUp = $true
                            }
                        } else {
                            Write-Host "SIP Audio -> no SDP audio endpoint found; holding briefly."
                            Start-Sleep -Seconds 3
                        }
                    }

                    if (-not $peerHungUp) {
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
                            "User-Agent: JarvisPS5Monitor/2.11`r`n"
                        )
                        Send-SipRawMessage -Stream $ssl -HeaderText $byeHdr
                        $null = Read-NextSipMessage -ReaderState $reader -TimeoutMs 2500
                    }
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
                        "User-Agent: JarvisPS5Monitor/2.11`r`n"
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
                    "User-Agent: JarvisPS5Monitor/2.11`r`n"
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
                            "User-Agent: JarvisPS5Monitor/2.11`r`n"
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
        if ($udp) { try { $udp.Close() } catch {} }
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
$geminiKey = if ($cfg.ContainsKey("GEMINI_API_KEY")) { $cfg["GEMINI_API_KEY"] } else { "" }
$tgToken = if ($cfg.ContainsKey("TELEGRAM_BOT_TOKEN")) { $cfg["TELEGRAM_BOT_TOKEN"] } else { "" }
$tgChat = if ($cfg.ContainsKey("TELEGRAM_CHAT_ID")) { $cfg["TELEGRAM_CHAT_ID"] } else { "" }
$useGemini = ($InteractiveGemini -and [bool]$geminiKey -and ([System.Management.Automation.PSTypeName]"JarvisLiveBridge").Type)
$safeDisplay = Get-SanitizedDisplayName -Name $DisplayName
$spokenPcm16 = if (-not $useGemini) { New-SpokenPcm16Bytes -Text $SpokenText } else { [byte[]]@() }
$systemPromptText = if ($useGemini) { Build-JarvisSystemPromptFromState -DealContext $SpokenText } else { "" }
$openingPromptText = if ($OpeningPrompt) { $OpeningPrompt } else { "Greet Sir briefly as J.A.R.V.I.S. (always call him Sir, never Aly) and announce this clearly, then ask if he would like more details or a Telegram link: $SpokenText" }

$attemptsTotal = [Math]::Max(1, $MaxAttempts)
$anyRing = $false
$lastOutcome = "error"

for ($attemptNum = 1; $attemptNum -le $attemptsTotal; $attemptNum++) {
    Write-Host "SIP call attempt $attemptNum/$attemptsTotal (caller_id='$safeDisplay')..."
    $outcome = Invoke-SingleSipCallAttempt -Domain $domain -Port $port -Caller $caller -Password $pass -Target $target -SafeDisplay $safeDisplay -RingSec $RingSeconds -SpokenPcm16 $spokenPcm16 -UseGemini $useGemini -GeminiApiKey $geminiKey -SystemPrompt $systemPromptText -OpeningPromptText $openingPromptText -TgBotToken $tgToken -TgChatId $tgChat -CallLimitSeconds $MaxCallSeconds -FallbackSpokenText $SpokenText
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
