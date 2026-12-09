# Run inside the lab Windows VM by vm.sh (LLNG-419). "status" prints the Evergreen WebView2
# runtime version; "install" runs Microsoft's bootstrapper silently (needs internet).
param([ValidateSet("status", "install")][string]$Action = "status")
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"  # the progress bar fails on an SSH console
$guid = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
function Get-WebView2Version {
    foreach ($root in "HKLM:\SOFTWARE\WOW6432Node", "HKLM:\SOFTWARE") {
        $key = "$root\Microsoft\EdgeUpdate\Clients\$guid"
        if (Test-Path $key) { return (Get-ItemProperty $key).pv }
    }
    return $null
}
if ($Action -eq "install") {
    $setup = Join-Path $HOME "MicrosoftEdgeWebview2Setup.exe"
    Invoke-WebRequest "https://go.microsoft.com/fwlink/p/?LinkId=2124703" -OutFile $setup
    $process = Start-Process -FilePath $setup -ArgumentList "/silent", "/install" -Wait -PassThru
    if ($process.ExitCode -ne 0) { Write-Output "WebView2 setup exit code: $($process.ExitCode)"; exit $process.ExitCode }
}
$version = Get-WebView2Version
if ($version) { Write-Output "WebView2 runtime: $version" } else { Write-Output "WebView2 runtime: not installed" }
