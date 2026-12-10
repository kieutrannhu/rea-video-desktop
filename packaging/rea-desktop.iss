; Windows installer for rea-desktop (Inno Setup 6). Built by scripts/build_windows.ps1:
;   ISCC.exe /DAppVersion=<version> /DDistDir=<packaging\dist> packaging\rea-desktop.iss
; Per-user install (no administrator rights needed), Start menu + desktop shortcuts, uninstaller in
; Windows Settings > Apps. Installs the Microsoft Edge WebView2 Runtime first if the PC lacks it.
; User data (analyses, downloaded models) is kept on uninstall: it lives in %LOCALAPPDATA%\rea-desktop.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef DistDir
  #define DistDir "dist"
#endif

[Setup]
AppId={{6A1C1E62-4B0E-4E8B-9D0B-3F2C7C0D9E51}
AppName=rea-desktop
AppVersion={#AppVersion}
AppVerName=rea-desktop {#AppVersion}
AppPublisher=rea-desktop
DefaultDirName={autopf}\rea-desktop
DefaultGroupName=rea-desktop
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir={#DistDir}
OutputBaseFilename=rea-desktop-setup-{#AppVersion}-windows-x64
SetupIconFile=rea-desktop.ico
UninstallDisplayIcon={app}\rea-desktop.exe
UninstallDisplayName=rea-desktop
; ultra64 + 4 threads ran out of memory in the 32-bit compiler on 510 MB; max in a 64-bit helper works
Compression=lzma2/max
SolidCompression=yes
LZMAUseSeparateProcess=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
; Windows in Vietnamese gets the Vietnamese installer, any other language English (the first entry)
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "vi"; MessagesFile: "Vietnamese.isl"

[CustomMessages]
vi.DesktopIcon=Tạo biểu tượng ngoài màn hình Desktop
en.DesktopIcon=Create a desktop shortcut
vi.InstallingWebView2=Đang cài Microsoft Edge WebView2 Runtime (cần cho cửa sổ app)...
en.InstallingWebView2=Installing the Microsoft Edge WebView2 Runtime (needed by the app window)...
vi.WebView2Failed=Chưa cài được Microsoft Edge WebView2 Runtime. App vẫn được cài; khi mở, app sẽ chỉ chỗ tải về.
en.WebView2Failed=Could not install the Microsoft Edge WebView2 Runtime. The app is installed; it will show where to get it when opened.
vi.LaunchApp=Mở rea-desktop ngay
en.LaunchApp=Open rea-desktop now

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopIcon}"

[Files]
Source: "{#DistDir}\rea-desktop\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#DistDir}\MicrosoftEdgeWebview2Setup.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall; Check: NeedsWebView2

[Icons]
Name: "{autoprograms}\rea-desktop"; Filename: "{app}\rea-desktop.exe"
Name: "{autodesktop}\rea-desktop"; Filename: "{app}\rea-desktop.exe"; Tasks: desktopicon

[Run]
Filename: "{tmp}\MicrosoftEdgeWebview2Setup.exe"; Parameters: "/silent /install"; StatusMsg: "{cm:InstallingWebView2}"; Flags: waituntilterminated; Check: NeedsWebView2; AfterInstall: CheckWebView2
Filename: "{app}\rea-desktop.exe"; Description: "{cm:LaunchApp}"; Flags: nowait postinstall skipifsilent
; in-app update (core/update.py): silent install started by the app, which asks to be opened again
Filename: "{app}\rea-desktop.exe"; Flags: nowait; Check: IsRelaunch

[Code]
const
  WebView2Key = '{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';

function WebView2Version(): String;
var v: String;
begin
  Result := '';
  if RegQueryStringValue(HKLM, 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\' + WebView2Key, 'pv', v) and (v <> '') and (v <> '0.0.0.0') then
    Result := v
  else if RegQueryStringValue(HKCU, 'SOFTWARE\Microsoft\EdgeUpdate\Clients\' + WebView2Key, 'pv', v) and (v <> '') and (v <> '0.0.0.0') then
    Result := v;
end;

function IsRelaunch(): Boolean;
begin
  Result := WizardSilent() and (ExpandConstant('{param:relaunch|0}') = '1');
end;

function NeedsWebView2(): Boolean;
begin
  Result := WebView2Version() = '';
end;

procedure CheckWebView2();
begin
  if NeedsWebView2() then
    MsgBox(CustomMessage('WebView2Failed'), mbInformation, MB_OK);
end;
