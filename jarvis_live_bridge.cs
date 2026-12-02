using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Net.WebSockets;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

public class JarvisLiveResult
{
    public bool Connected { get; set; }
    public int RxPackets { get; set; }
    public int TxFrames { get; set; }
    public bool PeerHungUp { get; set; }
    public string Error { get; set; }
}

public static class JarvisLiveBridge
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

    public static short MuLawToLinear(byte b)
    {
        int u = (~b) & 0xFF;
        int sign = u & 0x80;
        int exp = (u >> 4) & 0x07;
        int mantissa = u & 0x0F;
        int t = (((mantissa << 3) + 0x84) << exp) - 0x84;
        return (short)(sign != 0 ? -t : t);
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

    public static short ALawToLinear(byte b)
    {
        int a = b ^ 0x55;
        int sign = a & 0x80;
        int exp = (a & 0x70) >> 4;
        int mantissa = a & 0x0F;
        int t = (mantissa << 4) + ((exp == 0) ? 8 : 0x108);
        if (exp > 1) t <<= (exp - 1);
        return (short)(sign != 0 ? t : -t);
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

    public static byte[] G711ToPcm16(byte[] g711, int payloadType)
    {
        byte[] pcm = new byte[g711.Length * 2];
        bool useALaw = (payloadType == 8);
        for (int i = 0; i < g711.Length; i++)
        {
            short s = useALaw ? ALawToLinear(g711[i]) : MuLawToLinear(g711[i]);
            pcm[i * 2] = (byte)(s & 0xFF);
            pcm[i * 2 + 1] = (byte)((s >> 8) & 0xFF);
        }
        return pcm;
    }

    public static byte[] Upsample8kTo16k(byte[] pcm8)
    {
        int n = pcm8.Length / 2;
        if (n == 0) return new byte[0];
        byte[] outBytes = new byte[n * 4];
        for (int i = 0; i < n; i++)
        {
            short s0 = (short)(pcm8[i * 2] | (pcm8[i * 2 + 1] << 8));
            short s1 = (i + 1 < n) ? (short)(pcm8[(i + 1) * 2] | (pcm8[(i + 1) * 2 + 1] << 8)) : s0;
            short mid = (short)(((int)s0 + (int)s1) / 2);
            outBytes[i * 4] = (byte)(s0 & 0xFF);
            outBytes[i * 4 + 1] = (byte)((s0 >> 8) & 0xFF);
            outBytes[i * 4 + 2] = (byte)(mid & 0xFF);
            outBytes[i * 4 + 3] = (byte)((mid >> 8) & 0xFF);
        }
        return outBytes;
    }

    public static byte[] Downsample24kTo8k(byte[] pcm24, byte[] carry, out byte[] nextCarry)
    {
        int cLen = (carry != null) ? carry.Length : 0;
        byte[] buf = new byte[cLen + pcm24.Length];
        if (cLen > 0) Buffer.BlockCopy(carry, 0, buf, 0, cLen);
        if (pcm24.Length > 0) Buffer.BlockCopy(pcm24, 0, buf, cLen, pcm24.Length);

        int groups = buf.Length / 6;
        int used = groups * 6;
        int rem = buf.Length - used;
        nextCarry = new byte[rem];
        if (rem > 0) Buffer.BlockCopy(buf, used, nextCarry, 0, rem);
        if (groups == 0) return new byte[0];

        byte[] outBytes = new byte[groups * 2];
        for (int i = 0; i < groups; i++)
        {
            int o = i * 6;
            short s0 = (short)(buf[o] | (buf[o + 1] << 8));
            short s1 = (short)(buf[o + 2] | (buf[o + 3] << 8));
            short s2 = (short)(buf[o + 4] | (buf[o + 5] << 8));
            short avg = (short)(((int)s0 + (int)s1 + (int)s2) / 3);
            outBytes[i * 2] = (byte)(avg & 0xFF);
            outBytes[i * 2 + 1] = (byte)((avg >> 8) & 0xFF);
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

    private static byte[] ApplyAesCm(byte[] payload, int offsetIn, int lengthIn, ICryptoTransform aesEnc, byte[] sessSalt, uint ssrc, ushort seq, uint roc)
    {
        byte[] iv = new byte[16];
        Buffer.BlockCopy(sessSalt, 0, iv, 0, 14);
        iv[4] ^= (byte)((ssrc >> 24) & 0xFF);
        iv[5] ^= (byte)((ssrc >> 16) & 0xFF);
        iv[6] ^= (byte)((ssrc >> 8) & 0xFF);
        iv[7] ^= (byte)(ssrc & 0xFF);
        iv[8] ^= (byte)((roc >> 24) & 0xFF);
        iv[9] ^= (byte)((roc >> 16) & 0xFF);
        iv[10] ^= (byte)((roc >> 8) & 0xFF);
        iv[11] ^= (byte)(roc & 0xFF);
        iv[12] ^= (byte)((seq >> 8) & 0xFF);
        iv[13] ^= (byte)(seq & 0xFF);

        byte[] output = new byte[lengthIn];
        byte[] ks = new byte[16];
        int blocks = (lengthIn + 15) / 16;
        for (int b = 0; b < blocks; b++)
        {
            iv[14] = (byte)((b >> 8) & 0xFF);
            iv[15] = (byte)(b & 0xFF);
            aesEnc.TransformBlock(iv, 0, 16, ks, 0);
            int off = b * 16;
            int chunk = Math.Min(16, lengthIn - off);
            for (int j = 0; j < chunk; j++)
            {
                output[off + j] = (byte)(payload[offsetIn + off + j] ^ ks[j]);
            }
        }
        return output;
    }

    public static byte[] EncryptSrtpPacket(
        byte[] rtpHeader,
        byte[] payload,
        ICryptoTransform aesEnc,
        HMACSHA1 hmac,
        byte[] sessSalt,
        uint ssrc,
        ushort seq,
        uint roc)
    {
        byte[] encPayload = ApplyAesCm(payload, 0, payload.Length, aesEnc, sessSalt, ssrc, seq, roc);
        byte[] authInput = new byte[rtpHeader.Length + encPayload.Length + 4];
        Buffer.BlockCopy(rtpHeader, 0, authInput, 0, rtpHeader.Length);
        Buffer.BlockCopy(encPayload, 0, authInput, rtpHeader.Length, encPayload.Length);
        int rPos = rtpHeader.Length + encPayload.Length;
        authInput[rPos] = (byte)((roc >> 24) & 0xFF);
        authInput[rPos + 1] = (byte)((roc >> 16) & 0xFF);
        authInput[rPos + 2] = (byte)((roc >> 8) & 0xFF);
        authInput[rPos + 3] = (byte)(roc & 0xFF);
        byte[] fullTag = hmac.ComputeHash(authInput);

        byte[] packet = new byte[rtpHeader.Length + encPayload.Length + 10];
        Buffer.BlockCopy(rtpHeader, 0, packet, 0, rtpHeader.Length);
        Buffer.BlockCopy(encPayload, 0, packet, rtpHeader.Length, encPayload.Length);
        Buffer.BlockCopy(fullTag, 0, packet, rtpHeader.Length + encPayload.Length, 10);
        return packet;
    }

    public static bool DecryptSrtpPacket(
        byte[] pkt,
        ICryptoTransform aesEnc,
        HMACSHA1 hmac,
        byte[] sessSalt,
        uint roc,
        out int pt,
        out ushort seq,
        out byte[] plainPayload)
    {
        pt = 0;
        seq = 0;
        plainPayload = null;
        if (pkt == null || pkt.Length < 22 || (pkt[0] >> 6) != 2) return false;

        pt = pkt[1] & 0x7F;
        if (pkt[1] >= 200 && pkt[1] <= 204) return false;
        if (pt != 0 && pt != 8) return false;

        int cc = pkt[0] & 0x0F;
        int hdrLen = 12 + 4 * cc;
        if (pkt.Length < hdrLen + 10) return false;
        if ((pkt[0] & 0x10) != 0)
        {
            if (pkt.Length < hdrLen + 4 + 10) return false;
            int extWords = (pkt[hdrLen + 2] << 8) | pkt[hdrLen + 3];
            hdrLen += 4 + 4 * extWords;
        }
        if (hdrLen > pkt.Length - 10) return false;

        int authLen = pkt.Length - 10;
        byte[] authInput = new byte[authLen + 4];
        Buffer.BlockCopy(pkt, 0, authInput, 0, authLen);
        authInput[authLen] = (byte)((roc >> 24) & 0xFF);
        authInput[authLen + 1] = (byte)((roc >> 16) & 0xFF);
        authInput[authLen + 2] = (byte)((roc >> 8) & 0xFF);
        authInput[authLen + 3] = (byte)(roc & 0xFF);
        byte[] fullTag = hmac.ComputeHash(authInput);
        int diff = 0;
        for (int i = 0; i < 10; i++) diff |= (fullTag[i] ^ pkt[authLen + i]);
        if (diff != 0) return false;

        seq = (ushort)((pkt[2] << 8) | pkt[3]);
        uint ssrc = (uint)((pkt[8] << 24) | (pkt[9] << 16) | (pkt[10] << 8) | pkt[11]);
        int encLen = authLen - hdrLen;
        plainPayload = ApplyAesCm(pkt, hdrLen, encLen, aesEnc, sessSalt, ssrc, seq, roc);
        return true;
    }

    private static string EscapeHtml(string s)
    {
        if (string.IsNullOrEmpty(s)) return "";
        return s.Replace("&", "&amp;").Replace("<", "&lt;").Replace(">", "&gt;").Replace("\"", "&quot;");
    }

    private static string HttpGetText(string url, int timeoutMs)
    {
        try
        {
            ServicePointManager.SecurityProtocol |= SecurityProtocolType.Tls12;
            var req = (HttpWebRequest)WebRequest.Create(url);
            req.Method = "GET";
            req.UserAgent = "JarvisAssistant/1.0";
            req.Timeout = timeoutMs;
            req.ReadWriteTimeout = timeoutMs;
            using (var resp = (HttpWebResponse)req.GetResponse())
            using (var sr = new StreamReader(resp.GetResponseStream(), Encoding.UTF8))
            {
                return sr.ReadToEnd();
            }
        }
        catch
        {
            return null;
        }
    }

    public static string LookupWebInfo(string query)
    {
        string cleanQ = Regex.Replace(query ?? "", @"\s+", " ").Trim();
        if (string.IsNullOrEmpty(cleanQ)) return "No search query was provided.";
        string qLow = cleanQ.ToLowerInvariant();
        var findings = new List<string>();
        var jss = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };

        if (Regex.IsMatch(qLow, @"\b(weather|temperature|forecast|rain|hot|cold|climate)\b"))
        {
            string city = "Cairo";
            var cm = Regex.Match(cleanQ, @"\bin\s+([A-Za-z][A-Za-z\s\-]{1,30})");
            if (cm.Success)
            {
                city = Regex.Split(cm.Groups[1].Value.Trim(), @"\b(today|tomorrow|now|tonight|and|or|what|vs)\b", RegexOptions.IgnoreCase)[0].Trim();
                if (string.IsNullOrEmpty(city)) city = "Cairo";
            }
            string wt = HttpGetText("https://wttr.in/" + Uri.EscapeDataString(city) + "?format=3&m", 6000);
            if (!string.IsNullOrEmpty(wt)) findings.Add("Weather: " + wt.Trim());
        }

        if (Regex.IsMatch(qLow, @"\b(exchange rate|currency|usd|dollar|euro|eur|gbp|pound|sar|egp|rate|convert)\b"))
        {
            var bases = new List<string> { "USD" };
            if (qLow.Contains("euro") || qLow.Contains("eur")) bases.Add("EUR");
            foreach (string b in bases)
            {
                string fxRaw = HttpGetText("https://open.er-api.com/v6/latest/" + b, 6000);
                if (!string.IsNullOrEmpty(fxRaw))
                {
                    try
                    {
                        var fxObj = jss.Deserialize<Dictionary<string, object>>(fxRaw);
                        if (fxObj != null && fxObj.ContainsKey("rates"))
                        {
                            var rates = fxObj["rates"] as Dictionary<string, object>;
                            if (rates != null && rates.ContainsKey("EGP"))
                            {
                                double egp = Convert.ToDouble(rates["EGP"]);
                                findings.Add("Exchange rate: 1 " + b + " = " + egp.ToString("F2") + " EGP");
                            }
                        }
                    }
                    catch { }
                }
            }
        }

        string ddgRaw = HttpGetText("https://api.duckduckgo.com/?q=" + Uri.EscapeDataString(cleanQ) + "&format=json&no_html=1&skip_disambig=1", 6000);
        if (!string.IsNullOrEmpty(ddgRaw))
        {
            try
            {
                var ddg = jss.Deserialize<Dictionary<string, object>>(ddgRaw);
                if (ddg != null)
                {
                    string ans = ddg.ContainsKey("Answer") && ddg["Answer"] != null ? ddg["Answer"].ToString().Trim() : "";
                    if (string.IsNullOrEmpty(ans) && ddg.ContainsKey("AbstractText") && ddg["AbstractText"] != null)
                    {
                        ans = ddg["AbstractText"].ToString().Trim();
                    }
                    if (!string.IsNullOrEmpty(ans))
                    {
                        findings.Add("Summary: " + (ans.Length > 450 ? ans.Substring(0, 450) : ans));
                    }
                }
            }
            catch { }
        }

        string wikiRaw = HttpGetText("https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch=" + Uri.EscapeDataString(cleanQ) + "&utf8=&format=json&srlimit=3", 6000);
        if (!string.IsNullOrEmpty(wikiRaw))
        {
            try
            {
                var wObj = jss.Deserialize<Dictionary<string, object>>(wikiRaw);
                var qDict = (wObj != null && wObj.ContainsKey("query")) ? wObj["query"] as Dictionary<string, object> : null;
                var hits = (qDict != null && qDict.ContainsKey("search")) ? qDict["search"] as System.Collections.ArrayList : null;
                if (hits != null)
                {
                    var wParts = new List<string>();
                    int taken = 0;
                    foreach (var hObj in hits)
                    {
                        if (taken >= 2) break;
                        var h = hObj as Dictionary<string, object>;
                        if (h == null) continue;
                        string title = h.ContainsKey("title") && h["title"] != null ? h["title"].ToString().Trim() : "";
                        string rawSnip = h.ContainsKey("snippet") && h["snippet"] != null ? h["snippet"].ToString() : "";
                        string snip = WebUtility.HtmlDecode(Regex.Replace(rawSnip, "<[^>]+>", "")).Trim();
                        if (!string.IsNullOrEmpty(title) && !string.IsNullOrEmpty(snip))
                        {
                            wParts.Add(title + ": " + snip);
                            taken++;
                        }
                    }
                    if (wParts.Count > 0) findings.Add("Wikipedia: " + string.Join(" | ", wParts));
                }
            }
            catch { }
        }

        string newsRaw = HttpGetText("https://news.google.com/rss/search?q=" + Uri.EscapeDataString(cleanQ) + "&hl=en-US&gl=EG&ceid=EG:en", 6000);
        if (!string.IsNullOrEmpty(newsRaw))
        {
            try
            {
                var itemMatches = Regex.Matches(newsRaw, "<item>([\\s\\S]*?)</item>");
                var nItems = new List<string>();
                for (int i = 0; i < itemMatches.Count && nItems.Count < 4; i++)
                {
                    string block = itemMatches[i].Groups[1].Value;
                    var tm = Regex.Match(block, "<title>(?:<!\\[CDATA\\[)?([\\s\\S]*?)(?:\\]\\]>)?<\\/title>");
                    var dm = Regex.Match(block, "<pubDate>([\\s\\S]*?)</pubDate>");
                    string tTxt = tm.Success ? WebUtility.HtmlDecode(tm.Groups[1].Value).Trim() : "";
                    string dTxt = dm.Success ? dm.Groups[1].Value.Trim() : "";
                    if (dTxt.Length > 16) dTxt = dTxt.Substring(0, 16);
                    if (!string.IsNullOrEmpty(tTxt)) nItems.Add(string.IsNullOrEmpty(dTxt) ? tTxt : (tTxt + " (" + dTxt + ")"));
                }
                if (nItems.Count > 0) findings.Add("Recent News: " + string.Join("; ", nItems));
            }
            catch { }
        }

        if (findings.Count == 0)
        {
            return "No live web results found; answer carefully from general knowledge in crisp British English and let Sir know if you are unsure.";
        }
        string combined = string.Join("\n", findings);
        return (combined.Length > 1400) ? combined.Substring(0, 1400) : combined;
    }

    private static bool SendTelegramHtml(string botToken, string chatId, string htmlText)
    {
        if (string.IsNullOrEmpty(botToken) || string.IsNullOrEmpty(chatId)) return false;
        try
        {
            ServicePointManager.SecurityProtocol |= SecurityProtocolType.Tls12;
            var req = (HttpWebRequest)WebRequest.Create("https://api.telegram.org/bot" + botToken + "/sendMessage");
            req.Method = "POST";
            req.ContentType = "application/json";
            req.Timeout = 10000;
            var jss = new JavaScriptSerializer();
            string payload = jss.Serialize(new Dictionary<string, object>
            {
                { "chat_id", chatId },
                { "text", htmlText },
                { "parse_mode", "HTML" },
                { "disable_web_page_preview", true }
            });
            byte[] bytes = Encoding.UTF8.GetBytes(payload);
            using (var stream = req.GetRequestStream()) { stream.Write(bytes, 0, bytes.Length); }
            using (var resp = (HttpWebResponse)req.GetResponse())
            {
                return ((int)resp.StatusCode >= 200 && (int)resp.StatusCode < 300);
            }
        }
        catch
        {
            return false;
        }
    }

    private static async Task<string> ReceiveFullMessageAsync(ClientWebSocket ws, CancellationToken ct)
    {
        using (var ms = new MemoryStream())
        {
            byte[] buf = new byte[16384];
            while (true)
            {
                WebSocketReceiveResult res = await ws.ReceiveAsync(new ArraySegment<byte>(buf), ct).ConfigureAwait(false);
                if (res.MessageType == WebSocketMessageType.Close) return null;
                if (res.Count > 0) ms.Write(buf, 0, res.Count);
                if (res.EndOfMessage) break;
            }
            return Encoding.UTF8.GetString(ms.ToArray());
        }
    }

    private static async Task SendJsonAsync(ClientWebSocket ws, SemaphoreSlim sendLock, JavaScriptSerializer jss, object obj, CancellationToken ct)
    {
        string json = jss.Serialize(obj);
        byte[] bytes = Encoding.UTF8.GetBytes(json);
        await sendLock.WaitAsync(ct).ConfigureAwait(false);
        try
        {
            if (ws.State == WebSocketState.Open)
            {
                await ws.SendAsync(new ArraySegment<byte>(bytes), WebSocketMessageType.Text, true, ct).ConfigureAwait(false);
            }
        }
        finally
        {
            sendLock.Release();
        }
    }

    public static JarvisLiveResult RunLiveCall(
        UdpClient udp,
        string remoteIp,
        int remotePort,
        int payloadType,
        byte[] txKey30,
        byte[] rxKey30,
        string apiKey,
        string systemPrompt,
        string openingPrompt,
        string tgBotToken,
        string tgChatId,
        int maxCallSeconds,
        Func<bool> checkPeerBye)
    {
        var result = new JarvisLiveResult();
        if (udp == null || string.IsNullOrEmpty(remoteIp) || remotePort <= 0 || txKey30 == null || rxKey30 == null || string.IsNullOrEmpty(apiKey))
        {
            result.Error = "Missing parameters";
            return result;
        }

        byte[] txMk = new byte[16], txMs = new byte[14];
        byte[] rxMk = new byte[16], rxMs = new byte[14];
        Buffer.BlockCopy(txKey30, 0, txMk, 0, 16);
        Buffer.BlockCopy(txKey30, 16, txMs, 0, 14);
        Buffer.BlockCopy(rxKey30, 0, rxMk, 0, 16);
        Buffer.BlockCopy(rxKey30, 16, rxMs, 0, 14);

        byte[] txEncrKey, txAuthKey, txSessSalt;
        byte[] rxEncrKey, rxAuthKey, rxSessSalt;
        DeriveSessionKeys(txMk, txMs, out txEncrKey, out txAuthKey, out txSessSalt);
        DeriveSessionKeys(rxMk, rxMs, out rxEncrKey, out rxAuthKey, out rxSessSalt);

        byte silenceByte = (payloadType == 8) ? (byte)0xD5 : (byte)0xFF;
        uint ssrc = (uint)new Random().Next(100000, int.MaxValue);

        var outQueue = new List<byte>();
        var outLock = new object();
        var stopCts = new CancellationTokenSource();
        var sendLock = new SemaphoreSlim(1, 1);
        var jss = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };

        long endRequestedMs = -1;
        var callSw = Stopwatch.StartNew();

        ClientWebSocket ws = null;
        Thread txThread = null;
        Thread rxThread = null;
        Task wsRecvTask = null;

        try
        {
            ServicePointManager.SecurityProtocol |= SecurityProtocolType.Tls12;
            ws = new ClientWebSocket();
            var uri = new Uri("wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent?key=" + apiKey);

            var connectCts = new CancellationTokenSource(12000);
            ws.ConnectAsync(uri, connectCts.Token).GetAwaiter().GetResult();

            var lookupDecl = new Dictionary<string, object>
            {
                { "name", "lookup_info" },
                { "description", "Look up live web info (weather, currency exchange rates, facts, Wikipedia, news) for any question outside your PS5 or bank notes. FIRST speak a short phrase like 'One moment, Sir, let me check that for you' out loud BEFORE calling this tool, then give the answer once results arrive." },
                { "behavior", "NON_BLOCKING" },
                {
                    "parameters", new Dictionary<string, object>
                    {
                        { "type", "OBJECT" },
                        {
                            "properties", new Dictionary<string, object>
                            {
                                { "query", new Dictionary<string, object> { { "type", "STRING" }, { "description", "Clear English search query" } } }
                            }
                        },
                        { "required", new string[] { "query" } }
                    }
                }
            };
            var sendTgDecl = new Dictionary<string, object>
            {
                { "name", "send_telegram_info" },
                { "description", "Send a store link, price comparison, or short note directly to Sir's Telegram chat." },
                { "behavior", "NON_BLOCKING" },
                {
                    "parameters", new Dictionary<string, object>
                    {
                        { "type", "OBJECT" },
                        {
                            "properties", new Dictionary<string, object>
                            {
                                { "title", new Dictionary<string, object> { { "type", "STRING" }, { "description", "Short bold heading" } } },
                                { "message", new Dictionary<string, object> { { "type", "STRING" }, { "description", "Details or price summary" } } },
                                { "url", new Dictionary<string, object> { { "type", "STRING" }, { "description", "Optional store URL" } } }
                            }
                        },
                        { "required", new string[] { "title", "message" } }
                    }
                }
            };
            var endCallDecl = new Dictionary<string, object>
            {
                { "name", "end_call" },
                { "description", "Hang up the phone call after saying a brief goodbye to Sir when he is done talking." },
                { "behavior", "NON_BLOCKING" },
                {
                    "parameters", new Dictionary<string, object>
                    {
                        { "type", "OBJECT" },
                        { "properties", new Dictionary<string, object>() }
                    }
                }
            };

            var setupObj = new Dictionary<string, object>
            {
                {
                    "setup", new Dictionary<string, object>
                    {
                        { "model", "models/gemini-3.8-live" },
                        {
                            "generationConfig", new Dictionary<string, object>
                            {
                                { "responseModalities", new string[] { "AUDIO" } },
                                {
                                    "speechConfig", new Dictionary<string, object>
                                    {
                                        { "languageCode", "en-GB" },
                                        {
                                            "voiceConfig", new Dictionary<string, object>
                                            {
                                                { "prebuiltVoiceConfig", new Dictionary<string, object> { { "voiceName", "en-gb-concierge-1" } } }
                                            }
                                        }
                                    }
                                }
                            }
                        },
                        {
                            "systemInstruction", new Dictionary<string, object>
                            {
                                { "parts", new object[] { new Dictionary<string, object> { { "text", systemPrompt } } } }
                            }
                        },
                        {
                            "tools", new object[]
                            {
                                new Dictionary<string, object> { { "functionDeclarations", new object[] { lookupDecl, sendTgDecl, endCallDecl } } }
                            }
                        },
                        {
                            "inputAudioTranscription", new Dictionary<string, object>
                            {
                                { "languageCodes", new string[] { "ar-EG", "en-US" } }
                            }
                        },
                        {
                            "outputAudioTranscription", new Dictionary<string, object>
                            {
                                { "languageCodes", new string[] { "en-GB" } }
                            }
                        }
                    }
                }
            };

            SendJsonAsync(ws, sendLock, jss, setupObj, connectCts.Token).GetAwaiter().GetResult();

            bool setupOk = false;
            for (int i = 0; i < 15; i++)
            {
                string rawSetup = ReceiveFullMessageAsync(ws, connectCts.Token).GetAwaiter().GetResult();
                if (rawSetup == null) break;
                var parsed = jss.Deserialize<Dictionary<string, object>>(rawSetup);
                if (parsed != null && parsed.ContainsKey("setupComplete"))
                {
                    setupOk = true;
                    break;
                }
            }
            if (!setupOk)
            {
                result.Error = "Gemini Live did not confirm setupComplete";
                return result;
            }

            result.Connected = true;
            WriteLog("Gemini Live connected -> two-way SRTP streaming with " + remoteIp + ":" + remotePort + " (pt=" + payloadType + ")");

            // Send initial silence burst to open NAT pinhole
            ushort initSeq = 1;
            using (var aesInit = Aes.Create())
            using (var hmacInit = new HMACSHA1(txAuthKey))
            {
                aesInit.Mode = CipherMode.ECB;
                aesInit.Padding = PaddingMode.None;
                aesInit.Key = txEncrKey;
                using (var aesEncInit = aesInit.CreateEncryptor())
                {
                    byte[] sil = new byte[160];
                    for (int s = 0; s < 160; s++) sil[s] = silenceByte;
                    for (int k = 0; k < 5; k++)
                    {
                        uint ts0 = (uint)(k * 160);
                        byte[] hdr = BuildRtpHeader((k == 0), payloadType, initSeq, ts0, ssrc);
                        byte[] pkt = EncryptSrtpPacket(hdr, sil, aesEncInit, hmacInit, txSessSalt, ssrc, initSeq, 0);
                        try { udp.Send(pkt, pkt.Length, remoteIp, remotePort); result.TxFrames++; } catch { }
                        initSeq++;
                    }
                }
            }

            var promptObj = new Dictionary<string, object>
            {
                { "realtimeInput", new Dictionary<string, object> { { "text", openingPrompt } } }
            };
            SendJsonAsync(ws, sendLock, jss, promptObj, stopCts.Token).GetAwaiter().GetResult();

            int txCount = result.TxFrames;
            int rxCount = 0;
            byte[] pcm24Carry = new byte[0];

            txThread = new Thread(() =>
            {
                ushort seq = initSeq;
                uint roc = 0;
                uint timestamp = (uint)((initSeq - 1) * 160);
                var txSw = Stopwatch.StartNew();
                long loopIdx = 0;

                using (var aesTx = Aes.Create())
                using (var hmacTx = new HMACSHA1(txAuthKey))
                {
                    aesTx.Mode = CipherMode.ECB;
                    aesTx.Padding = PaddingMode.None;
                    aesTx.Key = txEncrKey;
                    using (var encTx = aesTx.CreateEncryptor())
                    {
                        while (!stopCts.IsCancellationRequested)
                        {
                            byte[] frame = new byte[160];
                            int queuedRemaining = 0;
                            lock (outLock)
                            {
                                int take = Math.Min(160, outQueue.Count);
                                if (take > 0)
                                {
                                    outQueue.CopyTo(0, frame, 0, take);
                                    outQueue.RemoveRange(0, take);
                                }
                                for (int k = take; k < 160; k++) frame[k] = silenceByte;
                                queuedRemaining = outQueue.Count;
                            }

                            byte[] hdr = BuildRtpHeader(false, payloadType, seq, timestamp, ssrc);
                            byte[] pkt = EncryptSrtpPacket(hdr, frame, encTx, hmacTx, txSessSalt, ssrc, seq, roc);
                            try { udp.Send(pkt, pkt.Length, remoteIp, remotePort); txCount++; } catch { }

                            ushort nextSeq = (ushort)(seq + 1);
                            if (nextSeq == 0) roc++;
                            seq = nextSeq;
                            timestamp += 160;

                            long reqMs = Interlocked.Read(ref endRequestedMs);
                            if (reqMs >= 0 && queuedRemaining == 0 && (callSw.ElapsedMilliseconds - reqMs) >= 1200)
                            {
                                stopCts.Cancel();
                                break;
                            }

                            loopIdx++;
                            long targetMs = loopIdx * 20L;
                            while (!stopCts.IsCancellationRequested && txSw.ElapsedMilliseconds < targetMs)
                            {
                                long rem = targetMs - txSw.ElapsedMilliseconds;
                                if (rem > 2) Thread.Sleep((int)Math.Min(rem - 1, 10));
                                else Thread.SpinWait(50);
                            }
                        }
                    }
                }
            });
            txThread.IsBackground = true;
            txThread.Start();

            rxThread = new Thread(() =>
            {
                var pcm16kBuf = new MemoryStream();
                uint rxRoc = 0;
                int highestSeq = -1;
                var rxEp = new IPEndPoint(IPAddress.Any, 0);

                using (var aesRx = Aes.Create())
                using (var hmacRx = new HMACSHA1(rxAuthKey))
                {
                    aesRx.Mode = CipherMode.ECB;
                    aesRx.Padding = PaddingMode.None;
                    aesRx.Key = rxEncrKey;
                    using (var encRx = aesRx.CreateEncryptor())
                    {
                        while (!stopCts.IsCancellationRequested)
                        {
                            try
                            {
                                if (udp.Client.Poll(15000, SelectMode.SelectRead))
                                {
                                    while (udp.Available > 0 && !stopCts.IsCancellationRequested)
                                    {
                                        byte[] data = udp.Receive(ref rxEp);
                                        if (data == null || data.Length < 22) continue;
                                        ushort rawSeq = (ushort)((data[2] << 8) | data[3]);
                                        uint candRoc = (highestSeq > 64000 && rawSeq < 1000) ? (rxRoc + 1) : rxRoc;
                                        int ptIn;
                                        ushort seqIn;
                                        byte[] plainG711;
                                        bool ok = DecryptSrtpPacket(data, encRx, hmacRx, rxSessSalt, candRoc, out ptIn, out seqIn, out plainG711);
                                        if (!ok && candRoc != rxRoc)
                                        {
                                            ok = DecryptSrtpPacket(data, encRx, hmacRx, rxSessSalt, rxRoc, out ptIn, out seqIn, out plainG711);
                                        }
                                        if (!ok) continue;
                                        if (candRoc > rxRoc && seqIn < 1000) rxRoc = candRoc;
                                        if (highestSeq < 0 || seqIn > highestSeq || (highestSeq > 64000 && seqIn < 1000)) highestSeq = seqIn;

                                        rxCount++;
                                        byte[] pcm8 = G711ToPcm16(plainG711, ptIn);
                                        byte[] pcm16 = Upsample8kTo16k(pcm8);
                                        pcm16kBuf.Write(pcm16, 0, pcm16.Length);
                                    }
                                }

                                if (pcm16kBuf.Length >= 3200 && !stopCts.IsCancellationRequested)
                                {
                                    byte[] chunk = pcm16kBuf.ToArray();
                                    pcm16kBuf.SetLength(0);
                                    string b64In = Convert.ToBase64String(chunk);
                                    var audioMsg = new Dictionary<string, object>
                                    {
                                        {
                                            "realtimeInput", new Dictionary<string, object>
                                            {
                                                {
                                                    "audio", new Dictionary<string, object>
                                                    {
                                                        { "data", b64In },
                                                        { "mimeType", "audio/pcm;rate=16000" }
                                                    }
                                                }
                                            }
                                        }
                                    };
                                    SendJsonAsync(ws, sendLock, jss, audioMsg, stopCts.Token).GetAwaiter().GetResult();
                                }
                            }
                            catch (OperationCanceledException) { break; }
                            catch { if (stopCts.IsCancellationRequested) break; }
                        }
                    }
                }
            });
            rxThread.IsBackground = true;
            rxThread.Start();

            wsRecvTask = Task.Run(async () =>
            {
                while (!stopCts.IsCancellationRequested)
                {
                    try
                    {
                        string rawMsg = await ReceiveFullMessageAsync(ws, stopCts.Token).ConfigureAwait(false);
                        if (rawMsg == null)
                        {
                            stopCts.Cancel();
                            break;
                        }
                        var msg = jss.Deserialize<Dictionary<string, object>>(rawMsg);
                        if (msg == null) continue;

                        if (msg.ContainsKey("serverContent"))
                        {
                            var sc = msg["serverContent"] as Dictionary<string, object>;
                            if (sc != null)
                            {
                                if (sc.ContainsKey("interrupted") && (sc["interrupted"] is bool) && (bool)sc["interrupted"])
                                {
                                    lock (outLock) { outQueue.Clear(); }
                                    pcm24Carry = new byte[0];
                                }
                                if (sc.ContainsKey("modelTurn"))
                                {
                                    var mt = sc["modelTurn"] as Dictionary<string, object>;
                                    if (mt != null && mt.ContainsKey("parts"))
                                    {
                                        var parts = mt["parts"] as System.Collections.ArrayList;
                                        if (parts != null)
                                        {
                                            foreach (var pObj in parts)
                                            {
                                                var part = pObj as Dictionary<string, object>;
                                                if (part == null || !part.ContainsKey("inlineData")) continue;
                                                var inline = part["inlineData"] as Dictionary<string, object>;
                                                if (inline == null || !inline.ContainsKey("data")) continue;
                                                string b64Out = inline["data"] as string;
                                                if (string.IsNullOrEmpty(b64Out)) continue;

                                                byte[] raw24 = Convert.FromBase64String(b64Out);
                                                byte[] nextCarry;
                                                byte[] pcm8 = Downsample24kTo8k(raw24, pcm24Carry, out nextCarry);
                                                pcm24Carry = nextCarry;
                                                if (pcm8.Length > 0)
                                                {
                                                    byte[] g711Out = Pcm16ToG711(pcm8, payloadType);
                                                    lock (outLock)
                                                    {
                                                        outQueue.AddRange(g711Out);
                                                        if (outQueue.Count > 96000)
                                                        {
                                                            outQueue.RemoveRange(0, outQueue.Count - 96000);
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                                if (sc.ContainsKey("inputTranscription"))
                                {
                                    var it = sc["inputTranscription"] as Dictionary<string, object>;
                                    if (it != null && it.ContainsKey("text") && it["text"] != null)
                                    {
                                        string txt = it["text"].ToString().Trim();
                                        if (txt.Length > 0) WriteLog("[VOICE] Aly: " + txt);
                                    }
                                }
                                if (sc.ContainsKey("outputTranscription"))
                                {
                                    var ot = sc["outputTranscription"] as Dictionary<string, object>;
                                    if (ot != null && ot.ContainsKey("text") && ot["text"] != null)
                                    {
                                        string txt = ot["text"].ToString().Trim();
                                        if (txt.Length > 0) WriteLog("[VOICE] Jarvis: " + txt);
                                    }
                                }
                            }
                        }

                        if (msg.ContainsKey("toolCall"))
                        {
                            var tc = msg["toolCall"] as Dictionary<string, object>;
                            var fnCalls = (tc != null && tc.ContainsKey("functionCalls")) ? tc["functionCalls"] as System.Collections.ArrayList : null;
                            if (fnCalls != null)
                            {
                                foreach (var fObj in fnCalls)
                                {
                                    var fc = fObj as Dictionary<string, object>;
                                    if (fc == null) continue;
                                    string fname = fc.ContainsKey("name") && fc["name"] != null ? fc["name"].ToString() : "";
                                    string fid = fc.ContainsKey("id") && fc["id"] != null ? fc["id"].ToString() : "";
                                    var fargs = fc.ContainsKey("args") ? fc["args"] as Dictionary<string, object> : null;

                                    Task bgToolTask = Task.Run(async () =>
                                    {
                                        try
                                        {
                                            Dictionary<string, object> respObj = null;
                                            if (fname == "lookup_info")
                                            {
                                                string q = (fargs != null && fargs.ContainsKey("query") && fargs["query"] != null) ? fargs["query"].ToString().Trim() : "";
                                                string lookupRes = LookupWebInfo(q);
                                                WriteLog("[TOOL] lookup_info -> " + lookupRes.Length + " chars");
                                                respObj = new Dictionary<string, object>
                                                {
                                                    { "id", fid },
                                                    { "name", fname },
                                                    { "response", new Dictionary<string, object> { { "result", lookupRes }, { "scheduling", "WHEN_IDLE" } } }
                                                };
                                            }
                                            else if (fname == "send_telegram_info")
                                            {
                                                string title = (fargs != null && fargs.ContainsKey("title") && fargs["title"] != null) ? fargs["title"].ToString() : "Jarvis Note";
                                                string body = (fargs != null && fargs.ContainsKey("message") && fargs["message"] != null) ? fargs["message"].ToString() : "";
                                                string url = (fargs != null && fargs.ContainsKey("url") && fargs["url"] != null) ? fargs["url"].ToString().Trim() : "";
                                                string tgHtml = "<b>" + EscapeHtml(title) + "</b>\n" + EscapeHtml(body);
                                                if (!string.IsNullOrEmpty(url)) tgHtml += "\n" + EscapeHtml(url);
                                                bool tgOk = SendTelegramHtml(tgBotToken, tgChatId, tgHtml);
                                                WriteLog("[TOOL] send_telegram_info -> " + tgOk);
                                                respObj = new Dictionary<string, object>
                                                {
                                                    { "id", fid },
                                                    { "name", fname },
                                                    { "response", new Dictionary<string, object> { { "result", tgOk ? "sent" : "failed" }, { "scheduling", "WHEN_IDLE" } } }
                                                };
                                            }
                                            else if (fname == "end_call")
                                            {
                                                Interlocked.CompareExchange(ref endRequestedMs, callSw.ElapsedMilliseconds, -1);
                                                respObj = new Dictionary<string, object>
                                                {
                                                    { "id", fid },
                                                    { "name", fname },
                                                    { "response", new Dictionary<string, object> { { "result", "ending_call" } } }
                                                };
                                            }

                                            if (respObj != null && !stopCts.IsCancellationRequested)
                                            {
                                                var trMsg = new Dictionary<string, object>
                                                {
                                                    { "toolResponse", new Dictionary<string, object> { { "functionResponses", new object[] { respObj } } } }
                                                };
                                                await SendJsonAsync(ws, sendLock, jss, trMsg, stopCts.Token).ConfigureAwait(false);
                                            }
                                        }
                                        catch { }
                                    });
                                    if (bgToolTask == null) break;
                                }
                            }
                        }
                    }
                    catch (OperationCanceledException) { break; }
                    catch (Exception exc)
                    {
                        if (!stopCts.IsCancellationRequested)
                        {
                            WriteLog("Gemini Live stream closed: " + exc.Message);
                            stopCts.Cancel();
                        }
                        break;
                    }
                }
            });

            // Main calling thread monitors SIP BYE & max call duration cleanly without cross-thread PowerShell issues
            while (!stopCts.IsCancellationRequested)
            {
                if (callSw.Elapsed.TotalSeconds >= maxCallSeconds)
                {
                    WriteLog("Max live call duration reached (" + maxCallSeconds + "s). Ending cleanly.");
                    stopCts.Cancel();
                    break;
                }
                if (checkPeerBye != null && checkPeerBye())
                {
                    result.PeerHungUp = true;
                    stopCts.Cancel();
                    break;
                }
                Thread.Sleep(150);
            }

            result.RxPackets = rxCount;
            result.TxFrames = txCount;
            WriteLog("Gemini Live call finished (rx_packets=" + rxCount + ", tx_frames=" + txCount + ", duration=" + Math.Round(callSw.Elapsed.TotalSeconds, 1) + "s)");
        }
        catch (Exception ex)
        {
            result.Error = ex.Message;
            WriteLog("Gemini Live error: " + ex.Message);
        }
        finally
        {
            try { stopCts.Cancel(); } catch { }
            try { if (ws != null) ws.Abort(); } catch { }
            try { if (txThread != null) txThread.Join(1000); } catch { }
            try { if (rxThread != null) rxThread.Join(1000); } catch { }
            try { if (wsRecvTask != null) wsRecvTask.Wait(1000); } catch { }
            try { if (ws != null) ws.Dispose(); } catch { }
            try { sendLock.Dispose(); } catch { }
            try { stopCts.Dispose(); } catch { }
        }

        return result;
    }

    private static byte[] BuildRtpHeader(bool marker, int payloadType, ushort seq, uint timestamp, uint ssrc)
    {
        byte[] hdr = new byte[12];
        hdr[0] = 0x80;
        hdr[1] = (byte)((marker ? 0x80 : 0x00) | (payloadType & 0x7F));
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
        return hdr;
    }

    private static void WriteLog(string msg)
    {
        try { Console.WriteLine("[LiveBridge] " + msg); } catch { }
    }
}
