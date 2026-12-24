param(
    [Parameter(Mandatory = $true)]
    [string]$ManifestPath,
    [Parameter(Mandatory = $true)]
    [string]$CurrentVersion,
    [Parameter(Mandatory = $true)]
    [string]$TargetVersion,
    [Parameter(Mandatory = $true)]
    [string]$SessionId,
    [Parameter(Mandatory = $true)]
    [string]$PayloadPath,
    [Parameter(Mandatory = $true)]
    [string]$PayloadSha256,
    [Parameter(Mandatory = $true)]
    [string]$InstallMode,
    [Parameter(Mandatory = $false)]
    [string]$InstallTargetPath = "",
    [Parameter(Mandatory = $false)]
    [string]$PreservePathsCsv = "data",
    [Parameter(Mandatory = $false)]
    [string]$HealthCheckType = "none",
    [Parameter(Mandatory = $false)]
    [string]$HealthCheckPath = "",
    [Parameter(Mandatory = $true)]
    [string]$RepoRoot,
    [Parameter(Mandatory = $false)]
    [switch]$ElevatedChild,
    [Parameter(Mandatory = $false)]
    [int]$ParentProcessId = 0
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)

$scriptPath = $PSCommandPath
$resolvedTargetPath = ""
$defaultJournalDir = Join-Path $RepoRoot "data/update"
$runtimeMetadataOutsideTarget = $false
$journalDir = ""
$stagingDir = ""
$backupRoot = ""
$backupDir = ""
$lockPath = ""
$journalPath = ""
$journalStepsPath = ""
$activeLockPath = ""
$finalExitCode = -1
$finalStatusMessage = ""
$externalSessionRoot = ""
$swapError = ""

function Set-RuntimePaths([string]$baseJournalDir) {
    $script:journalDir = $baseJournalDir
    $script:stagingDir = Join-Path $script:journalDir "staging\$SessionId"
    $script:backupRoot = Join-Path $script:journalDir "backup"
    $script:backupDir = Join-Path $script:backupRoot $SessionId
    $script:lockPath = Join-Path $script:journalDir "updater.lock"
    $script:journalPath = Join-Path $script:journalDir "last-run.json"
    $script:journalStepsPath = Join-Path $script:journalDir "session-$SessionId.json"
}

