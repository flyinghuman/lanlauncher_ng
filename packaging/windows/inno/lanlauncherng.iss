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
english.InstallDokan=Install the Dokany 2.3 filesystem driver required for temporary Ouisync mounts (administrator approval required)
german.InstallDokan=Den Dokany-2.3-Dateisystemtreiber für temporäre Ouisync-Mounts installieren (Administratorbestätigung erforderlich)
english.DokanInstallStatus=Installing the Dokany filesystem driver...
german.DokanInstallStatus=Dokany-Dateisystemtreiber wird installiert...
english.FirewallStatus=Adding Windows Firewall rules for LAN discovery, LAN party and Ouisync...
german.FirewallStatus=Windows-Firewall-Regeln für LAN-Suche, LAN-Party und Ouisync werden eingetragen...
english.DokanInstallFailed=The Dokany driver could not be installed. Temporary Ouisync mounts will not work.
german.DokanInstallFailed=Der Dokany-Treiber konnte nicht installiert werden. Temporäre Ouisync-Mounts funktionieren dann nicht.

english.UninstallKeepData=Keep your data (settings, game library state, logs) in the program folder?%n%nYes: only the program is removed and your data stays.%nNo: the whole program folder is deleted, including your data.
german.UninstallKeepData=Ihre Daten (Einstellungen, Spielebibliothek-Status, Protokolle) im Programmordner behalten?%n%nJa: Nur das Programm wird entfernt, Ihre Daten bleiben erhalten.%nNein: Der gesamte Programmordner wird gelöscht, auch Ihre Daten.
english.UninstallRemoveDokan=Also uninstall the Dokany filesystem driver?%n%nOther programs may use it as well. Choose No if you are not sure.
german.UninstallRemoveDokan=Soll auch der Dokany-Dateisystemtreiber deinstalliert werden?%n%nAndere Programme können ihn ebenfalls nutzen. Wählen Sie Nein, wenn Sie unsicher sind.
english.UninstallStopping=Stopping LANLauncherNG...
german.UninstallStopping=LANLauncherNG wird beendet...
english.UninstallRemovingDokan=Uninstalling the Dokany filesystem driver...
german.UninstallRemovingDokan=Dokany-Dateisystemtreiber wird deinstalliert...

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "dokan"; Description: "{cm:InstallDokan}"; GroupDescription: "Ouisync"

[Files]
Source: "{#PackageRoot}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Dirs]
; Only mutable runtime state is writable by standard users; keep application files protected.
Name: "{app}\data"; Permissions: users-modify
Name: "{app}\config\resilio"; Permissions: users-modify

[Code]
var
  DokanRestartRequired: Boolean;

function NeedRestart(): Boolean;
begin
  Result := DokanRestartRequired;
end;

function IsDokanDriverInstalled(): Boolean;
begin
  Result := FileExists(ExpandConstant('{sys}\drivers\dokan2.sys'));
end;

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
var
  ResultCode: Integer;
  InstallerPath: string;
begin
  if CurStep <> ssPostInstall then begin
    Exit;
  end;

  if WizardIsTaskSelected('dokan') and not IsDokanDriverInstalled() then begin
    WizardForm.StatusLabel.Caption := ExpandConstant('{cm:DokanInstallStatus}');
    InstallerPath := ExpandConstant('{app}\vendor\bin\windows-amd64\Dokan_x64.msi');
    if not Exec(
      ExpandConstant('{sys}\msiexec.exe'),
      '/i "' + InstallerPath + '" /qn /norestart',
      '',
      SW_HIDE,
      ewWaitUntilTerminated,
      ResultCode
    ) then begin
      RaiseException(ExpandConstant('{cm:DokanInstallFailed}'));
    end;
    if (ResultCode <> 0) and (ResultCode <> 3010) and (ResultCode <> 1641) then begin
      RaiseException(ExpandConstant('{cm:DokanInstallFailed}'));
    end;
    if (ResultCode = 3010) or (ResultCode = 1641) then begin
      DokanRestartRequired := True;
    end;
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
  UninstallRemoveDokan: Boolean;
  UninstallRestartRequired: Boolean;

function UninstallNeedRestart(): Boolean;
begin
  Result := UninstallRestartRequired;
end;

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

