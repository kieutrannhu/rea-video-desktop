# Build rea-desktop for Windows x64 and check the result on this machine.
#
#   powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1          # everything (~30-40 min)
#   powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1 -Quick   # skip the slow test suite
#
# Steps: uv + Python 3.12 environment, fast tests, (slow tests), ffmpeg (pinned gyan.dev release, SHA-256
# checked), PyInstaller onedir, self-checks of the packaged app, Inno Setup installer and its own check.
# Output: packaging\dist\rea-desktop-setup-<version>-windows-x64.exe and packaging\dist\build-report.txt
# (send build-report.txt back to the developer).
#
# This file is ASCII on purpose: Windows PowerShell 5.1 misreads UTF-8 files without a BOM.
param([switch]$Quick)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # Invoke-WebRequest is very slow with the progress bar on
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"

$FfmpegVersion = "8.1.1"
$FfmpegUrl = "https://github.com/GyanD/codexffmpeg/releases/download/$FfmpegVersion/ffmpeg-$FfmpegVersion-essentials_build.zip"
$FfmpegSha256 = "6f58ce889f59c311410f7d2b18895b33c03456463486f3b1ebc93d97a0f54541"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Build = Join-Path $Root "packaging\build"
$Dist = Join-Path $Root "packaging\dist"
New-Item -ItemType Directory -Force -Path $Build, $Dist | Out-Null
$Report = Join-Path $Dist "build-report.txt"
$Results = New-Object System.Collections.Generic.List[string]
"rea-desktop Windows build report  $(Get-Date -Format s)" | Set-Content -Encoding UTF8 $Report

function Log([string]$text) {
    Write-Host $text
    Add-Content -Encoding UTF8 -Path $Report -Value $text
}

# Run one step; record PASS / FAIL with the error, and keep going unless -Critical.
function Step([string]$name, [scriptblock]$body, [switch]$Critical) {
    Log ""
    Log "=== $name"
    $start = Get-Date
    try {
        & $body
        $secs = [int]((Get-Date) - $start).TotalSeconds
        $Results.Add("PASS  $name  (${secs}s)")
        Log "--- PASS ($secs s)"
    } catch {
        $secs = [int]((Get-Date) - $start).TotalSeconds
        $Results.Add("FAIL  $name  (${secs}s): $($_.Exception.Message)")
        Log "--- FAIL: $($_.Exception.Message)"
        if ($Critical) { Finish; exit 1 }
    }
}

# Run a native program, log its output, throw on a non-zero exit code.
function Run([string]$exe, [string[]]$argv, [int[]]$okCodes = @(0)) {
    Log "> $exe $($argv -join ' ')"
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"   # native stderr lines must not abort the script
    $out = & $exe @argv 2>&1 | ForEach-Object { "$_" }
    $code = $LASTEXITCODE
    $ErrorActionPreference = $prev
    $out | Select-Object -Last 60 | ForEach-Object { Log "  $_" }
    if ($okCodes -notcontains $code) { throw "$exe exited with code $code" }
    return $out
}

function Finish {
    Log ""
    Log "=== SUMMARY"
    $Results | ForEach-Object { Log $_ }
    Log ""
    Log "Report: $Report"
}

# ---- machine ------------------------------------------------------------------------------------------

Step "Machine" {
    $os = Get-CimInstance Win32_OperatingSystem
    Log "Windows: $($os.Caption) $($os.Version) build $($os.BuildNumber), $($env:PROCESSOR_ARCHITECTURE)"
    Log "Free space on $((Get-Item $Root).PSDrive.Name): $([int]((Get-PSDrive (Get-Item $Root).PSDrive.Name).Free / 1GB)) GB"
    Log "Project folder: $Root"
    $lp = (Get-ItemProperty "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" -ErrorAction SilentlyContinue).LongPathsEnabled
    Log "LongPathsEnabled: $lp"
    foreach ($k in @("HKLM:\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}",
                     "HKCU:\SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}")) {
        $v = (Get-ItemProperty $k -ErrorAction SilentlyContinue).pv
        if ($v) { Log "WebView2 Runtime: $v ($k)" }
    }
    if ($env:PROCESSOR_ARCHITECTURE -ne "AMD64") { throw "needs Windows x64" }
} -Critical

# ---- environment --------------------------------------------------------------------------------------

Step "uv and Python 3.12 environment" {
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        Log "uv not found: installing it from astral.sh (the official installer)"
        Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
        $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
    }
    Run "uv" @("--version") | Out-Null
    Run "uv" @("sync", "--frozen") | Out-Null
} -Critical

$Version = (& uv run python -c "import rea_desktop; print(rea_desktop.__version__)").Trim()
Log "rea-desktop version: $Version"

