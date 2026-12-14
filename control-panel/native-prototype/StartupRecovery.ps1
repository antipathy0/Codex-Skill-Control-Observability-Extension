function Get-SkillBarPython([ValidateSet('python.exe','pythonw.exe')][string]$Name) {
    $runtime = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../../runtime'))
    if ([IO.Directory]::Exists($runtime)) {
        $binary = Join-Path $runtime $Name
        if (![IO.File]::Exists($binary)) { throw "Missing bundled $Name. Reinstall Codex Skill Bar." }
        return $binary
    }
    Get-Command $Name -CommandType Application | Select-Object -First 1 -ExpandProperty Source
}

function Get-SkillBarState {
    if ([IO.Directory]::Exists((Join-Path $PSScriptRoot '../../runtime'))) {
        return Join-Path $env:USERPROFILE '.personal-skills/SkillBar'
    }
    [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../data'))
}

function Select-CodexMainProcess($records, [int]$sessionId) {
    $records | Where-Object {
        $_.SessionId -eq $sessionId -and $_.CommandLine -notmatch '\s--type=' -and
        (!$_.ExecutablePath -or $_.ExecutablePath -like '*\WindowsApps\OpenAI.Codex_*__2p2nqsd0c76g0\app\ChatGPT.exe')
    }
}

function Get-LocalCodexProcesses([int]$sessionId) {
    Get-CimInstance Win32_Process -Filter "Name='ChatGPT.exe' AND SessionId=$sessionId"
}

function Test-RunningCodex {
    $sessionId = (Get-Process -Id $PID).SessionId
    return [bool](Select-CodexMainProcess (Get-LocalCodexProcesses $sessionId) $sessionId)
}

function Get-StartupRecoveryPackageCheck($previous) {
    $packageScript = Join-Path $PSScriptRoot 'Get-HostPackage.ps1'
    $package = & $packageScript -RegistrationOnly | ConvertFrom-Json
    $ruleFiles = @(
        (Join-Path $PSScriptRoot 'compatibility.json'),
        (Join-Path (Get-SkillBarState) "native-mount/$($package.build).json")
    )
    $rules = $(foreach ($path in $ruleFiles) {
        $file = Get-Item -LiteralPath $path -ErrorAction SilentlyContinue
        if ($file) { '{0}:{1}' -f $file.LastWriteTimeUtc.Ticks,$file.Length } else { 'missing' }
    }) -join '|'
    if ($previous -and $package.fullName -eq $previous.Package.fullName -and
            $package.path -ieq $previous.Package.path -and $rules -eq $previous.Rules) {
        return $previous
    }

    $python = Get-SkillBarPython 'python.exe'
    if (!(Get-SkillBarPython 'pythonw.exe')) { return }
    $loader = Join-Path $PSScriptRoot 'loader.py'
    # The loader verifies the publisher signature as well as the mount rules.
    $output = & $python -X utf8 -B $loader --mount-status --expected-package $package.fullName
    if ($LASTEXITCODE -ne 0) { return }
    $status = $output | ConvertFrom-Json
    $confirmed = & $packageScript -RegistrationOnly | ConvertFrom-Json
    if ($confirmed.fullName -ne $package.fullName -or $confirmed.path -ine $package.path) { return }
    [pscustomobject]@{ Package = $package; Rules = $rules; Eligible = ($status.nativeEligible -eq $true -or $status.basicEligible -eq $true) }
}

function Get-RecoveryArguments($record, $package, [int]$sessionId, [string]$userSid) {
    if ($record.SessionId -ne $sessionId -or $record.ExecutablePath -ine $package.path -or
            !$record.CommandLine) { return }
    # Allow ordinary launches and the existing loopback proxy option. Deep links, alternate
    # profiles and other launch flags must stay with the original process.
    $exe = [regex]::Escape($package.path)
    if ($record.CommandLine -notmatch ('^\s*(?:"{0}"|{0})(?:\s+--proxy-server=(?:"http://127\.0\.0\.1:(\d{{1,5}})"|http://127\.0\.0\.1:(\d{{1,5}})))?\s*$' -f $exe)) {
        return
    }
    $specifiedPort = if ($Matches[1]) { $Matches[1] } else { $Matches[2] }
    $port = [int]$specifiedPort
    if ($specifiedPort -and ($port -lt 1 -or $port -gt 65535)) { return }
    $owner = Invoke-CimMethod -InputObject $record -MethodName GetOwnerSid
    if ($owner.ReturnValue -ne 0 -or $owner.Sid -ne $userSid) { return }
    [pscustomobject]@{ ProxyPort = $port }
}

function Confirm-RecoveryCandidate($candidate, [long]$startTicks) {
    $candidate.Refresh()
    $start = $candidate.StartTime.ToUniversalTime()
    $age = ([datetime]::UtcNow - $start).TotalMilliseconds
    return (!$candidate.HasExited -and $start.Ticks -eq $startTicks -and
        $age -ge 0 -and $age -lt 2500 -and $candidate.MainWindowHandle -eq [IntPtr]::Zero)
}

function Stop-UnshownCodex($candidate, [long]$startTicks, $records, $package, [int]$sessionId, [string]$userSid) {
    if ($candidate.ProcessName -ine 'ChatGPT' -or !(Confirm-RecoveryCandidate $candidate $startTicks)) { return }
    $record = $records | Where-Object ProcessId -eq $candidate.Id | Select-Object -First 1
    $options = Get-RecoveryArguments $record $package $sessionId $userSid
    if (!$options) { return }
    $others = @(Select-CodexMainProcess $records $sessionId | Where-Object ProcessId -ne $candidate.Id)
    if ($others.Count) { return }
    # Pin the original process object and recheck its age and window immediately before stopping it.
    $null = $candidate.Handle
    if (!(Confirm-RecoveryCandidate $candidate $startTicks)) { return }
    $candidate.Kill()
    return $options
}