// Both questions are asked before anything is removed. A silent uninstall keeps the
// data and leaves the driver alone (Dokany is shared with other programs) unless the
// switches /DELETEDATA and /REMOVEDOKAN say otherwise.
function InitializeUninstall(): Boolean;
begin
  if UninstallSwitchGiven('DELETEDATA') then begin
    UninstallKeepData := False;
  end else begin
    UninstallKeepData :=
      SuppressibleMsgBox(ExpandConstant('{cm:UninstallKeepData}'), mbConfirmation, MB_YESNO, IDYES) = IDYES;
  end;
  UninstallRemoveDokan := False;
  if IsDokanDriverInstalled() then begin
    if UninstallSwitchGiven('REMOVEDOKAN') then begin
      UninstallRemoveDokan := True;
    end else begin
      UninstallRemoveDokan :=
        SuppressibleMsgBox(ExpandConstant('{cm:UninstallRemoveDokan}'), mbConfirmation, MB_YESNO, IDNO) = IDYES;
    end;
  end;
  Result := True;
end;

// Asks the launcher to shut down (so Ouisync is stopped cleanly), then ends whatever still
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
  ResultCode: Integer;
  AppDir: string;
begin
  AppDir := ExpandConstant('{app}');
  if CurUninstallStep = usUninstall then begin
    UninstallProgressForm.StatusLabel.Caption := ExpandConstant('{cm:UninstallStopping}');
    StopLauncherProcesses();
    if UninstallRemoveDokan then begin
      UninstallProgressForm.StatusLabel.Caption := ExpandConstant('{cm:UninstallRemovingDokan}');
      // The package is still in the program folder at this point.
      Exec(
        ExpandConstant('{sys}\msiexec.exe'),
        '/x "' + AppDir + '\vendor\bin\windows-amd64\Dokan_x64.msi" /qn /norestart',
        '',
        SW_HIDE,
        ewWaitUntilTerminated,
        ResultCode
      );
      Log('Dokany uninstall exit code ' + IntToStr(ResultCode));
      // 3010/1641: removed, the driver goes after the next restart.
      if (ResultCode = 3010) or (ResultCode = 1641) then begin
        UninstallRestartRequired := True;
      end;
    end;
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
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG UDP 20209"""; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""LANLauncherNG UDP 20209"" dir=in action=allow protocol=UDP localport=20209 profile=any"; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG UDP 28386"""; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""LANLauncherNG UDP 28386"" dir=in action=allow protocol=UDP localport=28386 profile=any"; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
; The launcher listens with its bundled Python. A block rule Windows kept for it after a cancelled
; "allow access?" question would override the port rules above, so inbound rules for it are removed (LLNG-410).
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=all dir=in program=""{app}\vendor\bin\windows-amd64\python\python.exe"""; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=all dir=in program=""{app}\vendor\bin\windows-amd64\python\pythonw.exe"""; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
; Program rule so Windows does not ask on first start. Removing every inbound rule for the program first
; also drops the block rule Windows keeps after someone cancelled that prompt, which would override ours.
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=all dir=in program=""{app}\vendor\bin\windows-amd64\ouisync.exe"""; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""LANLauncherNG Ouisync"" dir=in action=allow program=""{app}\vendor\bin\windows-amd64\ouisync.exe"" profile=any"; Flags: runhidden; StatusMsg: "{cm:FirewallStatus}"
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
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=all dir=in program=""{app}\vendor\bin\windows-amd64\btsync.exe"""; Flags: runhidden; RunOnceId: "LLNGFirewallResilioProgram"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG Resilio LAN Inbound Block Non-LAN"""; Flags: runhidden; RunOnceId: "LLNGFirewallResilioLanInbound"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG Resilio LAN Outbound Block Non-LAN"""; Flags: runhidden; RunOnceId: "LLNGFirewallResilioLanOutbound"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG Ouisync LAN Inbound Block Non-LAN"""; Flags: runhidden; RunOnceId: "LLNGFirewallOuisyncLanInbound"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG Ouisync LAN Outbound Block Non-LAN"""; Flags: runhidden; RunOnceId: "LLNGFirewallOuisyncLanOutbound"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG UDP 28384"""; Flags: runhidden; RunOnceId: "LLNGFirewallUDP28384"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG TCP 28385"""; Flags: runhidden; RunOnceId: "LLNGFirewallTCP28385"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG UDP 20209"""; Flags: runhidden; RunOnceId: "LLNGFirewallUDP20209"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG UDP 28386"""; Flags: runhidden; RunOnceId: "LLNGFirewallUDP28386"