Step "Lint and type check" {
    Run "uv" @("run", "ruff", "check", ".") | Out-Null
    Run "uv" @("run", "pyright") | Out-Null
}

Step "Fast tests" {
    Run "uv" @("run", "pytest", "-q", "-p", "no:cacheprovider") | Out-Null
}

# ---- ffmpeg (needed by the slow tests and the package) -----------------------------------------------

$FfmpegDir = Join-Path $Build "ffmpeg-win"
Step "ffmpeg $FfmpegVersion (gyan.dev essentials, GPL)" {
    $zip = Join-Path $Build "ffmpeg-$FfmpegVersion-essentials_build.zip"
    if (-not (Test-Path $zip)) {
        Log "downloading $FfmpegUrl"
        Invoke-WebRequest -Uri $FfmpegUrl -OutFile $zip -UseBasicParsing
    }
    $hash = (Get-FileHash -Algorithm SHA256 $zip).Hash.ToLower()
    if ($hash -ne $FfmpegSha256) {
        Remove-Item $zip
        throw "ffmpeg zip checksum mismatch: $hash"
    }
    $tmp = Join-Path $Build "ffmpeg-unzip"
    if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
    Expand-Archive -Path $zip -DestinationPath $tmp
    $src = Join-Path $tmp "ffmpeg-$FfmpegVersion-essentials_build"
    if (Test-Path $FfmpegDir) { Remove-Item -Recurse -Force $FfmpegDir }
    New-Item -ItemType Directory -Force -Path (Join-Path $FfmpegDir "bin") | Out-Null
    Copy-Item (Join-Path $src "bin\ffmpeg.exe"), (Join-Path $src "bin\ffprobe.exe") (Join-Path $FfmpegDir "bin")
    Copy-Item (Join-Path $src "LICENSE") $FfmpegDir
    Remove-Item -Recurse -Force $tmp
    $v = Run (Join-Path $FfmpegDir "bin\ffmpeg.exe") @("-hide_banner", "-version")
    if (-not ($v -match "--enable-libx264")) { throw "this ffmpeg has no libx264" }
} -Critical
$env:REA_DESKTOP_FFMPEG = Join-Path $FfmpegDir "bin"

if (-not $Quick) {
    Step "Slow tests (real core, ~10 min)" {
        Run "uv" @("run", "pytest", "-m", "slow", "-q", "-p", "no:cacheprovider") | Out-Null
    }
}

# ---- package ------------------------------------------------------------------------------------------

$AppDir = Join-Path $Dist "rea-desktop"
$Gui = Join-Path $AppDir "rea-desktop.exe"
$Cli = Join-Path $AppDir "rea-desktop-cli.exe"

Step "PyInstaller package" {
    Run "uv" @("run", "python", "scripts/gen_third_party_notices.py") | Out-Null
    if (Test-Path $AppDir) { Remove-Item -Recurse -Force $AppDir }
    Run "uv" @("run", "pyinstaller", "packaging/rea-desktop.spec", "--noconfirm", "--clean",
               "--distpath", $Dist, "--workpath", (Join-Path $Build "pyinstaller"), "--log-level", "WARN") | Out-Null
    if (-not (Test-Path $Gui) -or -not (Test-Path $Cli)) { throw "rea-desktop.exe / rea-desktop-cli.exe missing" }
    $mb = [int]((Get-ChildItem -Recurse $AppDir | Measure-Object -Sum Length).Sum / 1MB)
    Log "package size: $mb MB"
} -Critical

# ---- self-checks of the packaged app (separate data folder, real model cache) -------------------------

# Clean environment: no dev ffmpeg, a minimal PATH, like an app started from the Start menu.
$CheckData = Join-Path $env:TEMP "rea-desktop-check"
if (Test-Path $CheckData) { Remove-Item -Recurse -Force $CheckData }
$env:REA_DESKTOP_DATA_DIR = $CheckData
Remove-Item Env:\REA_DESKTOP_FFMPEG
$SavedPath = $env:Path
$env:Path = "$env:SystemRoot\system32;$env:SystemRoot"

Step "Packaged: version and info (bundled ffmpeg found)" {
    Run $Cli @("--version") | Out-Null
    $info = (Run $Cli @("info")) -join "`n" | ConvertFrom-Json
    if (-not $info.ffmpeg_dir -or -not $info.ffmpeg_dir.StartsWith($AppDir)) {
        throw "ffmpeg not taken from the package: $($info.ffmpeg_dir)"
    }
}

