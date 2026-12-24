#define MyAppName "LANLauncherNG"
#ifndef MyAppVersion
  #define MyAppVersion "0.0.0-dev"
#endif
#ifndef PackageRoot
  #define PackageRoot "dist\\windows\\lanlauncher"
#endif
#define MyAppPublisher "LANLauncherNG"
; ADR-0006: the native window program starts the backend hidden and shows the UI;
; run.bat stays for a start with a console window (troubleshooting).
#define MyAppExeName "vendor\bin\windows-amd64\llng-window.exe"

[Setup]
AppId={{D2B0736A-8A7E-4FC1-B3C8-2C93EE34F4E1}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
SetupIconFile=..\..\..\src\frontend\assets\icons\lanlauncherng.ico
UninstallDisplayIcon={app}\app\src\frontend\assets\icons\lanlauncherng.ico
DefaultDirName={autopf}\LANLauncherNG
DefaultGroupName=LANLauncherNG
DisableProgramGroupPage=yes
OutputDir=..\..\..\dist\windows\installer
OutputBaseFilename=lanlauncherng-setup-{#MyAppVersion}
Compression=lzma
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[CustomMessages]
english.FirewallStatus=Adding Windows Firewall rules for LAN discovery, LAN party and game downloads...
german.FirewallStatus=Windows-Firewall-Regeln für LAN-Suche, LAN-Party und Spiele-Downloads werden eingetragen...
english.UninstallKeepData=Keep your data (settings, game library state, logs) in the program folder?%n%nYes: only the program is removed and your data stays.%nNo: the whole program folder is deleted, including your data.
german.UninstallKeepData=Ihre Daten (Einstellungen, Spielebibliothek-Status, Protokolle) im Programmordner behalten?%n%nJa: Nur das Programm wird entfernt, Ihre Daten bleiben erhalten.%nNein: Der gesamte Programmordner wird gelöscht, auch Ihre Daten.
english.UninstallStopping=Stopping LANLauncherNG...
german.UninstallStopping=LANLauncherNG wird beendet...

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#PackageRoot}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Dirs]
; Only mutable runtime state is writable by standard users; keep application files protected.
Name: "{app}\data"; Permissions: users-modify
Name: "{app}\config\resilio"; Permissions: users-modify

[Code]
procedure CopyOptionalInstallerAsset(const SourceName, DestPath: string);
var
  SourcePath: string;
  DestDir: string;
begin
  SourcePath := ExtractFilePath(ExpandConstant('{srcexe}')) + SourceName;
  if not FileExists(SourcePath) then begin
    Exit;
  end;

  DestDir := ExtractFileDir(ExpandConstant(DestPath));
  if DestDir <> '' then begin
    ForceDirectories(DestDir);
  end;

  if not CopyFile(SourcePath, ExpandConstant(DestPath), False) then begin
    RaiseException('Failed to copy optional asset: ' + SourceName);
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep <> ssPostInstall then begin
    Exit;
  end;

  // Allow local admins to drop their own Resilio binary, license, and presets
  // next to the installer so the setup can stage them into the install root.
  CopyOptionalInstallerAsset(
    'btsync.exe',
    '{app}\vendor\bin\windows-amd64\btsync.exe'
  );
  CopyOptionalInstallerAsset(
    'llng.btskey',
    '{app}\vendor\licenses\resilio\llng.btskey'
  );
  CopyOptionalInstallerAsset(
    'bootstrap.json',
    '{app}\config\optional-bootstrap.json'
  );
end;


var
  UninstallKeepData: Boolean;

function UninstallSwitchGiven(const Name: string): Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do begin
    if CompareText(ParamStr(I), '/' + Name) = 0 then begin
      Result := True;
    end;
  end;
end;

// Asked before anything is removed. A silent uninstall keeps the data unless the
// switch /DELETEDATA says otherwise.
function InitializeUninstall(): Boolean;
begin
  if UninstallSwitchGiven('DELETEDATA') then begin
    UninstallKeepData := False;
  end else begin
    UninstallKeepData :=
      SuppressibleMsgBox(ExpandConstant('{cm:UninstallKeepData}'), mbConfirmation, MB_YESNO, IDYES) = IDYES;
  end;
  Result := True;
end;

// Asks the launcher to shut down (so the sync programs are stopped cleanly), then ends whatever still
// runs from the program folder; open files would block the removal.
procedure StopLauncherProcesses();
var
  ResultCode: Integer;
  AppDir: string;
  Script: string;
begin
  AppDir := ExpandConstant('{app}');
  StringChangeEx(AppDir, '''', '''''', True);
  Script :=
    '$r=''' + AppDir + '''; ' +
    'try { $p=18080; $c=Get-Content -LiteralPath (Join-Path $r ''config\core.json'') -Raw | ConvertFrom-Json; ' +
    'if ($c.bind_port) { $p=[int]$c.bind_port }; ' +
    'Invoke-WebRequest -UseBasicParsing -TimeoutSec 20 (''http://127.0.0.1:'' + $p + ''/app/shutdown'') | Out-Null } catch {}; ' +
    'Start-Sleep -Seconds 6; ' +
    'Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($r, [System.StringComparison]::OrdinalIgnoreCase) } | ' +
    'ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }';
  Exec(
    ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
    '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command "' + Script + '"',
    '',
    SW_HIDE,
    ewWaitUntilTerminated,
    ResultCode
  );
end;

// Deletes everything in the program folder except the user's data and configuration.
procedure RemoveProgramFolderKeepingData(const Root: string);
var
  FindRec: TFindRec;
  Name: string;
begin
  if FindFirst(Root + '\*', FindRec) then begin
    try
      repeat
        Name := FindRec.Name;
        if (Name <> '.') and (Name <> '..') and (CompareText(Name, 'data') <> 0) and (CompareText(Name, 'config') <> 0) then begin
          if (FindRec.Attributes and FILE_ATTRIBUTE_DIRECTORY) <> 0 then begin
            DelTree(Root + '\' + Name, True, True, True);
          end else begin
            DeleteFile(Root + '\' + Name);
          end;
        end;
      until not FindNext(FindRec);
    finally
      FindClose(FindRec);
    end;
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  AppDir: string;
begin
  AppDir := ExpandConstant('{app}');
  if CurUninstallStep = usUninstall then begin
    UninstallProgressForm.StatusLabel.Caption := ExpandConstant('{cm:UninstallStopping}');
    StopLauncherProcesses();
  end;
  if CurUninstallStep = usPostUninstall then begin
    if UninstallKeepData then begin
      RemoveProgramFolderKeepingData(AppDir);
    end else begin
      DelTree(AppDir, True, True, True);
    end;
  end;
end;

[Icons]
Name: "{autoprograms}\LANLauncherNG"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\app\src\frontend\assets\icons\lanlauncherng.ico"
Name: "{autodesktop}\LANLauncherNG"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon; IconFilename: "{app}\app\src\frontend\assets\icons\lanlauncherng.ico"

[Run]
; Inbound rules named like the runtime check in src/core/platform/common/firewall.py (LLNG-355).
; Delete first so reinstalls and updates do not create duplicates.
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG UDP 28384"""; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""LANLauncherNG UDP 28384"" dir=in action=allow protocol=UDP localport=28384 profile=any"; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG TCP 28385"""; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""LANLauncherNG TCP 28385"" dir=in action=allow protocol=TCP localport=28385 profile=any"; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG UDP 4433"""; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""LANLauncherNG UDP 4433"" dir=in action=allow protocol=UDP localport=4433 profile=any"; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG UDP 20209"""; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG UDP 28386"""; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""LANLauncherNG UDP 28386"" dir=in action=allow protocol=UDP localport=28386 profile=any"; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG TCP 28387"""; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""LANLauncherNG TCP 28387"" dir=in action=allow protocol=TCP localport=28387 profile=any"; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
; The launcher listens with its bundled Python. A block rule Windows kept for it after a cancelled
; "allow access?" question would override the port rules above, so inbound rules for it are removed (LLNG-410).
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=all dir=in program=""{app}\vendor\bin\windows-amd64\python\python.exe"""; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=all dir=in program=""{app}\vendor\bin\windows-amd64\python\pythonw.exe"""; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
; Program rule so Windows does not ask on first start. Removing every inbound rule for the program first
; also drops the block rule Windows keeps after someone cancelled that prompt, which would override ours.
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=all dir=in program=""{app}\vendor\bin\windows-amd64\ouisync.exe"""; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=all dir=in program=""{app}\vendor\bin\windows-amd64\llng-share.exe"""; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""LANLauncherNG Share"" dir=in action=allow program=""{app}\vendor\bin\windows-amd64\llng-share.exe"" profile=any"; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
; Resilio Sync is a local drop-in (btsync.exe); trusted in advance so Windows does not ask (LLNG-412).
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=all dir=in program=""{app}\vendor\bin\windows-amd64\btsync.exe"""; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""LANLauncherNG Resilio Sync"" dir=in action=allow program=""{app}\vendor\bin\windows-amd64\btsync.exe"" profile=any"; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Description: "Start LANLauncherNG"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Shortcuts of the setup and any made later (the updater repoints old ones, users copy them).
Type: files; Name: "{commondesktop}\LANLauncherNG.lnk"
Type: files; Name: "{userdesktop}\LANLauncherNG.lnk"
Type: files; Name: "{commonprograms}\LANLauncherNG.lnk"
Type: files; Name: "{userprograms}\LANLauncherNG.lnk"

[UninstallRun]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=all dir=in program=""{app}\vendor\bin\windows-amd64\python\python.exe"""; Flags: runhidden; RunOnceId: "LLNGFirewallPython"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=all dir=in program=""{app}\vendor\bin\windows-amd64\python\pythonw.exe"""; Flags: runhidden; RunOnceId: "LLNGFirewallPythonw"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=all dir=in program=""{app}\vendor\bin\windows-amd64\llng-window.exe"""; Flags: runhidden; RunOnceId: "LLNGFirewallWindow"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=all dir=in program=""{app}\vendor\bin\windows-amd64\ouisync.exe"""; Flags: runhidden; RunOnceId: "LLNGFirewallOuisyncProgram"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=all dir=in program=""{app}\vendor\bin\windows-amd64\llng-share.exe"""; Flags: runhidden; RunOnceId: "LLNGFirewallShareProgram"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=all dir=in program=""{app}\vendor\bin\windows-amd64\btsync.exe"""; Flags: runhidden; RunOnceId: "LLNGFirewallResilioProgram"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG Resilio LAN Inbound Block Non-LAN"""; Flags: runhidden; RunOnceId: "LLNGFirewallResilioLanInbound"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG Resilio LAN Outbound Block Non-LAN"""; Flags: runhidden; RunOnceId: "LLNGFirewallResilioLanOutbound"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG Share LAN Inbound Block Non-LAN"""; Flags: runhidden; RunOnceId: "LLNGFirewallShareLanInbound"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG Ouisync LAN Inbound Block Non-LAN"""; Flags: runhidden; RunOnceId: "LLNGFirewallOuisyncLanInbound"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG Share LAN Outbound Block Non-LAN"""; Flags: runhidden; RunOnceId: "LLNGFirewallShareLanOutbound"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG Ouisync LAN Outbound Block Non-LAN"""; Flags: runhidden; RunOnceId: "LLNGFirewallOuisyncLanOutbound"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG UDP 28384"""; Flags: runhidden; RunOnceId: "LLNGFirewallUDP28384"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG TCP 28385"""; Flags: runhidden; RunOnceId: "LLNGFirewallTCP28385"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG TCP 28387"""; Flags: runhidden; RunOnceId: "LLNGFirewallTCP28387"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG UDP 20209"""; Flags: runhidden; RunOnceId: "LLNGFirewallUDP20209"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG UDP 4433"""; Flags: runhidden; RunOnceId: "LLNGFirewallUDP4433"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG UDP 28386"""; Flags: runhidden; RunOnceId: "LLNGFirewallUDP28386"
