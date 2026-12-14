$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'StartupRecovery.ps1')

function Assert($condition, [string]$message) {
    if (!$condition) { throw $message }
}

$path = 'C:\Program Files\WindowsApps\OpenAI.Codex_test__2p2nqsd0c76g0\app\ChatGPT.exe'
$package = @{ path = $path }
$sid = 'test-owner'
$session = 42
$script:ownerChecks = 0
function Invoke-CimMethod($InputObject, $MethodName) {
    Assert ($MethodName -eq 'GetOwnerSid') 'Expected a process owner query.'
    $script:ownerChecks++
    return @{ ReturnValue = 0; Sid = $InputObject.Owner }
}

$record = @{ SessionId = $session; ExecutablePath = $path; Owner = $sid; CommandLine = '"' + $path + '"' }
$orphan = @{ ProcessId=101; SessionId=$session; ExecutablePath=$null; CommandLine=$record.CommandLine + ' --type=utility' }
$unrelated = @{ ProcessId=102; SessionId=$session; ExecutablePath='C:\Other\ChatGPT.exe'; CommandLine='C:\Other\ChatGPT.exe' }
$otherSession = @{ ProcessId=103; SessionId=43; ExecutablePath=$path; CommandLine=$record.CommandLine }
$unreadable = @{ ProcessId=104; SessionId=$session; ExecutablePath=$null; CommandLine=$null }
Assert ($null -eq (Select-CodexMainProcess @($orphan,$unrelated,$otherSession) $session)) 'Helpers and unrelated processes should not block startup.'
Assert ((Select-CodexMainProcess @($orphan,$record) $session) -eq $record) 'An existing Codex main process should block startup.'
Assert ((Select-CodexMainProcess @($unreadable) $session) -eq $unreadable) 'An unreadable local process should conservatively block startup.'
Assert ($null -ne (Get-RecoveryArguments $record $package $session $sid)) 'An ordinary launch should qualify.'
foreach ($arg in @('--proxy-server=http://127.0.0.1:7897', '--proxy-server="http://127.0.0.1:7897"')) {
    $record.CommandLine = '"' + $path + '" ' + $arg
    Assert ((Get-RecoveryArguments $record $package $session $sid).ProxyPort -eq 7897) 'The proxy should survive relaunch.'
}
foreach ($arg in @('--remote-debugging-pipe', '--user-data-dir=C:\fixture', '--type=renderer',
        'codex://threads/test', '--proxy-server=http://example.test:7897',
        '--proxy-server=http://127.0.0.1:65536', '--proxy-server=http://127.0.0.1:0')) {
    $record.CommandLine = '"' + $path + '" ' + $arg
    Assert ($null -eq (Get-RecoveryArguments $record $package $session $sid)) "Unsupported argument should be skipped: $arg"
}
Assert ($script:ownerChecks -eq 3) 'Only supported arguments should reach the owner query.'
$record.CommandLine = '"' + $path + '"'
Assert ($null -eq (Get-RecoveryArguments $record $package ($session + 1) $sid)) 'Another Windows session should be skipped.'
Assert ($null -eq (Get-RecoveryArguments $record $package $session 'different-owner')) 'Another account should be skipped.'
Assert ($null -eq (Get-RecoveryArguments $record @{path='C:\Other\ChatGPT.exe'} $session $sid)) 'A different executable should be skipped.'

$sample = [pscustomobject]@{
    StartTime = [datetime]::UtcNow
    HasExited = $false
    MainWindowHandle = [IntPtr]::Zero
}
$sample | Add-Member -MemberType ScriptMethod -Name Refresh -Value {}
$ticks = $sample.StartTime.Ticks
Assert (Confirm-RecoveryCandidate $sample $ticks) 'A verified fresh process should qualify.'
Assert (!(Confirm-RecoveryCandidate $sample ($ticks - 1))) 'A reused process ID should be skipped.'
$sample.MainWindowHandle = [IntPtr]1
Assert (!(Confirm-RecoveryCandidate $sample $ticks)) 'A visible window should be left in place.'
$sample.MainWindowHandle = [IntPtr]::Zero
$sample.HasExited = $true
Assert (!(Confirm-RecoveryCandidate $sample $ticks)) 'An exited process should be skipped.'
$sample.HasExited = $false
$sample.StartTime = [datetime]::UtcNow.AddSeconds(-3)
Assert (!(Confirm-RecoveryCandidate $sample $sample.StartTime.Ticks)) 'A late request should be skipped.'

$sample | Add-Member -NotePropertyName ProcessName -NotePropertyValue 'ChatGPT'
$sample | Add-Member -NotePropertyName Id -NotePropertyValue 100
$sample | Add-Member -NotePropertyName Handle -NotePropertyValue ([IntPtr]1)
$sample | Add-Member -NotePropertyName Stopped -NotePropertyValue $false
$sample | Add-Member -MemberType ScriptMethod -Name Kill -Value { $this.Stopped = $true }
$record.ProcessId = $sample.Id
$sample.StartTime = [datetime]::UtcNow
$ticks = $sample.StartTime.Ticks
$other = @{ ProcessId=200; SessionId=$session; ExecutablePath=$path; CommandLine=$record.CommandLine }
Assert ($null -eq (Stop-UnshownCodex $sample $ticks @($record,$other) $package $session $sid)) 'Another main process should block recovery.'
Assert (!$sample.Stopped) 'The current process should be untouched.'
$other.CommandLine += ' --type=renderer'
$record.CommandLine += ' --proxy-server=http://127.0.0.1:7897'
$options = Stop-UnshownCodex $sample $ticks @($record,$other,$orphan) $package $session $sid
Assert ($sample.Stopped -and $options.ProxyPort -eq 7897) 'A fresh supported process should hand off its proxy.'
'Startup recovery checks passed.'
