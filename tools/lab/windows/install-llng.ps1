# Run inside the lab Windows VM by deploy.sh (LLNG-362).
$ErrorActionPreference = "Stop"
$setup = Join-Path $HOME "llng-setup.exe"
$log = Join-Path $HOME "llng-setup.log"
$process = Start-Process -FilePath $setup -Wait -PassThru -ArgumentList @(
    "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LANG=german",
    "/TASKS=desktopicon,dokan", "/LOG=`"$log`"")
Write-Output "setup exit code: $($process.ExitCode)"
if ($process.ExitCode -ne 0) { Get-Content $log -Tail 30; exit $process.ExitCode }
# Game folder of the lab player (the VM has only drive C:; the smoke test selects it).
New-Item -ItemType Directory -Path "C:\LAN" -Force | Out-Null
$app = Join-Path $env:ProgramFiles "LANLauncherNG"
# A logon task runs LLNG in the interactive desktop session, not in the SSH session.
$action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"$app\run.bat`"" -WorkingDirectory $app
$trigger = New-ScheduledTaskTrigger -AtLogOn -User "player"
$principal = New-ScheduledTaskPrincipal -UserId "player" -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries
Register-ScheduledTask -TaskName "LLNG lab" -Action $action -Trigger $trigger -Principal $principal `
    -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName "LLNG lab"
Write-Output "LLNG started"
