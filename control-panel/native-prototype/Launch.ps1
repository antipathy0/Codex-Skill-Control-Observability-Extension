param(
    [switch]$Probe,
    [switch]$PlainProbe,
    [switch]$MountStatus,
    [switch]$PrepareAutoMount,
    [switch]$AllowTestMessage,
    [switch]$RunAutoMount,
    [string]$ExpectedMountPackage,
    [switch]$Diagnostics,
    [string]$SchemaBaseline,
    [switch]$Candidate,
    [switch]$NameDraftCandidate,
    [switch]$Integrated,
    [switch]$Daily,
    [ValidateRange(1,600)][int]$Wait = 20,
    [ValidateRange(0,600)][int]$Hold = 8,
    [string]$Screenshot,
    [string]$ReopenThread,
    [ValidateRange(1,65535)][int]$ProxyPort,
    [switch]$Background,
    [switch]$ObserveSkills,
    [switch]$NoSkillAudit,
    [switch]$AfterStartupRecovery
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)

if ($SchemaBaseline -and !$Diagnostics) { throw '协议基线目录需要 -Diagnostics。' }
if ($AllowTestMessage -and !$PrepareAutoMount) { throw '自动发送只可通过隔离验收准备模式授权。' }
$mountCheck = $PrepareAutoMount -or $RunAutoMount
if ($AfterStartupRecovery -and (!$Daily -or $ReopenThread)) {
    throw '启动恢复需要日用模式。'
}
if (($MountStatus -or $mountCheck) -and
    (@($MountStatus, $PrepareAutoMount, $RunAutoMount).Where({ $_ }).Count -ne 1 -or
     $Diagnostics -or $Probe -or $PlainProbe -or $Candidate -or $Integrated -or $Daily -or
     $Screenshot -or $Background)) {
    throw '请选择一种独立挂载验收模式。'
}
if ([bool]$RunAutoMount -ne [bool]$ExpectedMountPackage) { throw '后台验收需要固定的 Windows 包标识。' }
if (($Diagnostics -and ($Probe -or $PlainProbe -or $Candidate -or $Integrated -or $Daily -or $Screenshot)) -or
    ($Probe -or $PlainProbe) -and ($Integrated -or $Daily -or $Candidate -or $Screenshot) -or
    ($Probe -and $PlainProbe) -or ($Daily -and $Candidate)) {
    throw '请选择一种启动模式。新版候选测试仅在隔离资料中运行。'
}
if ($NameDraftCandidate -and !($Candidate -and $Integrated)) {
    throw '按名称填入测试需要 -Candidate -Integrated。'
}
if (($ObserveSkills -or $NoSkillAudit) -and !$Daily) { throw 'Skill 事件采集开关需要 -Daily。' }
if ($ObserveSkills -and $NoSkillAudit) { throw '请选择一个 Skill 事件采集开关。' }
if ($ReopenThread -and (!$Daily -or $ReopenThread -notmatch '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$')) {
    throw '会话恢复只接受日常启动和有效的本地会话 ID。'
}

function Test-RunningCodex {
    return [bool](Get-Process -Name ChatGPT -ErrorAction SilentlyContinue)
}

function Request-CodexWindow {
    $explorer = Join-Path $env:SystemRoot 'explorer.exe'
    Start-Process -FilePath $explorer -ArgumentList 'shell:AppsFolder\OpenAI.Codex_2p2nqsd0c76g0!App' -WindowStyle Hidden
}