Step "Packaged: analyze a video whose path has Vietnamese letters and spaces" {
    # "rea thu nghiem" with Vietnamese letters, built from code points to keep this file ASCII
    $vn = "rea th" + [char]0x1EED + " nghi" + [char]0x1EC7 + "m"
    $dir = Join-Path $env:TEMP $vn
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $video = Join-Path $dir ("video " + $vn + ".mp4")
    Copy-Item (Join-Path $Root "vendor\rea-video\docs\cases\videos\dual_role.mp4") $video
    $out = (Run $Cli @("analyze", $video, "--json")) -join "`n"
    $job = $out.Substring($out.IndexOf("{")) | ConvertFrom-Json
    Log "status=$($job.status) shots=$($job.shot_count) made=$($job.made_summary | ConvertTo-Json -Compress)"
    if ($job.status -ne "done") { throw "analysis ended as $($job.status): $($job.error_message)" }
}

# Visible console windows on screen (classic console host and Windows Terminal), by window handle.
Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;
public static class ConsoleWindows {
    delegate bool EnumProc(IntPtr h, IntPtr p);
    [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb, IntPtr p);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder s, int n);
    public static List<long> Visible() {
        var found = new List<long>();
        EnumWindows((h, p) => {
            if (IsWindowVisible(h)) {
                var sb = new StringBuilder(256);
                GetClassName(h, sb, 256);
                var c = sb.ToString();
                if (c == "ConsoleWindowClass" || c == "CASCADIA_HOSTING_WINDOW_CLASS") found.Add(h.ToInt64());
            }
            return true;
        }, IntPtr.Zero);
        return found;
    }
}
"@

Step "Packaged: no console window flashes during an analysis" {
    # Analyze again (force) from the window program, the way the app runs it, and look for any console
    # window that was not on screen before. Each ffmpeg call is short, so sample often.
    $vn = "rea th" + [char]0x1EED + " nghi" + [char]0x1EC7 + "m"
    $video = Join-Path (Join-Path $env:TEMP $vn) ("video " + $vn + ".mp4")
    $before = [ConsoleWindows]::Visible()
    $p = Start-Process -FilePath $Gui -ArgumentList @("analyze", "`"$video`"", "--force") -PassThru
    $null = $p.Handle   # keeps the exit code readable after the process ends
    $new = @{}; $ff = 0; $samples = 0
    $deadline = (Get-Date).AddMinutes(15)
    while (-not $p.HasExited) {
        if ((Get-Date) -gt $deadline) {
            # a frozen app that crashed shows an error dialog and waits forever: never hang the build
            Stop-Process -Id $p.Id -Force
            throw "analysis from the window program did not finish in 15 minutes (error dialog?)"
        }
        foreach ($h in [ConsoleWindows]::Visible()) { if ($before -notcontains $h) { $new[$h] = $true } }
        $ff += @(Get-Process -Name ffmpeg, ffprobe -ErrorAction SilentlyContinue).Count
        $samples++
        Start-Sleep -Milliseconds 50
    }
    $p.WaitForExit()
    Log "exit=$($p.ExitCode) samples=$samples ffmpeg/ffprobe seen=$ff new console windows=$($new.Count)"
    if ($p.ExitCode -ne 0) { throw "analysis from the window program failed (exit $($p.ExitCode))" }
    if ($ff -eq 0) { throw "never saw ffmpeg running: the check proves nothing" }
    if ($new.Count -gt 0) { throw "$($new.Count) console windows appeared" }
}

Step "Packaged: MCP over stdio (Claude Desktop's way), analyze + review" {
    $env:Path = $SavedPath
    $env:REA_DESKTOP_TEST_EXE = $Cli
    Run "uv" @("run", "pytest", "-m", "slow", "-q", "-p", "no:cacheprovider", "tests/adapters/test_mcp_e2e.py") | Out-Null
    Remove-Item Env:\REA_DESKTOP_TEST_EXE
    $env:Path = "$env:SystemRoot\system32;$env:SystemRoot"
}

Step "Packaged: window starts and serves only on 127.0.0.1" {
    $p = Start-Process -FilePath $Gui -PassThru
    try {
        $listen = $null
        for ($i = 0; $i -lt 40 -and -not $listen; $i++) {
            Start-Sleep -Milliseconds 500
            if ($p.HasExited) { throw "rea-desktop.exe exited with code $($p.ExitCode) (WebView2 missing?)" }
            $listen = Get-NetTCPConnection -State Listen -OwningProcess $p.Id -ErrorAction SilentlyContinue
        }
        if (-not $listen) { throw "no web server after 20 s" }
        $listen | ForEach-Object { Log "listening on $($_.LocalAddress):$($_.LocalPort)" }
        if (@($listen | Where-Object { $_.LocalAddress -ne "127.0.0.1" }).Count -gt 0) { throw "listens beyond 127.0.0.1" }
        $title = ""
        for ($i = 0; $i -lt 40 -and $title -ne "rea-desktop"; $i++) {
            Start-Sleep -Milliseconds 500
            $title = (Get-Process -Id $p.Id).MainWindowTitle
        }
        Log "window title: '$title'"
        if ($title -ne "rea-desktop") { throw "no window titled rea-desktop" }
    } finally {
        if (-not $p.HasExited) { Stop-Process -Id $p.Id -Force }
    }
}

$env:Path = $SavedPath
Remove-Item Env:\REA_DESKTOP_DATA_DIR

# ---- installer ----------------------------------------------------------------------------------------

$InnoVersion = "6.7.4"
$InnoUrl = "https://github.com/jrsoftware/issrc/releases/download/is-6_7_4/innosetup-$InnoVersion.exe"
$InnoSha256 = "a549929319f9120716677c685535ca4671e4b937b5fdc87e2585f32d8eb30e8c"
$WebView2Url = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"   # Microsoft's Evergreen Bootstrapper
$Setup = Join-Path $Dist "rea-desktop-setup-$Version-windows-x64.exe"

Step "WebView2 bootstrapper (Microsoft signature checked)" {
    $wv = Join-Path $Dist "MicrosoftEdgeWebview2Setup.exe"
    Invoke-WebRequest -Uri $WebView2Url -OutFile $wv -UseBasicParsing
    $sig = Get-AuthenticodeSignature $wv
    Log "signature: $($sig.Status) $($sig.SignerCertificate.Subject)"
    if ($sig.Status -ne "Valid" -or $sig.SignerCertificate.Subject -notmatch "O=Microsoft Corporation") {
        Remove-Item $wv
        throw "WebView2 bootstrapper is not validly signed by Microsoft"
    }
} -Critical

Step "Inno Setup $InnoVersion and the installer" {
    $iscc = Join-Path $Build "innosetup\ISCC.exe"
    if (-not (Test-Path $iscc)) {
        $exe = Join-Path $Build "innosetup-$InnoVersion.exe"
        if (-not (Test-Path $exe)) { Invoke-WebRequest -Uri $InnoUrl -OutFile $exe -UseBasicParsing }
        $hash = (Get-FileHash -Algorithm SHA256 $exe).Hash.ToLower()
        if ($hash -ne $InnoSha256) { Remove-Item $exe; throw "Inno Setup checksum mismatch: $hash" }
        # install into packaging\build for this user only (no administrator rights)
        $p = Start-Process -FilePath $exe -Wait -PassThru -ArgumentList @(
            "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER",
            "/DIR=`"$(Join-Path $Build 'innosetup')`"")
        if (-not (Test-Path $iscc)) { throw "Inno Setup install failed (exit $($p.ExitCode))" }
    }
    if (Test-Path $Setup) { Remove-Item $Setup }
    Run $iscc @("/Q", "/DAppVersion=$Version", "/DDistDir=$Dist", (Join-Path $Root "packaging\rea-desktop.iss")) | Out-Null
    if (-not (Test-Path $Setup)) { throw "installer not produced" }
    Log "$Setup  $([int]((Get-Item $Setup).Length / 1MB)) MB"
} -Critical