function Test-PathWithin([string]$childPath, [string]$parentPath) {
    if (-not $childPath -or -not $parentPath) {
        return $false
    }
    $childFull = [System.IO.Path]::GetFullPath($childPath).TrimEnd("\")
    $parentFull = [System.IO.Path]::GetFullPath($parentPath).TrimEnd("\")
    if (-not $childFull -or -not $parentFull) {
        return $false
    }
    if ($childFull.Equals($parentFull, [System.StringComparison]::OrdinalIgnoreCase)) {
        return $true
    }
    return $childFull.StartsWith(
        $parentFull + "\",
        [System.StringComparison]::OrdinalIgnoreCase
    )
}

function Promote-RuntimeMetadataToTarget([string]$targetPath) {
    if (-not $script:runtimeMetadataOutsideTarget) {
        return
    }
    if (-not $targetPath -or -not (Test-Path -LiteralPath $targetPath -PathType Container)) {
        return
    }

    $finalJournalDir = Join-Path $targetPath "data/update"
    New-Item -ItemType Directory -Path $finalJournalDir -Force | Out-Null
    $finalBackupDir = Join-Path (Join-Path $finalJournalDir "backup") $SessionId
    if (Test-Path -LiteralPath $script:backupDir) {
        if (Test-Path -LiteralPath $finalBackupDir) {
            Remove-Item -LiteralPath $finalBackupDir -Recurse -Force
        }
        Copy-Item -LiteralPath $script:backupDir -Destination $finalBackupDir -Recurse -Force
    }
    Set-RuntimePaths $finalJournalDir
    $script:runtimeMetadataOutsideTarget = $false
}

function Remove-StaleUpdaterStateFromBackup([string]$backupCurrentPath) {
    if (-not $backupCurrentPath -or -not (Test-Path -LiteralPath $backupCurrentPath -PathType Container)) {
        return
    }
    # Keep exactly one rollback snapshot. Older updater runtime state inside the
    # moved install root would otherwise recurse into the next preserved backup.
    $nestedUpdateDir = Join-Path $backupCurrentPath "data\update"
    if (Test-Path -LiteralPath $nestedUpdateDir) {
        Remove-Item -LiteralPath $nestedUpdateDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}

function Remove-MountLinks([string]$basePath) {
    # Dokan turns the Ouisync mount folder into a junction and can leave it behind after the
    # volume is gone. Copying "data" then fails and the update is rolled back (LLNG-452).
    # Only the links are removed, never anything behind them.
    if (-not $basePath) {
        return
    }
    $mounts = Join-Path $basePath "data/ouisync/mounts"
    try {
        $attributes = [System.IO.File]::GetAttributes($mounts)
    } catch {
        return
    }
    $links = @()
    if ($attributes -band [System.IO.FileAttributes]::ReparsePoint) {
        $links = @($mounts)
    } elseif ($attributes -band [System.IO.FileAttributes]::Directory) {
        $links = @([System.IO.Directory]::GetFileSystemEntries($mounts) | Where-Object {
            [System.IO.File]::GetAttributes($_) -band [System.IO.FileAttributes]::ReparsePoint
        })
    }
    foreach ($link in $links) {
        try {
            try {
                [System.IO.Directory]::Delete($link)
            } catch {
                [System.IO.File]::Delete($link)
            }
            Write-Output "[updater] removed mount link: $link"
        } catch {
            Write-Output "[updater] mount link not removed: $link $($_.Exception.Message)"
        }
    }
}

function Copy-PreservedPath([string]$fromPath, [string]$toPath, [string]$relativePath) {
    if (-not (Test-Path -LiteralPath $fromPath)) {
        return
    }
    $toParent = Split-Path -Path $toPath -Parent
    if ($toParent) {
        New-Item -ItemType Directory -Path $toParent -Force | Out-Null
    }
    if (Test-Path -LiteralPath $toPath) {
        Remove-Item -LiteralPath $toPath -Recurse -Force
    }
    Copy-Item -LiteralPath $fromPath -Destination $toPath -Recurse -Force
    if ($relativePath -ieq "data") {
        $copiedUpdateDir = Join-Path $toPath "update"
        if (Test-Path -LiteralPath $copiedUpdateDir) {
            Remove-Item -LiteralPath $copiedUpdateDir -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
}

function Get-LauncherProcesses([string]$targetPath) {
    # Everything still running from the program folder keeps Windows from renaming it: the
    # share or sync program, a second Python, the window program, and the WebView2
    # processes (installed elsewhere) that hold files below data\webview2.
    $prefix = [System.IO.Path]::GetFullPath($targetPath).TrimEnd("\") + "\"
    $webview = $prefix + "data\webview2"
    $ignoreCase = [System.StringComparison]::OrdinalIgnoreCase
    @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
        $_.ProcessId -ne $PID -and (
            ($_.ExecutablePath -and $_.ExecutablePath.StartsWith($prefix, $ignoreCase)) -or
            ($_.CommandLine -and $_.Name -ieq "msedgewebview2.exe" -and $_.CommandLine.IndexOf($webview, $ignoreCase) -ge 0))
    })
}

function Stop-LauncherProcesses([string]$targetPath, [int]$graceSeconds = 8) {
    # They get a moment to end by themselves, then they are ended.
    $deadline = [DateTime]::UtcNow.AddSeconds($graceSeconds)
    while ($true) {
        $running = @(Get-LauncherProcesses $targetPath)
        if ($running.Count -eq 0) {
            return
        }
        if ([DateTime]::UtcNow -ge $deadline) {
            foreach ($process in $running) {
                Write-Output "[updater] ending $($process.Name) ($($process.ProcessId))"
                Stop-Process -Id $process.ProcessId -Force -ErrorAction SilentlyContinue
            }
            Start-Sleep -Milliseconds 500
            return
        }
        Start-Sleep -Milliseconds 500
    }
}

function Move-Entry([string]$from, [string]$to, [int]$attempts = 10) {
    # .NET renames in one step or not at all. Virus scanners and the search index often
    # hold a file for a few seconds, so it is tried again.
    for ($attempt = 1; ; $attempt++) {
        try {
            if ([System.IO.Directory]::Exists($from)) {
                [System.IO.Directory]::Move($from, $to)
            } else {
                [System.IO.File]::Move($from, $to)
            }
            return
        } catch {
            if ($attempt -ge $attempts) {
                throw "$from is still in use: $($_.Exception.GetBaseException().Message)"
            }
            Start-Sleep -Seconds 1
        }
    }
}

function Move-Folder([string]$from, [string]$to, [int]$attempts = 10) {
    # Renames the folder; when the folder itself is held (an Explorer window, a console
    # standing in it), moves what is in it. Either all of it moves or none.
    $existed = Test-Path -LiteralPath $to
    if (-not $existed) {
        try {
            Move-Entry $from $to $attempts
            return
        } catch {
            Write-Output "[updater] folder is held, moving its contents: $from"
            New-Item -ItemType Directory -Path $to -Force | Out-Null
        }
    }
    $moved = @()
    try {
        foreach ($child in @(Get-ChildItem -LiteralPath $from -Force)) {
            Move-Entry $child.FullName (Join-Path $to $child.Name) $attempts
            $moved += $child.Name
        }
    } catch {
        foreach ($name in $moved) {
            Move-Entry (Join-Path $to $name) (Join-Path $from $name) $attempts
        }
        if (-not $existed) {
            Remove-Item -LiteralPath $to -Force -ErrorAction SilentlyContinue
        }
        throw
    }
    Remove-Item -LiteralPath $from -Force -ErrorAction SilentlyContinue
}

function Clear-Folder([string]$path) {
    # Removes a half installed version; a held folder stays behind, empty.
    if (-not (Test-Path -LiteralPath $path)) {
        return
    }
    try {
        Remove-Item -LiteralPath $path -Recurse -Force
    } catch {
        foreach ($child in @(Get-ChildItem -LiteralPath $path -Force -ErrorAction SilentlyContinue)) {
            Remove-Item -LiteralPath $child.FullName -Recurse -Force
        }
    }
}

function Wait-ForParentExit([int]$processId, [int]$timeoutSeconds = 120) {
    if ($processId -le 0) {
        return $true
    }

    $deadline = [DateTime]::UtcNow.AddSeconds($timeoutSeconds)
    while ([DateTime]::UtcNow -lt $deadline) {
        $parent = Get-Process -Id $processId -ErrorAction SilentlyContinue
        if ($null -eq $parent) {
            return $true
        }
        Start-Sleep -Milliseconds 250
    }
    return $false
}

function Set-TerminalExit([int]$exitCode, [string]$message) {
    $script:finalExitCode = $exitCode
    $script:finalStatusMessage = $message
}

function Write-Journal([string]$phase, [string]$status, [string]$detail = "") {
    $entry = @{
        platform = "windows"
        session_id = $SessionId
        phase = $phase
        status = $status
        detail = $detail
        current_version = $CurrentVersion
        target_version = $TargetVersion
        manifest_path = $ManifestPath
        payload_path = $PayloadPath
        payload_sha256 = $PayloadSha256
        install_mode = $InstallMode
        install_target_path = $InstallTargetPath
        resolved_target_path = $resolvedTargetPath
        preserve_paths_csv = $PreservePathsCsv
        health_check_type = $HealthCheckType
        health_check_path = $HealthCheckPath
        error = $script:swapError
        timestamp_utc = [DateTime]::UtcNow.ToString("o")
    }
    ($entry | ConvertTo-Json -Depth 6) | Set-Content -LiteralPath $journalPath -Encoding UTF8
    ($entry | ConvertTo-Json -Depth 6) | Set-Content -LiteralPath $journalStepsPath -Encoding UTF8
}

function Resolve-TargetPath([string]$rawTarget) {
    if (-not $rawTarget) {
        return ""
    }
    $candidate = $rawTarget
    if (-not [System.IO.Path]::IsPathRooted($candidate)) {
        $candidate = Join-Path $RepoRoot $candidate
    }
    return [System.IO.Path]::GetFullPath($candidate)
}

function Test-IsAdministrator {
    try {
        $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
        $principal = New-Object Security.Principal.WindowsPrincipal($identity)
        return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    } catch {
        return $false
    }
}

function Test-DirectoryWritable([string]$directoryPath) {
    try {
        if (-not (Test-Path -LiteralPath $directoryPath -PathType Container)) {
            New-Item -ItemType Directory -Path $directoryPath -Force | Out-Null
        }
        $probe = Join-Path $directoryPath ".llng-write-test-$([guid]::NewGuid().ToString('N')).tmp"
        [System.IO.File]::WriteAllText($probe, "probe", [System.Text.Encoding]::UTF8)
        Remove-Item -LiteralPath $probe -Force -ErrorAction SilentlyContinue
        return $true
    } catch {
        return $false
    }
}

function Test-RequiresElevation([string]$targetPath) {
    if (-not $targetPath) {
        return $false
    }
    if (Test-Path -LiteralPath $targetPath) {
        $parent = Split-Path -Path $targetPath -Parent
        if (-not $parent) {
            return $true
        }
        return -not (Test-DirectoryWritable $parent)
    }
    $parent = Split-Path -Path $targetPath -Parent
    if (-not $parent) {
        return $true
    }
    return -not (Test-DirectoryWritable $parent)
}

function ConvertTo-QuotedArgument([string]$value) {
    # One command line argument for powershell.exe: quoted when it holds a space
    # or a quote, with backslashes before a quote doubled (CommandLineToArgvW rules).
    if ($value -and $value -notmatch '[\s"]') {
        return $value
    }
    $escaped = [regex]::Replace($value, '(\\*)"', '$1$1\"')
    $escaped = [regex]::Replace($escaped, '(\\+)$', '$1$1')
    return '"' + $escaped + '"'
}

function Get-ElevatedArgumentLine {
    # Start-Process joins an argument array with spaces and quotes nothing, and it
    # refuses empty elements: "C:\Program Files\..." would arrive in pieces and an
    # empty health check path stopped the elevation before the UAC prompt. So the
    # line is built here, and parameters without a value are left out (the script
    # defaults cover them).
    $pairs = @(
        @("-ManifestPath", $ManifestPath),
        @("-CurrentVersion", $CurrentVersion),
        @("-TargetVersion", $TargetVersion),
        @("-SessionId", $SessionId),
        @("-PayloadPath", $PayloadPath),
        @("-PayloadSha256", $PayloadSha256),
        @("-InstallMode", $InstallMode),
        @("-InstallTargetPath", $InstallTargetPath),
        @("-PreservePathsCsv", $PreservePathsCsv),
        @("-HealthCheckType", $HealthCheckType),
        @("-HealthCheckPath", $HealthCheckPath),
        @("-RepoRoot", $RepoRoot),
        @("-ParentProcessId", [string]$ParentProcessId)
    )
    $parts = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", (ConvertTo-QuotedArgument $scriptPath))
    foreach ($pair in $pairs) {
        if ($pair[1]) {
            $parts += $pair[0]
            $parts += (ConvertTo-QuotedArgument $pair[1])
        }
    }
    $parts += "-ElevatedChild"
    return ($parts -join " ")
}

function Write-Step([string]$key) {
    # One line for the update window's log (LLNG-499); the window has the texts. The
    # elevated copy repeats nothing the unelevated one already said.
    if (-not $env:LLNG_UPDATE_WINDOW) { return }
    if ($ElevatedChild -and ($key -eq "start" -or $key -eq "verify")) { return }
    Write-Output "LLNG-STEP:$key"
}

function Invoke-ElevatedSelf {
    $window = $env:LLNG_UPDATER_EXE
    if (-not ($window -and (Test-Path -LiteralPath $window))) {
        $process = Start-Process -FilePath (Join-Path $PSHOME "powershell.exe") -ArgumentList (Get-ElevatedArgumentLine) -Verb RunAs -Wait -PassThru -WindowStyle Hidden
        return [int]$process.ExitCode
    }
    # The update window program asks for the administrator approval, so Windows names
    # "LLNG Updater" and not PowerShell (LLNG-499). It writes the elevated copy's output
    # into a log file, which is passed on here line by line.
    $log = Join-Path ([System.IO.Path]::GetTempPath()) "llng-updater-$SessionId.log"
    Set-Content -LiteralPath $log -Value "" -Encoding UTF8
    $arguments = "--elevated-run --log " + (ConvertTo-QuotedArgument $log) + " -- powershell " + (Get-ElevatedArgumentLine)
    $process = Start-Process -FilePath $window -ArgumentList $arguments -Verb RunAs -PassThru
    $read = 0L
    $pending = ""
    while ($true) {
        $finished = $process.WaitForExit(200)
        try {
            $stream = [System.IO.File]::Open($log, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
            try {
                [void]$stream.Seek($read, [System.IO.SeekOrigin]::Begin)
                $bytes = New-Object byte[] ($stream.Length - $read)
                $count = $stream.Read($bytes, 0, $bytes.Length)
                $read += $count
                $pending += [System.Text.Encoding]::UTF8.GetString($bytes, 0, $count)
            } finally {
                $stream.Dispose()
            }
        } catch {
            Start-Sleep -Milliseconds 100
        }
        while (($newline = $pending.IndexOf("`n")) -ge 0) {
            $line = $pending.Substring(0, $newline).TrimEnd("`r").TrimStart([char]0xFEFF)
            $pending = $pending.Substring($newline + 1)
            # Not Write-Output: the function result is the exit code.
            if ($line.Trim()) { [Console]::Out.WriteLine($line); [Console]::Out.Flush() }
        }
        if ($finished) {
            # One more read for what came after the last check.
            if ($pending.Trim()) { [Console]::Out.WriteLine($pending.Trim()); [Console]::Out.Flush() }
            break
        }
    }
    Remove-Item -LiteralPath $log -Force -ErrorAction SilentlyContinue
    return [int]$process.ExitCode
}

function Write-UnelevatedJournal([string]$phase, [string]$status, [string]$detail) {
    # Before the elevation this process may only write where the launcher account
    # can: the install's own data folder, not a folder next to the install root.
    try {
        Set-RuntimePaths $defaultJournalDir
        New-Item -ItemType Directory -Path $journalDir -Force | Out-Null
        Write-Journal -phase $phase -status $status -detail $detail
    } catch {
        Write-Output "[updater] journal not written: $($_.Exception.Message)"
    }
}

function Update-LauncherShortcuts([string]$targetPath) {
    # Installs older than the native window (ADR-0006) have shortcuts that start run.bat in
    # a console; point them at llng-window.exe. Best effort: a failure never fails the update.
    $window = Join-Path $targetPath "vendor\bin\windows-amd64\llng-window.exe"
    if (-not (Test-Path -LiteralPath $window)) {
        return
    }
    try {
        $shell = New-Object -ComObject WScript.Shell
        $folders = @(
            [Environment]::GetFolderPath("CommonPrograms"),
            [Environment]::GetFolderPath("Programs"),
            [Environment]::GetFolderPath("CommonDesktopDirectory"),
            [Environment]::GetFolderPath("Desktop")
        ) | Where-Object { $_ }
        foreach ($folder in $folders) {
            $link = Join-Path $folder "LANLauncherNG.lnk"
            if (-not (Test-Path -LiteralPath $link)) {
                continue
            }
            $shortcut = $shell.CreateShortcut($link)
            if ($shortcut.TargetPath -and ([System.IO.Path]::GetFileName($shortcut.TargetPath) -ieq "run.bat")) {
                $shortcut.TargetPath = $window
                $shortcut.WorkingDirectory = $targetPath
                $shortcut.Save()
                Write-Output "[updater] shortcut now starts the launcher window: $link"
            }
        }
    } catch {
        Write-Output "[updater] shortcut update skipped: $($_.Exception.Message)"
    }
}

function Repair-FirewallRules([string]$targetPath) {
    # LLNG-410: an update never touched the firewall, so installs from before the
    # setup created rules stayed without them. Same rules and names as the setup;
    # only with administrator rights, and never a reason for the update to fail.
    if (-not (Test-IsAdministrator)) {
        return
    }
    try {
        $netsh = Join-Path $env:SystemRoot "System32\netsh.exe"
        foreach ($rule in @(@("UDP", 28384), @("TCP", 28385), @("UDP", 4433), @("UDP", 28386))) {
            $name = "LANLauncherNG $($rule[0]) $($rule[1])"
            & $netsh advfirewall firewall delete rule "name=$name" | Out-Null
            & $netsh advfirewall firewall add rule "name=$name" dir=in action=allow "protocol=$($rule[0])" "localport=$($rule[1])" profile=any | Out-Null
        }
        # A block rule Windows kept for the launcher's Python would override the port rules.
        foreach ($exe in @("python.exe", "pythonw.exe")) {
            $program = Join-Path $targetPath "vendor\bin\windows-amd64\python\$exe"
            & $netsh advfirewall firewall delete rule name=all dir=in "program=$program" | Out-Null
        }
        # LLNG-412: allow the sync programs by program rule, like the setup, so Windows
        # does not ask about them. Resilio's btsync.exe is a local drop-in; the rule may
        # precede the file. Deleting first drops a block rule, which would win.
        foreach ($trusted in @(@("LANLauncherNG Share", "llng-share.exe"), @("LANLauncherNG Resilio Sync", "btsync.exe"))) {
            $program = Join-Path $targetPath "vendor\bin\windows-amd64\$($trusted[1])"
            & $netsh advfirewall firewall delete rule name=all dir=in "program=$program" | Out-Null
            & $netsh advfirewall firewall add rule "name=$($trusted[0])" dir=in action=allow "program=$program" profile=any | Out-Null
        }
    } catch {
        Write-Output "[updater] firewall rules not refreshed: $($_.Exception.Message)"
    }
}

function Restore-LauncherWriteAccess([string]$targetPath) {
    # The swapped-in folders inherit the read-only rights of their parent (under
    # "Program Files" that is read-only for users). The installer grants the Users
    # group modify rights on these two folders; without them the launcher cannot
    # write its database and logs after an elevated update.
    foreach ($relPath in @("data", "config\resilio")) {
        $path = Join-Path $targetPath $relPath
        if (-not (Test-Path -LiteralPath $path -PathType Container)) {
            continue
        }
        try {
            & icacls.exe $path /grant "*S-1-5-32-545:(OI)(CI)M" /Q | Out-Null
        } catch {
            Write-Output "[updater] write access not restored for ${relPath}: $($_.Exception.Message)"
        }
    }
}

function Resolve-StagedRoot([string]$extractedRoot) {
    $children = @(Get-ChildItem -LiteralPath $extractedRoot -Force)
    if ($children.Count -eq 1 -and $children[0].PSIsContainer) {
        return $children[0].FullName
    }
    return $extractedRoot
}

function Expand-PayloadToStaging([string]$sourcePayload, [string]$targetStagingDir) {
    if (Test-Path -LiteralPath $targetStagingDir) {
        Remove-Item -LiteralPath $targetStagingDir -Recurse -Force
    }
    New-Item -ItemType Directory -Path $targetStagingDir -Force | Out-Null

    $extractRoot = Join-Path $targetStagingDir "payload"
    New-Item -ItemType Directory -Path $extractRoot -Force | Out-Null

    if (Test-Path -LiteralPath $sourcePayload -PathType Container) {
        Copy-Item -LiteralPath $sourcePayload -Destination (Join-Path $extractRoot "content") -Recurse -Force
        return Resolve-StagedRoot (Join-Path $extractRoot "content")
    }

    # What gets unpacked is a copy whose checksum was checked again: the downloaded file
    # lies where the user can still replace it while this runs elevated.
    $package = Join-Path $targetStagingDir (Split-Path -Path $sourcePayload -Leaf)
    Copy-Item -LiteralPath $sourcePayload -Destination $package -Force
    if ((Get-FileHash -LiteralPath $package -Algorithm SHA256).Hash -ne $PayloadSha256) {
        throw "payload changed during the update"
    }
    $sourcePayload = $package

    $lower = $sourcePayload.ToLowerInvariant()
    if ($lower.EndsWith(".zip")) {
        Expand-Archive -Path $sourcePayload -DestinationPath $extractRoot -Force
        Remove-Item -LiteralPath $sourcePayload -Force
        return Resolve-StagedRoot $extractRoot
    }
    if ($lower.EndsWith(".tar") -or $lower.EndsWith(".tar.gz") -or $lower.EndsWith(".tgz")) {
        $tar = Get-Command tar.exe -ErrorAction SilentlyContinue
        if ($null -eq $tar) {
            throw "tar.exe not found for tar payload extraction"
        }
        & $tar.Source -xf $sourcePayload -C $extractRoot
        if ($LASTEXITCODE -ne 0) {
            throw "tar extraction failed with code $LASTEXITCODE"
        }
        Remove-Item -LiteralPath $sourcePayload -Force
        return Resolve-StagedRoot $extractRoot
    }
    throw "unsupported payload format for directory_swap: $sourcePayload"
}

function Test-NewVersionLoads([string]$basePath) {
    # A version that cannot even be loaded by its own Python is rolled back (LLNG-456).
    $python = Join-Path $basePath "vendor/bin/windows-amd64/python/python.exe"
    if (-not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath (Join-Path $basePath "app/src/core/main.py"))) {
        return $true
    }
    Push-Location -LiteralPath $basePath
    $previousPreference = $ErrorActionPreference
    $previousPath = $env:PYTHONPATH
    try {
        $ErrorActionPreference = "Continue"
        $env:PYTHONPATH = "app"
        # "$_" per record: Windows PowerShell would otherwise wrap stderr in its own error text.
        $output = @(& $python -B -c "import src.core.main" 2>&1 | ForEach-Object { "$_" })
        if ($LASTEXITCODE -eq 0) {
            return $true
        }
        $script:swapError = [string]($output | Where-Object { $_.Trim() } | Select-Object -Last 1)
        return $false
    } catch {
        $script:swapError = $_.Exception.Message
        return $false
    } finally {
        $ErrorActionPreference = $previousPreference
        $env:PYTHONPATH = $previousPath
        Pop-Location
    }
}

function Test-PostUpdateHealth([string]$basePath) {
    if (-not (Test-NewVersionLoads $basePath)) {
        return $false
    }
    if ($HealthCheckType -eq "none") {
        return $true
    }
    if ($HealthCheckType -eq "file_exists") {
        if (-not $HealthCheckPath) {
            return $false
        }
        $target = $HealthCheckPath
        if (-not [System.IO.Path]::IsPathRooted($target)) {
            $target = Join-Path $basePath $target
        }
        return (Test-Path -LiteralPath $target -PathType Leaf)
    }
    return $false
}

function Prune-BackupHistory([string]$root, [string]$keepSessionId) {
    if (-not (Test-Path -LiteralPath $root -PathType Container)) {
        return
    }
    $dirs = @(Get-ChildItem -LiteralPath $root -Directory | Sort-Object LastWriteTimeUtc -Descending)
    $kept = 0
    foreach ($dir in $dirs) {
        $hasCurrent = Test-Path -LiteralPath (Join-Path $dir.FullName "current") -PathType Container
        if ($dir.Name -eq $keepSessionId -and $hasCurrent) {
            $kept = 1
            continue
        }
        if ($hasCurrent -and $kept -lt 1) {
            $kept += 1
            continue
        }
        Remove-Item -LiteralPath $dir.FullName -Recurse -Force -ErrorAction SilentlyContinue
    }
}

Write-Output "[updater] start session=$SessionId current=$CurrentVersion target=$TargetVersion"
Write-Step "start"
Write-Step "verify"
if (-not (Test-Path -LiteralPath $ManifestPath)) {
    Write-Output "[updater] manifest missing: $ManifestPath"
    Set-TerminalExit 2 "update failed: manifest missing"
    exit 2
}
if (-not (Test-Path -LiteralPath $PayloadPath)) {
    Write-Output "[updater] payload missing: $PayloadPath"
    Set-TerminalExit 4 "update failed: payload missing"
    exit 4
}
$actualSha = (Get-FileHash -Path $PayloadPath -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actualSha -ne $PayloadSha256.ToLowerInvariant()) {
    Write-Output "[updater] payload checksum mismatch expected=$PayloadSha256 actual=$actualSha"
    Set-TerminalExit 5 "update failed: payload checksum mismatch"
    exit 5
}

if ($InstallMode -eq "directory_swap") {
    if (-not $InstallTargetPath) {
        Set-RuntimePaths $defaultJournalDir
        New-Item -ItemType Directory -Path $journalDir -Force | Out-Null
        Write-Journal -phase "swap" -status "failed" -detail "install_target_missing"
        Set-TerminalExit 8 "update failed: install target missing"
        exit 8
    }
    $resolvedTargetPath = Resolve-TargetPath $InstallTargetPath
    if (Test-PathWithin $defaultJournalDir $resolvedTargetPath) {
        $targetParent = Split-Path -Path $resolvedTargetPath -Parent
        if (-not $targetParent) {
            $targetParent = [System.IO.Path]::GetTempPath()
        }
        $externalJournalDir = Join-Path $targetParent ".llng-update-runtime\$SessionId\data\update"
        $externalSessionRoot = Join-Path $targetParent ".llng-update-runtime\$SessionId"
        Set-RuntimePaths $externalJournalDir
        $runtimeMetadataOutsideTarget = $true
    } else {
        Set-RuntimePaths $defaultJournalDir
    }
    $requiresElevation = Test-RequiresElevation $resolvedTargetPath
    if ($requiresElevation -and -not (Test-IsAdministrator)) {
        if ($ElevatedChild) {
            New-Item -ItemType Directory -Path $journalDir -Force | Out-Null
            Write-Journal -phase "elevate" -status "failed" -detail "elevated_child_not_admin"
            Set-TerminalExit 12 "update failed: elevated child has no administrator token"
            exit 12
        }
        Write-Output "[updater] requesting elevation for target: $resolvedTargetPath"
        Write-Step "elevate"
        $elevatedExit = -1
        try {
            $elevatedExit = Invoke-ElevatedSelf
        } catch {
            Write-Output "[updater] elevation failed: $($_.Exception.Message)"
            Write-UnelevatedJournal "elevate" "failed" "elevation_denied"
            Write-Output "[updater] update failed: elevation denied"
            if (-not $env:LLNG_UPDATE_WINDOW) { Start-Sleep -Seconds 10 }
            exit 12
        }
        if ($elevatedExit -eq 0) {
            # The elevated copy wrote the journal of the finished update itself.
            exit 0
        }
        $elevatedJournal = Join-Path $resolvedTargetPath "data\update\last-run.json"
        if (-not (Test-Path -LiteralPath $elevatedJournal)) {
            Write-UnelevatedJournal "elevate" "failed" "elevated_apply_failed"
        }
        exit $elevatedExit
    }
} else {
    Set-RuntimePaths $defaultJournalDir
}

New-Item -ItemType Directory -Path $journalDir -Force | Out-Null
if ($ElevatedChild) { Write-Step "elevated" }
if ($ParentProcessId -gt 0) {
    # Self-updates launched from the install root must wait until the app exits
    # or Windows will reject the directory rename during swap.
    Write-Output "[updater] waiting for parent process $ParentProcessId to exit"
    if (-not (Wait-ForParentExit -processId $ParentProcessId)) {
        Write-Journal -phase "handoff" -status "failed" -detail "parent_exit_timeout"
        Set-TerminalExit 13 "update failed: parent process did not exit in time"
        exit 13
    }
}

$lockStream = $null
try {
    $lockStream = [System.IO.File]::Open(
        $lockPath,
        [System.IO.FileMode]::CreateNew,
        [System.IO.FileAccess]::ReadWrite,
        [System.IO.FileShare]::None
    )
    $activeLockPath = $lockPath
} catch {
    Write-Output "[updater] install lock active: $lockPath"
    Write-Journal -phase "lock" -status "failed" -detail "lock_active"
    Set-TerminalExit 7 "update failed: another updater session is active"
    exit 7
}
Write-Journal -phase "lock" -status "ok" -detail "lock_acquired"

try {
    Write-Journal -phase "verify" -status "ok" -detail "payload_checksum_verified"
    Write-Step "stage"
    $stagedRoot = Expand-PayloadToStaging -sourcePayload $PayloadPath -targetStagingDir $stagingDir
    Write-Journal -phase "stage" -status "ok" -detail "payload_staged"

    New-Item -ItemType Directory -Path $backupDir -Force | Out-Null
    $backupCurrent = Join-Path $backupDir "current"
    $swapped = $false

    if ($InstallMode -eq "directory_swap") {
        if (-not $resolvedTargetPath) {
            $resolvedTargetPath = Resolve-TargetPath $InstallTargetPath
        }
        $targetParent = Split-Path -Path $resolvedTargetPath -Parent
        if ($targetParent) {
            New-Item -ItemType Directory -Path $targetParent -Force | Out-Null
        }

        Write-Step "swap"
        # Neither this script may stand in the folder it renames.
        Set-Location -LiteralPath ([System.IO.Path]::GetTempPath())
        [System.Environment]::CurrentDirectory = [System.IO.Path]::GetTempPath()
        if (Test-Path -LiteralPath $backupCurrent) {
            Remove-Item -LiteralPath $backupCurrent -Recurse -Force
        }
        Remove-MountLinks $resolvedTargetPath
        $backedUp = $false

        try {
            if (Test-Path -LiteralPath $resolvedTargetPath) {
                Stop-LauncherProcesses $resolvedTargetPath
                Move-Folder $resolvedTargetPath $backupCurrent
                $backedUp = $true
                Remove-StaleUpdaterStateFromBackup -backupCurrentPath $backupCurrent
            }
            Write-Journal -phase "backup" -status "ok" -detail "backup_created"
            Move-Folder $stagedRoot $resolvedTargetPath
            $swapped = $true

            $preservePaths = @()
            if ($PreservePathsCsv) {
                $preservePaths = $PreservePathsCsv.Split(",") | ForEach-Object { $_.Trim() } | Where-Object { $_ -and -not $_.StartsWith("/") -and -not $_.Contains("..") }
            }
            foreach ($relPath in $preservePaths) {
                if (-not (Test-Path -LiteralPath $backupCurrent)) {
                    break
                }
                $fromPath = Join-Path $backupCurrent $relPath
                if (-not (Test-Path -LiteralPath $fromPath)) {
                    continue
                }
                $toPath = Join-Path $resolvedTargetPath $relPath
                Copy-PreservedPath -fromPath $fromPath -toPath $toPath -relativePath $relPath
            }

            Restore-LauncherWriteAccess $resolvedTargetPath
            Update-LauncherShortcuts $resolvedTargetPath
            Repair-FirewallRules $resolvedTargetPath
            Write-Journal -phase "swap" -status "ok" -detail "directory_swap_complete"
            Write-Step "health"
            if (Test-PostUpdateHealth -basePath $resolvedTargetPath) {
                Write-Journal -phase "health" -status "ok" -detail "health_check_passed"
                try {
                    Promote-RuntimeMetadataToTarget $resolvedTargetPath
                } catch {
                    # The new version runs; only the copy of the old one could not be moved.
                    Write-Output "[updater] backup not moved: $($_.Exception.Message)"
                }
            } else {
                Write-Journal -phase "health" -status "failed" -detail "health_check_failed"
                Write-Step "rollback"
                # The new version may just have been started by the check.
                Stop-LauncherProcesses $resolvedTargetPath 0
                Clear-Folder $resolvedTargetPath
                if (Test-Path -LiteralPath $backupCurrent) {
                    Move-Folder $backupCurrent $resolvedTargetPath
                    Promote-RuntimeMetadataToTarget $resolvedTargetPath
                    Write-Journal -phase "rollback" -status "ok" -detail "rollback_complete_after_health"
                } else {
                    Promote-RuntimeMetadataToTarget $resolvedTargetPath
                    Write-Journal -phase "rollback" -status "failed" -detail "rollback_source_missing_after_health"
                }
                Set-TerminalExit 11 "update failed health check and rollback was applied"
                exit 11
            }
        } catch {
            # Kept in every later journal entry: without it a rollback names no cause.
            $swapError = "$($_.Exception.Message) (line $($_.InvocationInfo.ScriptLineNumber))"
            Write-Output "[updater] swap failed: $swapError"
            Write-Journal -phase "swap" -status "failed" -detail "directory_swap_failed"
            if (-not $backedUp -and (Test-Path -LiteralPath $resolvedTargetPath)) {
                # Nothing was touched: the installed version is complete where it was.
                Write-Step "blocked"
                $holders = @(Get-LauncherProcesses $resolvedTargetPath | ForEach-Object { "$($_.Name) ($($_.ProcessId))" })
                if ($holders.Count) {
                    Write-Output "[updater] failed: still running: $($holders -join ', ')"
                }
                Promote-RuntimeMetadataToTarget $resolvedTargetPath
                Write-Journal -phase "rollback" -status "ok" -detail "nothing_changed"
            } else {
                Write-Step "rollback"
                try {
                    # Everything in the target is new here; the old files are all in the backup.
                    Stop-LauncherProcesses $resolvedTargetPath 0
                    if ($backedUp) {
                        Clear-Folder $resolvedTargetPath
                    }
                    if (Test-Path -LiteralPath $backupCurrent) {
                        Move-Folder $backupCurrent $resolvedTargetPath
                        Promote-RuntimeMetadataToTarget $resolvedTargetPath
                        Write-Journal -phase "rollback" -status "ok" -detail "rollback_complete"
                    } else {
                        Promote-RuntimeMetadataToTarget $resolvedTargetPath
                        Write-Journal -phase "rollback" -status "failed" -detail "rollback_source_missing"
                    }
                } catch {
                    Write-Output "[updater] rollback failed, the previous version is in $($backupCurrent): $($_.Exception.Message)"
                    Write-Journal -phase "rollback" -status "failed" -detail "rollback_failed"
                }
            }
            Set-TerminalExit 10 "update failed during directory swap"
            exit 10
        }
    } else {
        Write-Journal -phase "backup" -status "ok" -detail "backup_skipped_noop"
        Start-Sleep -Milliseconds 300
        Write-Journal -phase "swap" -status "ok" -detail "swap_placeholder_complete"
    }

    Prune-BackupHistory -root $backupRoot -keepSessionId $SessionId
    Write-Journal -phase "apply" -status "ok" -detail "apply_complete"
    # Keep per-session snapshot for diagnostics, but clear last-run marker after success
    # so stale recovery hints are not triggered by old completed runs.
    Remove-Item -LiteralPath $journalPath -Force -ErrorAction SilentlyContinue
    Write-Output "[updater] update apply complete"
    Write-Step "done"
    Set-TerminalExit 0 "update completed successfully"
    exit 0
} catch {
    # One line instead of PowerShell's own error block; unpacking and the backup end here.
    $swapError = "$($_.Exception.Message) (line $($_.InvocationInfo.ScriptLineNumber))"
    Write-Output "[updater] update failed: $swapError"
    Write-Journal -phase "apply" -status "failed" -detail "apply_failed"
    Set-TerminalExit 10 "update failed"
    exit 10
} finally {
    if ($lockStream -ne $null) {
        $lockStream.Dispose()
    }
    if ($activeLockPath) {
        Remove-Item -LiteralPath $activeLockPath -Force -ErrorAction SilentlyContinue
    }
    if ($finalExitCode -eq 0 -and $externalSessionRoot -and (Test-Path -LiteralPath $externalSessionRoot)) {
        # Staging and the rollback copy now live in the install's data folder; the
        # working folder next to the install root used to stay behind after every update.
        Remove-Item -LiteralPath $externalSessionRoot -Recurse -Force -ErrorAction SilentlyContinue
        $externalRuntimeRoot = Split-Path -Path $externalSessionRoot -Parent
        if ($externalRuntimeRoot -and -not (Get-ChildItem -LiteralPath $externalRuntimeRoot -Force -ErrorAction SilentlyContinue)) {
            Remove-Item -LiteralPath $externalRuntimeRoot -Force -ErrorAction SilentlyContinue
        }
    }
    if ($ParentProcessId -gt 0 -and $finalExitCode -ge 0) {
        if ($finalStatusMessage) {
            Write-Output "[updater] $finalStatusMessage"
        }
        if (-not $env:LLNG_UPDATE_WINDOW) {
            Write-Output "[updater] this window will close in 10 seconds"
            Start-Sleep -Seconds 10
        }
    }
}