function Start-OrdinaryCodex($package) {
    $running = Test-RunningCodex
    if ($running -or (!$ProxyPort -and !$ReopenThread) -or !$package) {
        Request-CodexWindow
    } else {
        Start-CodexWithOptions $package
    }
    $sessionId = (Get-Process -Id $PID).SessionId
    $deadline = [DateTime]::UtcNow.AddSeconds(15)
    do {
        $window = Get-Process -Name ChatGPT -ErrorAction SilentlyContinue | Where-Object {
            $_.SessionId -eq $sessionId -and $_.MainWindowHandle -ne [IntPtr]::Zero -and
                $_.Path -like '*\WindowsApps\OpenAI.Codex_*__2p2nqsd0c76g0\app\ChatGPT.exe'
        } | Select-Object -First 1
        if ($window) {
            if ($running) { return 'activated' }
            return 'started'
        }
        Start-Sleep -Milliseconds 250
    } while ([DateTime]::UtcNow -lt $deadline)
    throw 'Windows 未能打开 Codex 主窗口。请从开始菜单打开 ChatGPT 查看启动错误。'
}

function Start-CodexWithOptions($package) {
    $launch = @{ PackageFamilyName = $package.family; AppId = 'App'; Command = $package.path
                 PreventBreakaway = $true }
    $options = @()
    if ($ProxyPort) { $options += "--proxy-server=http://127.0.0.1:$ProxyPort" }
    if ($ReopenThread) { $options += "codex://threads/$ReopenThread" }
    if ($options.Count) { $launch.Args = $options -join ' ' }
    $callerEnvironment = @(Get-ChildItem Env: | Where-Object Name -Match '^(CODEX_|OPENAI_|CHATGPT_)')
    try {
        foreach ($item in $callerEnvironment) {
            [Environment]::SetEnvironmentVariable($item.Name, $null, 'Process')
        }
        Invoke-CommandInDesktopPackage @launch | Out-Null
    } finally {
        foreach ($item in $callerEnvironment) {
            [Environment]::SetEnvironmentVariable($item.Name, $item.Value, 'Process')
        }
    }
}

function Get-MountStatus($package) {
    $python = Get-Command python.exe -CommandType Application | Select-Object -First 1 -ExpandProperty Source
    $loader = Join-Path $PSScriptRoot 'loader.py'
    $response = & $python -X utf8 -B $loader --mount-status --expected-package $package.fullName
    if ($LASTEXITCODE -ne 0) { throw '原生挂载状态核对失败。' }
    $response | ConvertFrom-Json
}

function Start-AutoMountCheck($package) {
    $powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $options = '-NoProfile -NonInteractive -File "{0}" -RunAutoMount -Wait 25 -ExpectedMountPackage "{1}"' -f $PSCommandPath,$package.fullName
    Start-Process -FilePath $powershell -ArgumentList $options -WindowStyle Hidden
}

function Write-Fallback($package, [string]$reason) {
    $client = Start-OrdinaryCodex $package
    @{ build = $package.build; state = 'fallback'; client = $client
       reason = $reason } | ConvertTo-Json -Compress
}

