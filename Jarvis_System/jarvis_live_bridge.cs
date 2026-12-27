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

    public static byte[] EnhanceTelephonyClarity(byte[] pcm8, ref double prevSample)
    {
        if (pcm8 == null || pcm8.Length < 2) return pcm8 ?? new byte[0];
        int n = pcm8.Length / 2;
        byte[] outBytes = new byte[n * 2];
        double prev = prevSample;
        for (int i = 0; i < n; i++)
        {
            short s = (short)(pcm8[i * 2] | (pcm8[i * 2 + 1] << 8));
            double x = (double)s;
            int y = (int)Math.Round(x + 0.35 * (x - prev));
            prev = x;
            if (y > 32767) y = 32767;
            else if (y < -32768) y = -32768;
            short ys = (short)y;
            outBytes[i * 2] = (byte)(ys & 0xFF);
            outBytes[i * 2 + 1] = (byte)((ys >> 8) & 0xFF);
        }
        prevSample = prev;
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
            {
                if ((int)resp.StatusCode != 200) return null;
                using (var sr = new StreamReader(resp.GetResponseStream(), Encoding.UTF8))
                {
                    return sr.ReadToEnd();
                }
            }
        }
        catch
        {
            return null;
        }
    }

    private static string HttpPostJson(string url, string jsonBody, Dictionary<string, string> extraHeaders, int timeoutMs)
    {
        try
        {
            ServicePointManager.SecurityProtocol |= SecurityProtocolType.Tls12;
            var req = (HttpWebRequest)WebRequest.Create(url);
            req.Method = "POST";
            req.ContentType = "application/json";
            req.UserAgent = "JarvisAssistant/1.0";
            req.Timeout = timeoutMs;
            req.ReadWriteTimeout = timeoutMs;
            if (extraHeaders != null)
            {
                foreach (var kv in extraHeaders)
                {
                    req.Headers[kv.Key] = kv.Value;
                }
            }
            byte[] bytes = Encoding.UTF8.GetBytes(jsonBody ?? "{}");
            using (var stream = req.GetRequestStream())
            {
                stream.Write(bytes, 0, bytes.Length);
            }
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

    private static string SearchSerper(string query, JavaScriptSerializer jss)
    {
        string key = (Environment.GetEnvironmentVariable("SERPER_API_KEY") ?? "").Trim();
        if (string.IsNullOrEmpty(key) || string.IsNullOrEmpty(query)) return "";
        try
        {
            string body = jss.Serialize(new Dictionary<string, object>
            {
                { "q", query },
                { "gl", "eg" },
                { "hl", "en" },
                { "num", 4 }
            });
            var hdrs = new Dictionary<string, string> { { "X-API-KEY", key } };
            string raw = HttpPostJson("https://google.serper.dev/search", body, hdrs, 5000);
            if (string.IsNullOrEmpty(raw)) return "";
            var obj = jss.Deserialize<Dictionary<string, object>>(raw);
            if (obj == null) return "";
            var parts = new List<string>();
            if (obj.ContainsKey("answerBox") && obj["answerBox"] is Dictionary<string, object>)
            {
                var ab = (Dictionary<string, object>)obj["answerBox"];
                string abTxt = "";
                foreach (string k in new string[] { "answer", "snippet", "title" })
                {
                    if (ab.ContainsKey(k) && ab[k] != null && !string.IsNullOrEmpty(ab[k].ToString().Trim()))
                    {
                        abTxt = ab[k].ToString().Trim();
                        break;
                    }
                }
                if (!string.IsNullOrEmpty(abTxt)) parts.Add("Answer Box: " + (abTxt.Length > 400 ? abTxt.Substring(0, 400) : abTxt));
            }
            if (obj.ContainsKey("knowledgeGraph") && obj["knowledgeGraph"] is Dictionary<string, object>)
            {
                var kg = (Dictionary<string, object>)obj["knowledgeGraph"];
                string kgTitle = kg.ContainsKey("title") && kg["title"] != null ? kg["title"].ToString().Trim() : "";
                string kgType = kg.ContainsKey("type") && kg["type"] != null ? kg["type"].ToString().Trim() : "";
                string kgDesc = kg.ContainsKey("description") && kg["description"] != null ? kg["description"].ToString().Trim() : "";
                if (!string.IsNullOrEmpty(kgTitle) && !string.IsNullOrEmpty(kgDesc))
                {
                    string kgHdr = !string.IsNullOrEmpty(kgType) ? (kgTitle + " (" + kgType + ")") : kgTitle;
                    parts.Add(kgHdr + ": " + (kgDesc.Length > 300 ? kgDesc.Substring(0, 300) : kgDesc));
                }
            }
            if (obj.ContainsKey("organic") && obj["organic"] is System.Collections.ArrayList)
            {
                var org = (System.Collections.ArrayList)obj["organic"];
                var orgBits = new List<string>();
                for (int i = 0; i < org.Count && orgBits.Count < 3; i++)
                {
                    var item = org[i] as Dictionary<string, object>;
                    if (item == null) continue;
                    string title = item.ContainsKey("title") && item["title"] != null ? item["title"].ToString().Trim() : "";
                    string snip = item.ContainsKey("snippet") && item["snippet"] != null ? Regex.Replace(item["snippet"].ToString(), @"\s+", " ").Trim() : "";
                    if (snip.Length > 200) snip = snip.Substring(0, 200);
                    if (!string.IsNullOrEmpty(title) && !string.IsNullOrEmpty(snip)) orgBits.Add(title + ": " + snip);
                    else if (!string.IsNullOrEmpty(snip)) orgBits.Add(snip);
                }
                if (orgBits.Count > 0) parts.Add(string.Join(" | ", orgBits));
            }
            return string.Join(" | ", parts);
        }
        catch
        {
            return "";
        }
    }

    private static string SearchTavily(string query, JavaScriptSerializer jss)
    {
        string key = (Environment.GetEnvironmentVariable("TAVILY_API_KEY") ?? "").Trim();
        if (string.IsNullOrEmpty(key) || string.IsNullOrEmpty(query)) return "";
        try
        {
            string monthYear = DateTime.UtcNow.AddHours(2).ToString("MMMM yyyy", System.Globalization.CultureInfo.InvariantCulture);
            string tavilyQ = query;
            if (!Regex.IsMatch(query, @"\b20\d{2}\b") &&
                Regex.IsMatch(query, @"\b(current|currently|now|today|latest|recent|who is|manager|coach|president|price|score|next|upcoming|news|champion|winner|standings)\b", RegexOptions.IgnoreCase))
            {
                tavilyQ = query + " " + monthYear;
            }
            string body = jss.Serialize(new Dictionary<string, object>
            {
                { "api_key", key },
                { "query", tavilyQ },
                { "search_depth", "advanced" },
                { "include_answer", "advanced" },
                { "max_results", 4 }
            });
            string raw = HttpPostJson("https://api.tavily.com/search", body, null, 8000);
            if (string.IsNullOrEmpty(raw)) return "";
            var obj = jss.Deserialize<Dictionary<string, object>>(raw);
            if (obj == null) return "";
            var parts = new List<string>();
            if (obj.ContainsKey("answer") && obj["answer"] != null)
            {
                string ans = obj["answer"].ToString().Trim();
                if (!string.IsNullOrEmpty(ans)) parts.Add("Live Search Answer: " + (ans.Length > 500 ? ans.Substring(0, 500) : ans));
            }
            if (obj.ContainsKey("results") && obj["results"] is System.Collections.ArrayList)
            {
                var results = (System.Collections.ArrayList)obj["results"];
                var snippets = new List<string>();
                for (int i = 0; i < results.Count && snippets.Count < 3; i++)
                {
                    var item = results[i] as Dictionary<string, object>;
                    if (item == null) continue;
                    string title = item.ContainsKey("title") && item["title"] != null ? item["title"].ToString().Trim() : "";
                    string content = item.ContainsKey("content") && item["content"] != null ? Regex.Replace(item["content"].ToString(), @"\s+", " ").Trim() : "";
                    if (content.Length > 260) content = content.Substring(0, 260);
                    if (!string.IsNullOrEmpty(title) && !string.IsNullOrEmpty(content)) snippets.Add(title + ": " + content);
                    else if (!string.IsNullOrEmpty(content)) snippets.Add(content);
                }
                if (snippets.Count > 0) parts.Add("Sources: " + string.Join(" | ", snippets));
            }
            return string.Join(" | ", parts);
        }
        catch
        {
            return "";
        }
    }

    private static string FormatEspnEvent(Dictionary<string, object> ev, string leagueHint)
    {
        string evName = (ev.ContainsKey("name") && ev["name"] != null) ? ev["name"].ToString().Trim() : "";
        if (string.IsNullOrEmpty(evName) && ev.ContainsKey("shortName") && ev["shortName"] != null) evName = ev["shortName"].ToString().Trim();
        string rawDate = (ev.ContainsKey("date") && ev["date"] != null) ? ev["date"].ToString().Trim() : "";
        string cairoTimeStr = rawDate;
        if (!string.IsNullOrEmpty(rawDate))
        {
            DateTimeOffset dto;
            if (DateTimeOffset.TryParse(rawDate, System.Globalization.CultureInfo.InvariantCulture, System.Globalization.DateTimeStyles.AssumeUniversal, out dto))
            {
                var dtCairo = dto.ToOffset(TimeSpan.FromHours(2));
                cairoTimeStr = dtCairo.ToString("ddd MMM dd 'at' h:mm tt", System.Globalization.CultureInfo.InvariantCulture) + " Cairo time (" + dtCairo.ToString("HH:mm", System.Globalization.CultureInfo.InvariantCulture) + " UTC+2)";
            }
        }
        string locStr = "";
        string statusDesc = "";
        var comps = ev.ContainsKey("competitions") ? ev["competitions"] as System.Collections.ArrayList : null;
        if (comps != null && comps.Count > 0)
        {
            var comp = comps[0] as Dictionary<string, object>;
            if (comp != null)
            {
                var venue = comp.ContainsKey("venue") ? comp["venue"] as Dictionary<string, object> : null;
                if (venue != null)
                {
                    string vName = (venue.ContainsKey("fullName") && venue["fullName"] != null) ? venue["fullName"].ToString().Trim() : "";
                    var addr = venue.ContainsKey("address") ? venue["address"] as Dictionary<string, object> : null;
                    string cName = (addr != null && addr.ContainsKey("city") && addr["city"] != null) ? addr["city"].ToString().Trim() : "";
                    locStr = (!string.IsNullOrEmpty(vName) && !string.IsNullOrEmpty(cName)) ? (vName + ", " + cName) : (!string.IsNullOrEmpty(vName) ? vName : cName);
                }
                var st = comp.ContainsKey("status") ? comp["status"] as Dictionary<string, object> : null;
                var stType = (st != null && st.ContainsKey("type")) ? st["type"] as Dictionary<string, object> : null;
                if (stType != null && stType.ContainsKey("shortDetail") && stType["shortDetail"] != null)
                    statusDesc = stType["shortDetail"].ToString().Trim();
            }
        }
        string lg = leagueHint;
        var season = ev.ContainsKey("season") ? ev["season"] as Dictionary<string, object> : null;
        if (season != null && season.ContainsKey("displayName") && season["displayName"] != null) lg = season["displayName"].ToString().Trim();
        if (string.IsNullOrEmpty(lg)) lg = "Football";
        return lg + ": " + evName + (!string.IsNullOrEmpty(cairoTimeStr) ? (" | Kickoff: " + cairoTimeStr) : "") + (!string.IsNullOrEmpty(locStr) ? (" | Venue: " + locStr) : "") + (!string.IsNullOrEmpty(statusDesc) ? (" | Status: " + statusDesc) : "");
    }

    private static List<string> LookupEspnSportsToday(string query, JavaScriptSerializer jss)
    {
        var results = new List<string>();
        string qLow = (query ?? "").ToLowerInvariant();
        if (!Regex.IsMatch(qLow, @"\b(match|game|kickoff|kick off|play|playing|versus|vs|stadium|score|league|madrid|barcelona|liverpool|arsenal|chelsea|city|united|tottenham|ahly|zamalek|bayern|psg|inter|milan|juventus|champions|premier|liga|serie|bundesliga|football|soccer|sociedad|atletico|pyramids)\b"))
        {
            return results;
        }

        var builtinTeams = new List<KeyValuePair<string, string>>
        {
            new KeyValuePair<string, string>("al ahly", "10207"),
            new KeyValuePair<string, string>("ahly", "10207"),
            new KeyValuePair<string, string>("real madrid", "86"),
            new KeyValuePair<string, string>("madrid", "86"),
            new KeyValuePair<string, string>("barcelona", "83"),
            new KeyValuePair<string, string>("liverpool", "364"),
            new KeyValuePair<string, string>("arsenal", "359"),
            new KeyValuePair<string, string>("chelsea", "363"),
            new KeyValuePair<string, string>("manchester city", "382"),
            new KeyValuePair<string, string>("man city", "382"),
            new KeyValuePair<string, string>("manchester united", "360"),
            new KeyValuePair<string, string>("man united", "360"),
            new KeyValuePair<string, string>("tottenham", "367"),
            new KeyValuePair<string, string>("bayern", "132"),
            new KeyValuePair<string, string>("psg", "160"),
            new KeyValuePair<string, string>("inter", "110"),
            new KeyValuePair<string, string>("ac milan", "103"),
            new KeyValuePair<string, string>("juventus", "111"),
            new KeyValuePair<string, string>("zamalek", "10208")
        };

        var teamIds = new List<string>();
        foreach (var kv in builtinTeams)
        {
            if (qLow.Contains(kv.Key) && !teamIds.Contains(kv.Value)) teamIds.Add(kv.Value);
        }

        var noise = new HashSet<string> { "the", "and", "for", "with", "about", "when", "where", "what", "who", "whom", "today", "tomorrow", "soon", "next", "upcoming", "match", "matches", "game", "games", "kickoff", "time", "stadium", "play", "playing", "going", "against", "between", "football", "soccer", "schedule", "fixture", "fixtures", "check", "update", "recent" };
        var cleanWords = new List<string>();
        foreach (Match wm in Regex.Matches(qLow, "[a-z0-9]+"))
        {
            string w = wm.Value;
            if (w.Length >= 3 && !noise.Contains(w)) cleanWords.Add(w);
        }

        if (teamIds.Count == 0 && cleanWords.Count > 0)
        {
            try
            {
                string sq = string.Join(" ", cleanWords.GetRange(0, Math.Min(3, cleanWords.Count)));
                string sRaw = HttpGetText("https://site.api.espn.com/apis/common/v3/search?query=" + Uri.EscapeDataString(sq) + "&limit=4&type=team", 3500);
                if (!string.IsNullOrEmpty(sRaw))
                {
                    var sObj = jss.Deserialize<Dictionary<string, object>>(sRaw);
                    var items = (sObj != null && sObj.ContainsKey("items")) ? sObj["items"] as System.Collections.ArrayList : null;
                    if (items != null)
                    {
                        foreach (var itO in items)
                        {
                            var it = itO as Dictionary<string, object>;
                            if (it == null) continue;
                            string sp = it.ContainsKey("sport") && it["sport"] != null ? it["sport"].ToString().ToLowerInvariant() : "";
                            string idS = it.ContainsKey("id") && it["id"] != null ? it["id"].ToString() : "";
                            if (sp == "soccer" && !string.IsNullOrEmpty(idS) && !teamIds.Contains(idS))
                            {
                                teamIds.Add(idS);
                                if (teamIds.Count >= 2) break;
                            }
                        }
                    }
                }
            }
            catch { }
        }

        var seenKeys = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var matchedLines = new List<string>();
        for (int i = 0; i < teamIds.Count && i < 2; i++)
        {
            try
            {
                string tRaw = HttpGetText("https://site.api.espn.com/apis/site/v2/sports/soccer/all/teams/" + teamIds[i], 4000);
                if (string.IsNullOrEmpty(tRaw)) continue;
                var tObj = jss.Deserialize<Dictionary<string, object>>(tRaw);
                var tm = (tObj != null && tObj.ContainsKey("team")) ? tObj["team"] as Dictionary<string, object> : null;
                if (tm == null) continue;
                string tmName = tm.ContainsKey("displayName") && tm["displayName"] != null ? tm["displayName"].ToString().Trim() : "";
                var nextArr = tm.ContainsKey("nextEvent") ? tm["nextEvent"] as System.Collections.ArrayList : null;
                if (nextArr == null) continue;
                for (int j = 0; j < nextArr.Count && j < 3; j++)
                {
                    var ev = nextArr[j] as Dictionary<string, object>;
                    if (ev == null) continue;
                    string ek = ((ev.ContainsKey("name") && ev["name"] != null) ? ev["name"].ToString() : "") + "|" + ((ev.ContainsKey("date") && ev["date"] != null) ? ev["date"].ToString() : "");
                    if (seenKeys.Add(ek)) matchedLines.Add(FormatEspnEvent(ev, tmName));
                }
            }
            catch { }
        }

        string todayEspn = DateTimeOffset.UtcNow.AddHours(2).ToString("yyyyMMdd", System.Globalization.CultureInfo.InvariantCulture);
        var qMatchWords = new List<string>();
        foreach (string cw in cleanWords)
        {
            if (cw != "real" && cw != "club" && cw != "team" && cw != "sport") qMatchWords.Add(cw);
        }
        if (qLow.Contains("madrid")) qMatchWords.Add("real madrid");
        if (qLow.Contains("ahly")) qMatchWords.Add("ahly");

        var epList = new List<string> { "https://site.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard?dates=" + todayEspn };
        if (qLow.Contains("ahly") || qLow.Contains("zamalek") || qLow.Contains("pyramids") || qLow.Contains("caf") || qLow.Contains("egypt"))
        {
            epList.Add("https://site.api.espn.com/apis/site/v2/sports/soccer/caf.champions/scoreboard");
            epList.Add("https://site.api.espn.com/apis/site/v2/sports/soccer/caf.confed/scoreboard");
        }

        var allToday = new List<string>();
        foreach (string epUrl in epList)
        {
            try
            {
                string rawAll = HttpGetText(epUrl, 4500);
                if (!string.IsNullOrEmpty(rawAll))
                {
                    var obj = jss.Deserialize<Dictionary<string, object>>(rawAll);
                    var evArr = (obj != null && obj.ContainsKey("events")) ? obj["events"] as System.Collections.ArrayList : null;
                    if (evArr != null)
                    {
                        foreach (var eObj in evArr)
                        {
                            var ev = eObj as Dictionary<string, object>;
                            if (ev == null) continue;
                            string evName = (ev.ContainsKey("name") && ev["name"] != null) ? ev["name"].ToString().Trim() : "";
                            string ek = evName + "|" + ((ev.ContainsKey("date") && ev["date"] != null) ? ev["date"].ToString() : "");
                            string line = FormatEspnEvent(ev, "Today");
                            allToday.Add(line);
                            string evLow = evName.ToLowerInvariant();
                            foreach (string w in qMatchWords)
                            {
                                if (evLow.Contains(w))
                                {
                                    if (seenKeys.Add(ek)) matchedLines.Add(line);
                                    break;
                                }
                            }
                        }
                    }
                }
            }
            catch { }
        }

        return (matchedLines.Count > 0) ? matchedLines : allToday;
    }

    public static string LookupWebInfo(string query)
    {
        string cleanQ = Regex.Replace(query ?? "", @"\s+", " ").Trim();
        if (string.IsNullOrEmpty(cleanQ)) return "No search query was provided.";
        string qLow = cleanQ.ToLowerInvariant();
        var findings = new List<string>();
        var jss = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };

        var sportsHits = LookupEspnSportsToday(cleanQ, jss);
        if (sportsHits.Count > 0)
        {
            var topSports = new List<string>();
            for (int i = 0; i < sportsHits.Count && i < 4; i++) topSports.Add(sportsHits[i]);
            findings.Add("Live Fixtures Today: " + string.Join(" || ", topSports));
        }

        if (Regex.IsMatch(qLow, @"\b(weather|temperature|forecast|rain|hot|cold|climate)\b"))
        {
            string city = qLow.Contains("alexandria") ? "Alexandria" : "Cairo";
            var cm = Regex.Match(cleanQ, @"\bin\s+([A-Za-z][A-Za-z\s\-]{1,30})");
            if (cm.Success)
            {
                city = Regex.Split(cm.Groups[1].Value.Trim(), @"\b(today|tomorrow|now|tonight|and|or|what|vs)\b", RegexOptions.IgnoreCase)[0].Trim();
                if (string.IsNullOrEmpty(city)) city = "Cairo";
            }
            string wt = HttpGetText("https://wttr.in/" + Uri.EscapeDataString(city) + "?format=3&m", 5000);
            if (!string.IsNullOrEmpty(wt)) findings.Add("Weather: " + wt.Trim());

            try
            {
                double lat = 30.0444, lon = 31.2357;
                bool hasCoords = true;
                string cLow = city.ToLowerInvariant();
                if (cLow == "alexandria") { lat = 31.2001; lon = 29.9187; }
                else if (cLow == "giza") { lat = 30.0131; lon = 31.2089; }
                else if (cLow != "cairo")
                {
                    hasCoords = false;
                    string geoRaw = HttpGetText("https://geocoding-api.open-meteo.com/v1/search?name=" + Uri.EscapeDataString(city) + "&count=1", 4000);
                    if (!string.IsNullOrEmpty(geoRaw))
                    {
                        var geoObj = jss.Deserialize<Dictionary<string, object>>(geoRaw);
                        var resArr = (geoObj != null && geoObj.ContainsKey("results")) ? geoObj["results"] as System.Collections.ArrayList : null;
                        if (resArr != null && resArr.Count > 0)
                        {
                            var g0 = resArr[0] as Dictionary<string, object>;
                            if (g0 != null && g0.ContainsKey("latitude") && g0.ContainsKey("longitude"))
                            {
                                lat = Convert.ToDouble(g0["latitude"]);
                                lon = Convert.ToDouble(g0["longitude"]);
                                hasCoords = true;
                            }
                        }
                    }
                }
                if (hasCoords)
                {
                    string omUrl = string.Format(System.Globalization.CultureInfo.InvariantCulture, "https://api.open-meteo.com/v1/forecast?latitude={0}&longitude={1}&current=temperature_2m&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max&forecast_days=3&timezone=Africa%2FCairo", lat, lon);
                    string omRaw = HttpGetText(omUrl, 5000);
                    if (!string.IsNullOrEmpty(omRaw))
                    {
                        var omObj = jss.Deserialize<Dictionary<string, object>>(omRaw);
                        if (omObj != null)
                        {
                            string curPart = "";
                            var curD = omObj.ContainsKey("current") ? omObj["current"] as Dictionary<string, object> : null;
                            if (curD != null && curD.ContainsKey("temperature_2m") && curD["temperature_2m"] != null)
                                curPart = "Now " + curD["temperature_2m"].ToString() + "C | ";
                            var dailyD = omObj.ContainsKey("daily") ? omObj["daily"] as Dictionary<string, object> : null;
                            if (dailyD != null)
                            {
                                var times = dailyD.ContainsKey("time") ? dailyD["time"] as System.Collections.ArrayList : null;
                                var highs = dailyD.ContainsKey("temperature_2m_max") ? dailyD["temperature_2m_max"] as System.Collections.ArrayList : null;
                                var lows = dailyD.ContainsKey("temperature_2m_min") ? dailyD["temperature_2m_min"] as System.Collections.ArrayList : null;
                                var pops = dailyD.ContainsKey("precipitation_probability_max") ? dailyD["precipitation_probability_max"] as System.Collections.ArrayList : null;
                                string[] lbls = new string[] { "Today", "Tomorrow", "Day after tomorrow" };
                                var dBits = new List<string>();
                                if (times != null)
                                {
                                    for (int i = 0; i < times.Count && i < 3; i++)
                                    {
                                        string hi = (highs != null && i < highs.Count && highs[i] != null) ? highs[i].ToString() : "?";
                                        string lo = (lows != null && i < lows.Count && lows[i] != null) ? lows[i].ToString() : "?";
                                        string pop = (pops != null && i < pops.Count && pops[i] != null) ? pops[i].ToString() : "0";
                                        dBits.Add(lbls[i] + " (" + times[i] + "): High " + hi + "C / Low " + lo + "C (rain " + pop + "%)");
                                    }
                                }
                                if (dBits.Count > 0) findings.Add(city + " 3-Day Forecast (Celsius): " + curPart + string.Join("; ", dBits));
                            }
                        }
                    }
                }
                if (hasCoords && !findings.Exists(f => f.Contains("3-Day Forecast")))
                {
                    string metUrl = string.Format(System.Globalization.CultureInfo.InvariantCulture, "https://api.met.no/weatherapi/locationforecast/2.0/compact?lat={0:F4}&lon={1:F4}", lat, lon);
                    string metRaw = HttpGetText(metUrl, 5000);
                    if (!string.IsNullOrEmpty(metRaw))
                    {
                        var metObj = jss.Deserialize<Dictionary<string, object>>(metRaw);
                        var props = (metObj != null && metObj.ContainsKey("properties")) ? metObj["properties"] as Dictionary<string, object> : null;
                        var tsArr = (props != null && props.ContainsKey("timeseries")) ? props["timeseries"] as System.Collections.ArrayList : null;
                        if (tsArr != null)
                        {
                            var byDay = new SortedDictionary<string, List<double>>();
                            double? curMet = null;
                            for (int ti = 0; ti < tsArr.Count && ti < 60; ti++)
                            {
                                var ent = tsArr[ti] as Dictionary<string, object>;
                                if (ent == null || !ent.ContainsKey("time") || ent["time"] == null) continue;
                                var dat = ent.ContainsKey("data") ? ent["data"] as Dictionary<string, object> : null;
                                var inst = (dat != null && dat.ContainsKey("instant")) ? dat["instant"] as Dictionary<string, object> : null;
                                var det = (inst != null && inst.ContainsKey("details")) ? inst["details"] as Dictionary<string, object> : null;
                                if (det == null || !det.ContainsKey("air_temperature") || det["air_temperature"] == null) continue;
                                double tc = Convert.ToDouble(det["air_temperature"]);
                                if (!curMet.HasValue) curMet = tc;
                                DateTimeOffset dto;
                                if (DateTimeOffset.TryParse(ent["time"].ToString(), System.Globalization.CultureInfo.InvariantCulture, System.Globalization.DateTimeStyles.AssumeUniversal, out dto))
                                {
                                    string dk = dto.ToOffset(TimeSpan.FromHours(2)).ToString("yyyy-MM-dd", System.Globalization.CultureInfo.InvariantCulture);
                                    if (!byDay.ContainsKey(dk)) byDay[dk] = new List<double>();
                                    byDay[dk].Add(tc);
                                }
                            }
                            var dBitsM = new List<string>();
                            string[] lblsM = new string[] { "Today", "Tomorrow", "Day after tomorrow" };
                            int idxM = 0;
                            foreach (var kv in byDay)
                            {
                                if (idxM >= 3) break;
                                double hi = -999, lo = 999;
                                foreach (double v in kv.Value) { if (v > hi) hi = v; if (v < lo) lo = v; }
                                dBitsM.Add(string.Format(System.Globalization.CultureInfo.InvariantCulture, "{0} ({1}): High {2:F1}C / Low {3:F1}C", lblsM[idxM], kv.Key, hi, lo));
                                idxM++;
                            }
                            if (dBitsM.Count > 0)
                            {
                                string cp = curMet.HasValue ? string.Format(System.Globalization.CultureInfo.InvariantCulture, "Now {0:F1}C | ", curMet.Value) : "";
                                findings.Add(city + " 3-Day Forecast (Celsius): " + cp + string.Join("; ", dBitsM));
                            }
                        }
                    }
                }
            }
            catch { }
        }

        if (Regex.IsMatch(qLow, @"\b(gold|xau|karat|gram|24k|21k|18k)\b"))
        {
            var goldBits = new List<string>();
            try
            {
                string gHtml = HttpGetText("https://egypt.gold-price-today.com/", 6000);
                if (!string.IsNullOrEmpty(gHtml))
                {
                    var kMap = new Dictionary<string, string>();
                    foreach (Match gm in Regex.Matches(gHtml, @"(24|21|18)\D{0,45}?(\d{1,2},\d{3})"))
                    {
                        string kn = gm.Groups[1].Value;
                        if (!kMap.ContainsKey(kn)) kMap[kn] = gm.Groups[2].Value;
                    }
                    var kp = new List<string>();
                    foreach (string k in new string[] { "24", "21", "18" })
                    {
                        if (kMap.ContainsKey(k)) kp.Add(k + "K: " + kMap[k] + " EGP/g");
                    }
                    if (kp.Count > 0) goldBits.Add("Egypt Gold Market (" + string.Join(", ", kp) + ")");
                }
            }
            catch { }
            try
            {
                string xRaw = HttpGetText("https://api.gold-api.com/price/XAU", 5000);
                if (!string.IsNullOrEmpty(xRaw))
                {
                    var xo = jss.Deserialize<Dictionary<string, object>>(xRaw);
                    if (xo != null && xo.ContainsKey("price") && xo["price"] != null)
                    {
                        double xUsd = Convert.ToDouble(xo["price"]);
                        if (xUsd > 500) goldBits.Add("Global Gold Spot: $" + xUsd.ToString("N2", System.Globalization.CultureInfo.InvariantCulture) + "/oz");
                    }
                }
            }
            catch { }
            if (goldBits.Count > 0) findings.Add("Live Gold Prices Today: " + string.Join(" | ", goldBits));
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

        string webQ = (qLow.Contains("alexandria") && !qLow.Contains("virginia") && !qLow.Contains("egypt")) ? (cleanQ + " Egypt") : cleanQ;
        if (!findings.Exists(f => f.Contains("3-Day Forecast") || f.Contains("Live Gold Prices Today")))
        {
            string paidFreeSearch = SearchSerper(webQ, jss);
            if (string.IsNullOrEmpty(paidFreeSearch)) paidFreeSearch = SearchTavily(webQ, jss);
            if (!string.IsNullOrEmpty(paidFreeSearch))
            {
                findings.Add("Web Search: " + paidFreeSearch);
            }
            else
            {
                string ddgRaw = HttpGetText("https://api.duckduckgo.com/?q=" + Uri.EscapeDataString(cleanQ) + "&format=json&no_html=1&skip_disambig=1", 3000);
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

                bool hasDdgSnips = false;
                string ddgHtml = HttpGetText("https://html.duckduckgo.com/html/?q=" + Uri.EscapeDataString(webQ), 3500);
                if (!string.IsNullOrEmpty(ddgHtml))
                {
                    try
                    {
                        var snips = Regex.Matches(ddgHtml, "class=\"result__snippet\"[^>]*>(.*?)</a>", RegexOptions.Singleline | RegexOptions.IgnoreCase);
                        var cleanSnips = new List<string>();
                        for (int i = 0; i < snips.Count && cleanSnips.Count < 4; i++)
                        {
                            string txt = WebUtility.HtmlDecode(Regex.Replace(snips[i].Groups[1].Value, "<[^>]+>", " "));
                            txt = Regex.Replace(txt, @"\s+", " ").Trim();
                            if (txt.Length > 20)
                            {
                                cleanSnips.Add(txt.Length > 240 ? txt.Substring(0, 240) : txt);
                            }
                        }
                        if (cleanSnips.Count > 0)
                        {
                            findings.Add("Web Search: " + string.Join(" | ", cleanSnips));
                            hasDdgSnips = true;
                        }
                    }
                    catch { }
                }

                string wikiRaw = HttpGetText("https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch=" + Uri.EscapeDataString(cleanQ) + "&utf8=&format=json&srlimit=3", 4000);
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
                            string topTitle = "";
                            int taken = 0;
                            foreach (var hObj in hits)
                            {
                                if (taken >= 2) break;
                                var h = hObj as Dictionary<string, object>;
                                if (h == null) continue;
                                string title = h.ContainsKey("title") && h["title"] != null ? h["title"].ToString().Trim() : "";
                                if (!string.IsNullOrEmpty(title) && string.IsNullOrEmpty(topTitle)) topTitle = title;
                                string rawSnip = h.ContainsKey("snippet") && h["snippet"] != null ? h["snippet"].ToString() : "";
                                string snip = WebUtility.HtmlDecode(Regex.Replace(rawSnip, "<[^>]+>", "")).Trim();
                                if (!string.IsNullOrEmpty(title) && !string.IsNullOrEmpty(snip))
                                {
                                    wParts.Add(title + ": " + snip);
                                    taken++;
                                }
                            }
                            if (!string.IsNullOrEmpty(topTitle) && !hasDdgSnips)
                            {
                                string sumRaw = HttpGetText("https://en.wikipedia.org/api/rest_v1/page/summary/" + Uri.EscapeDataString(topTitle.Replace(" ", "_")), 3000);
                                if (!string.IsNullOrEmpty(sumRaw))
                                {
                                    try
                                    {
                                        var sObj = jss.Deserialize<Dictionary<string, object>>(sumRaw);
                                        if (sObj != null && sObj.ContainsKey("extract") && sObj["extract"] != null)
                                        {
                                            string ext = sObj["extract"].ToString().Trim();
                                            if (!string.IsNullOrEmpty(ext))
                                            {
                                                wParts.Insert(0, topTitle + " Summary: " + (ext.Length > 450 ? ext.Substring(0, 450) : ext));
                                            }
                                        }
                                    }
                                    catch { }
                                }
                            }
                            if (wParts.Count > 0) findings.Add("Wikipedia: " + string.Join(" | ", wParts));
                        }
                    }
                    catch { }
                }

                string newsRaw = HttpGetText("https://news.google.com/rss/search?q=" + Uri.EscapeDataString(cleanQ) + "&hl=en-US&gl=EG&ceid=EG:en", 3000);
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
            }
        }

        if (findings.Count == 0)
        {
            return "No live web results found; answer carefully from general knowledge in crisp British English and let Sir know if you are unsure.";
        }
        string combined = string.Join("\n", findings);
        return (combined.Length > 2200) ? combined.Substring(0, 2200) : combined;
    }

    public static string CheckBankOffersLive(string bankQuery, string stateFilePath)
    {
        string bq = (bankQuery ?? "all").ToLowerInvariant();
        bool wantQnb = bq.Contains("qnb") || (!bq.Contains("nbe") && !bq.Contains("ahly"));
        bool wantNbe = bq.Contains("nbe") || bq.Contains("ahly") || bq.Contains("all") || bq.Contains("both") || !bq.Contains("qnb");
        var parts = new List<string>();
        var savedQ = new List<string>();
        var savedN = new List<string>();
        var extra = new List<string>();
        bool nbeEnabledFlag = false;

        if (!string.IsNullOrEmpty(stateFilePath) && File.Exists(stateFilePath))
        {
            try
            {
                var jss = new JavaScriptSerializer { MaxJsonLength = 8 * 1024 * 1024 };
                var st = jss.Deserialize<Dictionary<string, object>>(File.ReadAllText(stateFilePath, Encoding.UTF8));
                if (st != null)
                {
                    if (st.ContainsKey("nbe_enabled") && (st["nbe_enabled"] is bool)) nbeEnabledFlag = (bool)st["nbe_enabled"];
                    var offers = st.ContainsKey("seen_offers") ? st["seen_offers"] as Dictionary<string, object> : null;
                    if (offers != null)
                    {
                        var ql = offers.ContainsKey("qnb_dec_2026_18_24m") ? offers["qnb_dec_2026_18_24m"] as System.Collections.ArrayList : null;
                        if (ql != null) foreach (var x in ql) if (x != null) savedQ.Add(x.ToString());
                        var nl = offers.ContainsKey("nbe_dec_2026_18_24m") ? offers["nbe_dec_2026_18_24m"] as System.Collections.ArrayList : null;
                        if (nl != null) foreach (var x in nl) if (x != null) savedN.Add(x.ToString());
                        var el = offers.ContainsKey("extra_egypt_promos") ? offers["extra_egypt_promos"] as System.Collections.ArrayList : null;
                        if (el != null)
                        {
                            foreach (var x in el)
                            {
                                var d = x as Dictionary<string, object>;
                                if (d != null)
                                {
                                    string p = d.ContainsKey("provider") && d["provider"] != null ? d["provider"].ToString() : "Promo";
                                    string t = d.ContainsKey("title") && d["title"] != null ? d["title"].ToString() : "";
                                    if (!string.IsNullOrEmpty(t)) extra.Add(p + ": " + t);
                                }
                            }
                        }
                    }
                }
            }
            catch { }
        }

        if (wantQnb)
        {
            string qPage = HttpGetText("https://www.qnb.com.eg/sites/qnb/qnbegypt/page/en/enfreeinstall.html", 8000);
            string reachNote = !string.IsNullOrEmpty(qPage) ? "QNB main installment page is reachable live" : "QNB page slow/unreachable";
            string savedNote = (savedQ.Count > 0) ? ("Confirmed December QNB 18/24M offers: " + string.Join(", ", savedQ)) : "Confirmed December QNB 18/24M electronics offers: none confirmed yet";
            parts.Add("QNB Egypt: " + reachNote + " | " + savedNote);
        }
        if (wantNbe)
        {
            string nNewsRaw = HttpGetText("https://news.google.com/rss/search?q=%22National+Bank+of+Egypt%22+OR+NBE+installment+0%25+December+2026&hl=en-EG&gl=EG&ceid=EG:en", 6000);
            string newsHint = "";
            if (!string.IsNullOrEmpty(nNewsRaw))
            {
                var tm = Regex.Match(nNewsRaw, "<item>[\\s\\S]*?<title>(?:<!\\[CDATA\\[)?([\\s\\S]*?)(?:\\]\\]>)?<\\/title>");
                if (tm.Success) newsHint = " | News check: " + WebUtility.HtmlDecode(tm.Groups[1].Value).Trim();
            }
            string savedNote = (savedN.Count > 0)
                ? ("Saved NBE 18/24M offers: " + string.Join(", ", savedN))
                : (nbeEnabledFlag ? "No confirmed December NBE 18/24M electronics offers yet" : "Full NBE portal monitoring is off in config, and no 18/24M PS5 merchant match is stored today (for live check call 19623)");
            parts.Add("National Bank of Egypt (NBE): " + savedNote + newsHint);
        }
        if (extra.Count > 0) parts.Add("Other Egypt promos spotted: " + string.Join("; ", extra));
        return string.Join("\n", parts);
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

    private static readonly object StateFileLock = new object();

    public static string CheckStoreLive(string storeQuery, string stateFilePath)
    {
        string q = (storeQuery ?? "").Trim().ToLowerInvariant();
        if (string.IsNullOrEmpty(q)) return "Please specify which Egyptian store to check.";

        var fallbackUrls = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
        {
            { "dubai phone", "https://www.dubaiphone.net/en/shop/sony-playstation-5-slim-standard-edition-1tb-with-wireless-controller-(ibs)" },
            { "vodafone", "https://eshop.vodafone.com.eg/en/prod/play-station-5-slim-edition-console-1-years-official-warranty" },
            { "2b", "https://2b.com.eg/en/sony-playstation-5-standard-slim.html" },
            { "dream 2000", "https://dream2000.com/en/products/sony-playstation-5-slim-edition-console-1tb-hard-disk-cd-version" },
            { "b.tech", "https://btech.com/en/p/sony-playstation-5-slim-1tb-ssd-with-dualsense-wireless-controller-white" },
            { "btech", "https://btech.com/en/p/sony-playstation-5-slim-1tb-ssd-with-dualsense-wireless-controller-white" },
            { "raya", "https://www.rayashop.com/en/game-consoles" },
            { "amazon", "https://www.amazon.eg/-/en/Sony-PlayStation-SLIM-Disc-Model/dp/B0CKYM15RJ" },
            { "noon", "https://www.noon.com/egypt-en/playstation-5-slim-console-international-version-disc-version-with-controller-new-model-2023/N70022609V/p/?o=fe603ba873644aab" },
            { "cairo sales", "https://cairosales.com/en/find?search_query=PlayStation+5&orderby=quantity&orderway=desc" },
            { "games2egypt", "https://www.games2egypt.com/Product/35796/sony-playstation-5-slim-console-disc-edition-1tb-1y-warranty" },
            { "games world", "https://www.gamesworldegypt.com/devices-accessories/ps/playstation-console/sony-playstation-5-slim-console-(disc-edition)-1tb-ibs-1y-warranty" },
            { "elghazawy", "https://elghazawy.com/en/product/38074270287171/Sony+Playstation+5+PS5+Slim+%2C+1TB+SSD+Storage+%2C+4K+120Hz+TVs+%2C+8K+TVs+%2C+%28+International+Warranty%29+%2C+White+%2C+CFI-2000+A01" },
            { "raneen", "https://www.raneen.com/en/sony-playstation-5-slim-disc-edition-console-with-controller-1tb-ssd-uae-version-cfi-2000-white" },
            { "miami", "https://miamicenters.com/product-category/gameconsoles/playstation/" },
            { "carrefour", "https://www.carrefouregypt.com/mafegy/en/v4/search?keyword=playstation%205%20slim" }
        };

        string targetName = storeQuery.Trim();
        string targetUrl = null;
        string savedNote = "";

        if (!string.IsNullOrEmpty(stateFilePath) && File.Exists(stateFilePath))
        {
            try
            {
                var jss = new JavaScriptSerializer();
                jss.MaxJsonLength = 4 * 1024 * 1024;
                string raw = File.ReadAllText(stateFilePath, Encoding.UTF8);
                var st = jss.Deserialize<Dictionary<string, object>>(raw);
                if (st != null && st.ContainsKey("seen_stock"))
                {
                    var stock = st["seen_stock"] as Dictionary<string, object>;
                    if (stock != null)
                    {
                        foreach (var kv in stock)
                        {
                            var entry = kv.Value as Dictionary<string, object>;
                            if (entry == null) continue;
                            string sName = entry.ContainsKey("store_name") && entry["store_name"] != null ? entry["store_name"].ToString() : kv.Key;
                            if (kv.Key.ToLowerInvariant().Contains(q) || sName.ToLowerInvariant().Contains(q) || q.Contains(kv.Key.ToLowerInvariant()))
                            {
                                targetName = sName;
                                if (entry.ContainsKey("url") && entry["url"] != null) targetUrl = entry["url"].ToString();
                                bool savedIn = entry.ContainsKey("in_stock") && (entry["in_stock"] is bool) && (bool)entry["in_stock"];
                                string savedP = (entry.ContainsKey("price_egp") && entry["price_egp"] != null) ? entry["price_egp"].ToString() + " EGP" : "no price";
                                savedNote = "Last recorded check: " + (savedIn ? "IN STOCK (" + savedP + ")" : "Out of stock") + ".";
                                break;
                            }
                        }
                    }
                }
            }
            catch { }
        }

        if (string.IsNullOrEmpty(targetUrl))
        {
            foreach (var kv in fallbackUrls)
            {
                if (q.Contains(kv.Key) || kv.Key.Contains(q))
                {
                    targetUrl = kv.Value;
                    break;
                }
            }
        }
        if (string.IsNullOrEmpty(targetUrl))
        {
            return !string.IsNullOrEmpty(savedNote) ? (targetName + ": " + savedNote) : ("Could not match Egyptian store '" + storeQuery + "'.");
        }

        try
        {
            var req = (HttpWebRequest)WebRequest.Create(targetUrl);
            req.UserAgent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";
            req.Timeout = 10000;
            req.ReadWriteTimeout = 10000;
            req.AutomaticDecompression = DecompressionMethods.GZip | DecompressionMethods.Deflate;
            using (var resp = (HttpWebResponse)req.GetResponse())
            using (var sr = new StreamReader(resp.GetResponseStream(), Encoding.UTF8))
            {
                string html = sr.ReadToEnd();
                string text = Regex.Replace(html, "<script[\\s\\S]*?</script>|<style[\\s\\S]*?</style>|<[^>]+>", " ", RegexOptions.IgnoreCase);
                text = WebUtility.HtmlDecode(Regex.Replace(text, "\\s+", " "));
                string low = text.ToLowerInvariant();
                if (low.Contains("cloudflare") && low.Contains("just a moment"))
                {
                    return targetName + " blocked quick automated access right now. " + savedNote;
                }

                var priceMatches = Regex.Matches(text, "(?:egp|le)\\s*([2-9]\\d{4,5}(?:[.,]\\d+)?)|([2-9]\\d[,.]\\d{3})\\s*(?:egp|le)", RegexOptions.IgnoreCase);
                double bestPrice = 0;
                foreach (Match pm in priceMatches)
                {
                    string numStr = !string.IsNullOrEmpty(pm.Groups[1].Value) ? pm.Groups[1].Value : pm.Groups[2].Value;
                    numStr = numStr.Replace(",", "");
                    double val;
                    if (double.TryParse(numStr, System.Globalization.NumberStyles.Any, System.Globalization.CultureInfo.InvariantCulture, out val) && val >= 30000 && val <= 120000)
                    {
                        if (bestPrice <= 0 || val < bestPrice) bestPrice = val;
                    }
                }
                bool hasOos = low.Contains("out of stock") || low.Contains("sold out") || low.Contains("currently unavailable") || low.Contains("غير متوفر");
                bool hasBuy = low.Contains("add to cart") || low.Contains("buy now") || low.Contains("أضف إلى العربة") || low.Contains("اشتري الآن");
                string stockWord = (hasBuy && !hasOos) ? "appears IN STOCK" : (hasOos ? "appears Out of stock" : "availability unclear");
                string priceTxt = (bestPrice > 0) ? (" around " + Math.Round(bestPrice).ToString("N0", System.Globalization.CultureInfo.InvariantCulture) + " EGP") : "";
                return ("Live check for " + targetName + ": " + stockWord + priceTxt + ". " + savedNote).Trim();
            }
        }
        catch
        {
            return (targetName + " did not respond quickly right now. " + savedNote).Trim();
        }
    }

    public static string MuteCallAlerts(string stateFilePath, double hours)
    {
        double h = hours;
        if (h < 0.25) h = 0.25;
        if (h > 168.0) h = 168.0;
        DateTime untilUtc = DateTime.UtcNow.AddHours(h);
        string iso = untilUtc.ToString("yyyy-MM-ddTHH:mm:ssZ", System.Globalization.CultureInfo.InvariantCulture);

        if (!string.IsNullOrEmpty(stateFilePath) && File.Exists(stateFilePath))
        {
            lock (StateFileLock)
            {
                try
                {
                    var jss = new JavaScriptSerializer();
                    jss.MaxJsonLength = 8 * 1024 * 1024;
                    string raw = File.ReadAllText(stateFilePath, Encoding.UTF8);
                    var st = jss.Deserialize<Dictionary<string, object>>(raw);
                    if (st != null)
                    {
                        st["call_alerts_muted_until_utc"] = iso;
                        string outJson = jss.Serialize(st);
                        File.WriteAllText(stateFilePath, outJson, new UTF8Encoding(false));
                        return "Automatic deal phone calls are now muted for " + h.ToString("0.#", System.Globalization.CultureInfo.InvariantCulture) + " hours (until " + iso + "). Telegram messages will continue silently.";
                    }
                }
                catch { }
            }
        }
        return "Could not update mute state file cleanly, Sir, though I have noted your preference.";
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
        return RunLiveCall(udp, remoteIp, remotePort, payloadType, txKey30, rxKey30, apiKey, systemPrompt, openingPrompt, tgBotToken, tgChatId, maxCallSeconds, checkPeerBye, null);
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
        Func<bool> checkPeerBye,
        string stateFilePath)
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
            var checkBankDecl = new Dictionary<string, object>
            {
                { "name", "check_bank_offers_live" },
                { "description", "Live-check QNB Egypt and NBE zero-interest installment offers right now when Sir asks. FIRST speak 'Right away, Sir, checking QNB and NBE now.' ONCE before calling." },
                { "behavior", "NON_BLOCKING" },
                {
                    "parameters", new Dictionary<string, object>
                    {
                        { "type", "OBJECT" },
                        {
                            "properties", new Dictionary<string, object>
                            {
                                { "bank", new Dictionary<string, object> { { "type", "STRING" }, { "description", "qnb, nbe, or all" } } }
                            }
                        }
                    }
                }
            };
            var checkStoreDecl = new Dictionary<string, object>
            {
                { "name", "check_store_live" },
                { "description", "Live-check a specific Egyptian PS5 store website right now when Sir asks you to recheck it." },
                { "behavior", "NON_BLOCKING" },
                {
                    "parameters", new Dictionary<string, object>
                    {
                        { "type", "OBJECT" },
                        {
                            "properties", new Dictionary<string, object>
                            {
                                { "store_name", new Dictionary<string, object> { { "type", "STRING" }, { "description", "Egyptian store name (e.g. Noon, B.TECH, Amazon Egypt, Dubai Phone, Raya, 2B, Games2Egypt)" } } }
                            }
                        },
                        { "required", new string[] { "store_name" } }
                    }
                }
            };
            var muteAlertsDecl = new Dictionary<string, object>
            {
                { "name", "mute_alerts_today" },
                { "description", "Mute automatic PS5 deal phone calls for the specified hours (default 24) while keeping Telegram messages active." },
                { "behavior", "NON_BLOCKING" },
                {
                    "parameters", new Dictionary<string, object>
                    {
                        { "type", "OBJECT" },
                        {
                            "properties", new Dictionary<string, object>
                            {
                                { "hours", new Dictionary<string, object> { { "type", "NUMBER" }, { "description", "Hours to mute automatic phone calls (e.g. 24)" } } }
                            }
                        }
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
                                                { "prebuiltVoiceConfig", new Dictionary<string, object> { { "voiceName", "Alnilam" } } }
                                            }
                                        }
                                    }
                                }
                            }
                        },
                        {
                            "realtimeInputConfig", new Dictionary<string, object>
                            {
                                {
                                    "automaticActivityDetection", new Dictionary<string, object>
                                    {
                                        { "startOfSpeechSensitivity", "START_SENSITIVITY_LOW" },
                                        { "prefixPaddingMs", 320 },
                                        { "silenceDurationMs", 700 }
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
                                new Dictionary<string, object> { { "functionDeclarations", new object[] { lookupDecl, checkBankDecl, checkStoreDecl, muteAlertsDecl, sendTgDecl, endCallDecl } } }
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
            double clarityPrev = 0.0;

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
                                    if (callSw.ElapsedMilliseconds >= 2200)
                                    {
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
                                    clarityPrev = 0.0;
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
                                                    pcm8 = EnhanceTelephonyClarity(pcm8, ref clarityPrev);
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
                                            else if (fname == "check_bank_offers_live")
                                            {
                                                string bq = (fargs != null && fargs.ContainsKey("bank") && fargs["bank"] != null) ? fargs["bank"].ToString().Trim() : "all";
                                                string bankRes = CheckBankOffersLive(bq, stateFilePath);
                                                WriteLog("[TOOL] check_bank_offers_live -> " + bankRes.Length + " chars");
                                                respObj = new Dictionary<string, object>
                                                {
                                                    { "id", fid },
                                                    { "name", fname },
                                                    { "response", new Dictionary<string, object> { { "result", bankRes }, { "scheduling", "WHEN_IDLE" } } }
                                                };
                                            }
                                            else if (fname == "check_store_live")
                                            {
                                                string sq = (fargs != null && fargs.ContainsKey("store_name") && fargs["store_name"] != null) ? fargs["store_name"].ToString().Trim() : "";
                                                string storeRes = CheckStoreLive(sq, stateFilePath);
                                                WriteLog("[TOOL] check_store_live -> " + storeRes);
                                                respObj = new Dictionary<string, object>
                                                {
                                                    { "id", fid },
                                                    { "name", fname },
                                                    { "response", new Dictionary<string, object> { { "result", storeRes }, { "scheduling", "WHEN_IDLE" } } }
                                                };
                                            }
                                            else if (fname == "mute_alerts_today")
                                            {
                                                double hrs = 24.0;
                                                if (fargs != null && fargs.ContainsKey("hours") && fargs["hours"] != null)
                                                {
                                                    double parsed;
                                                    if (double.TryParse(fargs["hours"].ToString(), System.Globalization.NumberStyles.Any, System.Globalization.CultureInfo.InvariantCulture, out parsed)) hrs = parsed;
                                                }
                                                string muteRes = MuteCallAlerts(stateFilePath, hrs);
                                                WriteLog("[TOOL] mute_alerts_today -> " + muteRes);
                                                respObj = new Dictionary<string, object>
                                                {
                                                    { "id", fid },
                                                    { "name", fname },
                                                    { "response", new Dictionary<string, object> { { "result", muteRes }, { "scheduling", "WHEN_IDLE" } } }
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
