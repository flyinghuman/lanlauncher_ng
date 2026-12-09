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

[UninstallRun]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=all dir=in program=""{app}\vendor\bin\windows-amd64\ouisync.exe"""; Flags: runhidden; RunOnceId: "LLNGFirewallOuisyncProgram"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=all dir=in program=""{app}\vendor\bin\windows-amd64\btsync.exe"""; Flags: runhidden; RunOnceId: "LLNGFirewallResilioProgram"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG UDP 28384"""; Flags: runhidden; RunOnceId: "LLNGFirewallUDP28384"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG TCP 28385"""; Flags: runhidden; RunOnceId: "LLNGFirewallTCP28385"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG UDP 20209"""; Flags: runhidden; RunOnceId: "LLNGFirewallUDP20209"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""LANLauncherNG UDP 28386"""; Flags: runhidden; RunOnceId: "LLNGFirewallUDP28386"