$mutex = $null
$locked = $false
$report = $null
$progressFile = $null
$recoveryPending = [bool]$AfterStartupRecovery
try {
    if ($Daily -or $mountCheck) {
        $lockName = if ($Daily) { 'Local\PersonalSkills.CodexLaunch' } else { 'Local\PersonalSkills.MountCheck' }
        $mutex = [Threading.Mutex]::new($false, $lockName)
        try { $locked = $mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $locked = $true }
        if (!$locked) {
            if ($Daily -and (Test-RunningCodex)) { Request-CodexWindow }
            '{"state":"launch-in-progress"}'
            exit 0
        }
    }
    try {
        $package = & (Join-Path $PSScriptRoot 'Get-HostPackage.ps1') | ConvertFrom-Json
    } catch {
        if ($Daily) {
            Write-Fallback $null '未能核对原生挂载条件，已使用 Windows 注册入口。'
            exit 0
        }
        throw
    }
    if ($RunAutoMount -and $package.fullName -ne $ExpectedMountPackage) { exit 2 }
    if ($MountStatus) {
        Get-MountStatus $package | ConvertTo-Json -Depth 6
        exit 0
    }
    if ($Diagnostics) {
        $diagnosticPython = Get-Command python.exe -CommandType Application | Select-Object -First 1 -ExpandProperty Source
        $options = @('-X','utf8','-B',(Join-Path $PSScriptRoot 'loader.py'),
                     '--diagnostics','--expected-package',$package.fullName)
        if ($SchemaBaseline) { $options += @('--schema-baseline', [IO.Path]::GetFullPath($SchemaBaseline)) }
        & $diagnosticPython @options
        exit $LASTEXITCODE
    }
    if ($Daily) {
        $capability = $null
        try {
            $registry = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'compatibility.json') -Raw | ConvertFrom-Json
            if ($registry.schema -eq 1 -and $registry.builds) {
                $capability = $registry.builds.PSObject.Properties[$package.build].Value
            }
        } catch {
            Write-Fallback $package '兼容性记录不可读。'
            exit 0
        }
        $auto = $null
        if ($null -eq $capability) {
            try { $auto = Get-MountStatus $package } catch { Write-Output $_.Exception.Message }
        }
        if (($capability.mount -isnot [bool] -or !$capability.mount) -and !$auto.nativeEligible) {
            Write-Fallback $package '此构建的原生工具栏待验收。'
            if ($auto.shouldProbe) {
                try { Start-AutoMountCheck $package } catch { Write-Output $_.Exception.Message }
            }
            exit 0
        }
        if ($AfterStartupRecovery) {
            '{"phase":"recovery-accepted"}'
            $drainDeadline = [datetime]::UtcNow.AddMilliseconds(600)
            while ((Test-RunningCodex) -and [datetime]::UtcNow -lt $drainDeadline) {
                Start-Sleep -Milliseconds 50
            }
        }
        if (Test-RunningCodex) {
            Write-Fallback $package '恢复已运行的 Codex 窗口。'
            exit 0
        }
    }

    $entry = Join-Path $PSScriptRoot 'loader.py'
    $pythonName = if ($Background -or $RunAutoMount) { 'pythonw.exe' } else { 'python.exe' }
    $report = Join-Path $env:TEMP ('personal-skills-native-report-' + [guid]::NewGuid().ToString('n') + '.json')
    $arguments = '-X utf8 -B "{0}" --wait {1} --hold {2} --report "{3}" --expected-package "{4}"' -f $entry,$Wait,$Hold,$report,$package.fullName
    $progressFile = [IO.Path]::ChangeExtension($report, 'progress')
    if ($Probe) { $arguments += ' --probe' }
    if ($PlainProbe) { $arguments += ' --plain-probe' }
    if ($PrepareAutoMount) { $arguments += ' --prepare-auto-mount' }
    if ($AllowTestMessage) { $arguments += ' --allow-test-message' }
    if ($RunAutoMount) { $arguments += ' --auto-mount' }
    if ($Candidate) { $arguments += ' --candidate' }
    if ($NameDraftCandidate) { $arguments += ' --name-draft-candidate' }
    if ($Integrated) { $arguments += ' --integrated' }
    if ($Integrated -or $Daily) { $arguments += ' --progress "{0}"' -f $progressFile }
    if ($Daily) { $arguments += ' --daily' }
    if ($ObserveSkills) { $arguments += ' --observe-skills' }
    if ($NoSkillAudit) { $arguments += ' --no-skill-audit' }
    if ($ReopenThread) { $arguments += ' --reopen-thread "{0}"' -f $ReopenThread }
    if ($ProxyPort -and !$mountCheck) { $arguments += ' --proxy-port {0}' -f $ProxyPort }
    if ($Screenshot) {
        $target = [IO.Path]::GetFullPath($Screenshot)
        if (Test-Path -LiteralPath $target) { throw '截图目标已存在。' }
        $arguments += ' --screenshot "{0}"' -f $target
    }

    try {
        $python = Get-Command $pythonName -CommandType Application | Select-Object -First 1 -ExpandProperty Source
        $launch = @{ PackageFamilyName = $package.family; AppId = 'App'
                     Command = $python; Args = $arguments; PreventBreakaway = $true }
        if ($Daily) { '{"phase":"worker-requested"}' }
        Invoke-CommandInDesktopPackage @launch | Out-Null
    } catch {
        if (!$Daily) { throw }
        Write-Fallback $package '原生加载器未能启动。'
        exit 0
    }
    $startupBudget = if ($AfterStartupRecovery) { 20 } else { 130 + $Wait + $Hold }
    $deadline = [DateTime]::UtcNow.AddSeconds($startupBudget)
    $previous = ''
    $fallback = $false
    $clientStarted = $false
    $loaderPid = $null
    while ([DateTime]::UtcNow -lt $deadline -or ($Daily -and $clientStarted)) {
        if (($Integrated -or $Daily) -and (Test-Path -LiteralPath $progressFile)) {
            $next = Get-Content -LiteralPath $progressFile -Raw -Encoding UTF8 -ErrorAction SilentlyContinue
            if ($next -and $next -ne $previous) {
                $previous = $next
                Write-Output $next
                $status = $next | ConvertFrom-Json
                if ($status.clientPid) {
                    $clientStarted = $true
                    $recoveryPending = $false
                }
                if ($status.loaderPid) { $loaderPid = $status.loaderPid }
                if ($Daily -and $status.phase -eq 'native-fallback' -and !$fallback -and !$status.nativeReady) {
                    Write-Fallback $package $status.reason
                    $fallback = $true
                }
            }
        }
        if (Test-Path -LiteralPath $report) {
            try {
                $result = Get-Content -LiteralPath $report -Raw -Encoding UTF8 | ConvertFrom-Json
            } catch {
                Start-Sleep -Milliseconds 150
                continue
            }
            if ($mountCheck -and $result.identity) {
                # Store package virtualization can reject a same-folder rename. Publish
                # from the ordinary launcher after validating the worker's receipt.
                $publisher = Get-Command python.exe -CommandType Application | Select-Object -First 1 -ExpandProperty Source
                & $publisher -X utf8 -B $entry --expected-package $package.fullName --finish-mount $report
                exit $LASTEXITCODE
            }
            $result | ConvertTo-Json -Depth 6
            if ($Daily) {
                if ($result.state -ne 'mounted' -and !$fallback -and !$clientStarted) {
                    $package = & (Join-Path $PSScriptRoot 'Get-HostPackage.ps1') | ConvertFrom-Json
                    Write-Fallback $package ([string]$result.reason)
                }
                exit 0
            }
            if ($RunAutoMount -and $result.state -eq 'mount-check-skipped') { exit 0 }
            if ($result.state -eq 'blocked') { exit 2 }
            if ($Probe -or ($PlainProbe -and $result.state -eq 'plain-window')) { exit 0 }
            if ($result.state -ne 'mounted' -or !$result.aboveComposer -or !$result.removed) { exit 2 }
            exit 0
        }
        if ($Daily -and $loaderPid -and !(Get-Process -Id $loaderPid -ErrorAction SilentlyContinue) -and
                !(Test-Path -LiteralPath $report)) {
            if (!$fallback) { Write-Fallback $package '原生加载器已退出。' }
            exit 0
        }
        Start-Sleep -Milliseconds 250
    }
    if ($Daily) {
        Write-Fallback $package '原生加载器未及时返回。'
        exit 0
    }
    throw '测试进程没有返回。'
} catch {
    if (!$recoveryPending) { throw }
    Write-Fallback $package '原生启动失败，已恢复普通 Codex。'
    exit 0
} finally {
    if ($report) {
        foreach ($owned in @($report, $progressFile, [IO.Path]::ChangeExtension($progressFile, 'tmp'))) {
            if (Test-Path -LiteralPath $owned -PathType Leaf) {
                Remove-Item -LiteralPath $owned -ErrorAction SilentlyContinue
            }
        }
    }
    if ($locked) { $mutex.ReleaseMutex() }
    if ($mutex) { $mutex.Dispose() }
}
