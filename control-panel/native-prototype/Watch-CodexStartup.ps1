param(
    [switch]$OnLogin,
    [switch]$Stop,
    [switch]$ObserveOnly,
    [ValidateRange(1,600)][int]$Seconds
)
$ErrorActionPreference = 'Stop'
if (!$OnLogin) { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) }

$stopName = 'Local\PersonalSkills.StopCodexWatcher'
if ($Stop) {
    try { $event = [Threading.EventWaitHandle]::OpenExisting($stopName) }
    catch [Threading.WaitHandleCannotBeOpenedException] { return }
    try { $null = $event.Set() } finally { $event.Dispose() }
    return
}

. (Join-Path $PSScriptRoot 'StartupRecovery.ps1')

function Test-LoginEnabled {
    $command = [Microsoft.Win32.Registry]::GetValue(
        'HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run','CodexSkillBar',$null)
    return $command -eq ('"' + $launcher + '" -WatchOnLogin') -and [IO.File]::Exists($launcher)
}

$watchLock = [Threading.Mutex]::new($false, 'Local\PersonalSkills.CodexWatcher')
$watching = $false
$stopEvent = $null
$launchLock = $null
$identity = $null
try {
    # Allow the previous version's watcher to notice the replaced launcher and exit.
    $waitMs = if ($OnLogin) { 5000 } else { 0 }
    try { $watching = $watchLock.WaitOne($waitMs) } catch [Threading.AbandonedMutexException] { $watching = $true }
    if (!$watching) { return }
    $stopEvent = [Threading.EventWaitHandle]::new($false, [Threading.EventResetMode]::ManualReset, $stopName)
    $launchLock = [Threading.Mutex]::new($false, 'Local\PersonalSkills.CodexLaunch')
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $sessionId = (Get-Process -Id $PID).SessionId
    $launcher = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../../dist/CodexSkillBar.exe'))
    if ($OnLogin -and !(Test-LoginEnabled)) { return }
    $initialWrite = [IO.File]::GetLastWriteTimeUtc($launcher)
    $nextLoginCheck = [datetime]::MinValue
    $startedWatching = [datetime]::UtcNow
    $previouslyRunning = $true  # Require an observed idle state. Never act on an existing session.
    $previousProcessIds = $null
    $parents = @()
    $allowAfter = [datetime]::MinValue
    $packageCheck = $null
    $readPackageAfter = [datetime]::MinValue
    $deadline = if ($Seconds) { $startedWatching.AddSeconds($Seconds) } else { [datetime]::MaxValue }
    '{"phase":"watcher-ready"}'
    do {
        if ($OnLogin -and [datetime]::UtcNow -ge $nextLoginCheck) {
            $nextLoginCheck = [datetime]::UtcNow.AddSeconds(2)
            if (!(Test-LoginEnabled) -or [IO.File]::GetLastWriteTimeUtc($launcher) -ne $initialWrite) { break }
        }
        $processes = [Diagnostics.Process]::GetProcessesByName('ChatGPT')
        try {
            $local = @($processes | Where-Object { $_.SessionId -eq $sessionId })
            $processIds = ($local.Id | Sort-Object) -join ','
            if ($processIds -cne $previousProcessIds) {
                $records = @(if ($local.Count) { Get-LocalCodexProcesses $sessionId | Where-Object ProcessId -In $local.Id })
                if ($records.Count -ne $local.Count) { continue }
                $parents = @(Select-CodexMainProcess $records $sessionId)
                $previousProcessIds = $processIds
            }
            if (!$parents.Count) {
                $becameIdle = $previouslyRunning
                $previouslyRunning = $false
                if (!$ObserveOnly -and ($becameIdle -or [datetime]::UtcNow -ge $readPackageAfter)) {
                    $readPackageAfter = [datetime]::UtcNow.AddSeconds(60)
                    $previousCheck = $packageCheck
                    try { $packageCheck = Get-StartupRecoveryPackageCheck $previousCheck } catch { $packageCheck = $null }
                    if ($packageCheck.Eligible -and ![object]::ReferenceEquals($packageCheck, $previousCheck)) {
                        '{"phase":"watcher-package-ready"}'
                    }
                }
                continue
            }
            if ($previouslyRunning) { continue }
            $previouslyRunning = $true
            if ([datetime]::UtcNow -lt $allowAfter) { continue }
            if ($parents.Count -ne 1) { continue }
            $process = $local | Where-Object Id -eq $parents[0].ProcessId | Select-Object -First 1
            if (!$process) { continue }
            $started = $process.StartTime.ToUniversalTime()
            if ($started -lt $startedWatching -or $process.MainWindowHandle -ne [IntPtr]::Zero) { continue }
            if ($ObserveOnly) {
                @{phase='watcher-observed'; pid=$process.Id; detectionMs=[int]([datetime]::UtcNow - $started).TotalMilliseconds} |
                    ConvertTo-Json -Compress
                continue
            }
            # Registration can change between the last idle poll and this launch.
            if (!$packageCheck -or $parents[0].ExecutablePath -ine $packageCheck.Package.path) {
                try { $packageCheck = Get-StartupRecoveryPackageCheck $null } catch { $packageCheck = $null }
            }
            $package = $packageCheck.Package
            if (!$packageCheck.Eligible -or $parents[0].ExecutablePath -ine $package.path -or
                    !(Test-Path -LiteralPath $launcher -PathType Leaf)) {
                '{"state":"recovery-skipped"}'
                continue
            }
            try { $free = $launchLock.WaitOne(0) } catch [Threading.AbandonedMutexException] { $free = $true }
            if (!$free) { continue }
            try {
                '{"phase":"watcher-requested"}'
                $freshRecords = Get-LocalCodexProcesses $sessionId
                $options = Stop-UnshownCodex $process $started.Ticks $freshRecords $package $sessionId $identity.User.Value
                if (!$options) {
                    '{"state":"recovery-skipped"}'
                    continue
                }
                @{phase='recovery-handoff'; elapsedMs=[int]([datetime]::UtcNow - $started).TotalMilliseconds} |
                    ConvertTo-Json -Compress
                $allowAfter = [datetime]::UtcNow.AddSeconds(30)
            } finally {
                $launchLock.ReleaseMutex()
            }
            $arguments = '-AfterStartupRecovery'
            if ($options.ProxyPort) { $arguments += " -ProxyPort $($options.ProxyPort)" }
            try {
                Start-Process -FilePath $launcher -ArgumentList $arguments -WindowStyle Hidden
            } catch {
                $explorer = Join-Path $env:SystemRoot 'explorer.exe'
                Start-Process -FilePath $explorer -ArgumentList 'shell:AppsFolder\OpenAI.Codex_2p2nqsd0c76g0!App' -WindowStyle Hidden
                '{"state":"fallback"}'
            }
        } catch [InvalidOperationException], [ComponentModel.Win32Exception], [Microsoft.Management.Infrastructure.CimException] {
            # A process may exit between enumeration and reading its properties.
        } finally {
            foreach ($process in $processes) { $process.Dispose() }
        }
    } while (!$stopEvent.WaitOne(200) -and [datetime]::UtcNow -lt $deadline)
    '{"phase":"watcher-stopped"}'
} finally {
    if ($identity) { $identity.Dispose() }
    if ($launchLock) { $launchLock.Dispose() }
    if ($stopEvent) { $stopEvent.Dispose() }
    if ($watching) { $watchLock.ReleaseMutex() }
    $watchLock.Dispose()
}