Step "Installer: silent install, run, uninstall" {
    $dir = Join-Path $env:TEMP "rea-desktop-install-check"
    if (Test-Path $dir) { Remove-Item -Recurse -Force $dir }
    $p = Start-Process -FilePath $Setup -Wait -PassThru -ArgumentList @(
        "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/DIR=`"$dir`"", "/LOG=`"$(Join-Path $Dist 'install.log')`"")
    if ($p.ExitCode -ne 0) { throw "setup exited with code $($p.ExitCode)" }
    $installedCli = Join-Path $dir "rea-desktop-cli.exe"
    if (-not (Test-Path (Join-Path $dir "rea-desktop.exe"))) { throw "rea-desktop.exe not installed" }
    $startMenu = Join-Path ([Environment]::GetFolderPath("Programs")) "rea-desktop.lnk"
    Log "Start menu shortcut: $(Test-Path $startMenu)"
    if (-not (Test-Path $startMenu)) { throw "no Start menu shortcut" }
    Run $installedCli @("--version") | Out-Null
    $uninst = Get-ChildItem $dir -Filter "unins*.exe" | Select-Object -First 1
    $p = Start-Process -FilePath $uninst.FullName -Wait -PassThru -ArgumentList @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART")
    Start-Sleep -Seconds 3   # the uninstaller finishes in a copy of itself
    Log "uninstall exit=$($p.ExitCode); app left behind: $(Test-Path (Join-Path $dir 'rea-desktop.exe'))"
    if (Test-Path (Join-Path $dir "rea-desktop.exe")) { throw "uninstall left the app in place" }
}

Finish
if (@($Results | Where-Object { $_.StartsWith("FAIL") }).Count -gt 0) { exit 1 }
