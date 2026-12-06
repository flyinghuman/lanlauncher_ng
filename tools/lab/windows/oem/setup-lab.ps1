# Prepares the LLNG lab Windows base image (LLNG-362). Runs once at the end of setup.
$ErrorActionPreference = "Continue"

# The disk moves from the installer VM to the lab VM (different TPM), so BitLocker
# device encryption must never start.
reg add "HKLM\SYSTEM\CurrentControlSet\Control\BitLocker" /v PreventDeviceEncryption /t REG_DWORD /d 1 /f
manage-bde -off C:

# No sleep, hibernation or forced update reboots during tests.
powercfg /change standby-timeout-ac 0
powercfg /change monitor-timeout-ac 0
powercfg /hibernate off
reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU" /v NoAutoRebootWithLoggedOnUsers /t REG_DWORD /d 1 /f

# Permanent automatic logon: LLNG runs in the interactive session of the player account.
$winlogon = "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon"
Set-ItemProperty -Path $winlogon -Name AutoAdminLogon -Value "1"
Set-ItemProperty -Path $winlogon -Name DefaultUserName -Value "player"
Set-ItemProperty -Path $winlogon -Name DefaultPassword -Value "llng-lab"
Remove-ItemProperty -Path $winlogon -Name AutoLogonCount -ErrorAction SilentlyContinue

# OpenSSH server with key login for the lab tooling; PowerShell as the remote shell.
Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0
Set-Service -Name sshd -StartupType Automatic
Start-Service sshd
New-ItemProperty -Path "HKLM:\SOFTWARE\OpenSSH" -Name DefaultShell -PropertyType String -Force `
    -Value "C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
if (-not (Get-NetFirewallRule -Name "OpenSSH-Server-In-TCP" -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -Name "OpenSSH-Server-In-TCP" -DisplayName "OpenSSH Server (sshd)" `
        -Enabled True -Direction Inbound -Protocol TCP -LocalPort 22 -Action Allow
}
$keys = "C:\ProgramData\ssh\administrators_authorized_keys"
Copy-Item "C:\OEM\lab_ed25519.pub" $keys -Force
icacls $keys /inheritance:r /grant "*S-1-5-32-544:F" /grant "SYSTEM:F"

# The lab network is a LAN: mark every network private at each start, as players do.
$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -Command Get-NetConnectionProfile | Set-NetConnectionProfile -NetworkCategory Private"
$trigger = New-ScheduledTaskTrigger -AtStartup
Register-ScheduledTask -TaskName "LLNG lab private network" -Action $action -Trigger $trigger `
    -User "SYSTEM" -RunLevel Highest -Force
Get-NetConnectionProfile | Set-NetConnectionProfile -NetworkCategory Private

New-Item -ItemType File -Path "C:\OEM\lab-ready.txt" -Force
# Power off so the installer container ends and the disk can become the base image.
shutdown /s /t 30 /c "LLNG lab base image ready"
