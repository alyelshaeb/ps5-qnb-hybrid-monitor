[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Url,
    [Parameter(Mandatory = $true)]
    [string]$OutPath,
    [int]$TimeoutMs = 25000,
    [int]$BudgetMs = 8000,
    [switch]$AllowHttp2
)

$ErrorActionPreference = "Continue"
$UserAgent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

$ChromeExe = @(
    "C:\Program Files\Google\Chrome\Application\chrome.exe",
    "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

$EdgeExe = @(
    "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "C:\Program Files\Microsoft\Edge\Application\msedge.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

$parentDir = Split-Path -Path $OutPath -Parent
if ($parentDir -and (-not (Test-Path $parentDir))) {
    New-Item -ItemType Directory -Path $parentDir -Force | Out-Null
}

function Invoke-BrowserScreenshot {
    param(
        [string]$BrowserPath,
        [string]$TargetUrl,
        [string]$DestPath,
        [int]$WaitMs,
        [int]$RenderBudgetMs,
        [bool]$UseHttp2
    )
    if (-not $BrowserPath) { return $false }
    if (Test-Path $DestPath) {
        Remove-Item -Path $DestPath -Force -ErrorAction SilentlyContinue
    }
    $http2Flag = if ($UseHttp2) { "" } else { "--disable-http2 " }
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $BrowserPath
    $psi.Arguments = "--headless=new --disable-gpu --no-first-run --disable-extensions ${http2Flag}--disable-blink-features=AutomationControlled --user-agent=`"$UserAgent`" --window-size=1366,900 --hide-scrollbars --virtual-time-budget=$RenderBudgetMs --screenshot=`"$DestPath`" `"$TargetUrl`""
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true

    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $psi
    $null = $proc.Start()
    $outTask = $proc.StandardOutput.ReadToEndAsync()
    $errTask = $proc.StandardError.ReadToEndAsync()
    if (-not $proc.WaitForExit($WaitMs)) {
        try { $proc.Kill() } catch {}
        return $false
    }
    $null = $outTask.Wait(1000)
    $null = $errTask.Wait(1000)
    return ((Test-Path $DestPath) -and ((Get-Item $DestPath).Length -ge 5000))
}

$useHttp2 = $AllowHttp2.IsPresent -or ($Url -match "vodafone\.com\.eg")
$ok = $false

if ($ChromeExe) {
    $ok = Invoke-BrowserScreenshot -BrowserPath $ChromeExe -TargetUrl $Url -DestPath $OutPath -WaitMs $TimeoutMs -RenderBudgetMs $BudgetMs -UseHttp2 $useHttp2
}
if (-not $ok -and $EdgeExe -and ($EdgeExe -ne $ChromeExe)) {
    $ok = Invoke-BrowserScreenshot -BrowserPath $EdgeExe -TargetUrl $Url -DestPath $OutPath -WaitMs $TimeoutMs -RenderBudgetMs $BudgetMs -UseHttp2 $useHttp2
}

if ($ok -and (Test-Path $OutPath) -and ((Get-Item $OutPath).Length -ge 5000)) {
    exit 0
}
exit 1
