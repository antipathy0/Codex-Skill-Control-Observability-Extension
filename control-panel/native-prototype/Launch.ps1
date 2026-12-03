param(
    [switch]$Probe,
    [switch]$Integrated,
    [switch]$Daily,
    [ValidateRange(1,600)][int]$Wait = 20,
    [ValidateRange(0,600)][int]$Hold = 8,
    [string]$Screenshot,
    [string]$ReopenThread,
    [ValidateRange(1,65535)][int]$ProxyPort,
    [switch]$Background,
    [switch]$ObserveSkills
)
$ErrorActionPreference = 'Stop'
$package = Get-AppxPackage -Name OpenAI.Codex
if (!$package -or $package.Version.ToString() -ne '26.1120.6357.0') {
    throw '当前 Codex 版本不在本原型的测试范围。'
}
$entry = Join-Path $PSScriptRoot 'loader.py'
$pythonName = if ($Background) { 'pythonw.exe' } else { 'python.exe' }
$python = Get-Command $pythonName -CommandType Application | Select-Object -First 1 -ExpandProperty Source
$report = Join-Path $env:TEMP ('personal-skills-native-report-' + [guid]::NewGuid().ToString('n') + '.json')
$arguments = '-X utf8 -B "{0}" --wait {1} --hold {2} --report "{3}"' -f $entry,$Wait,$Hold,$report
if ($Probe -and ($Integrated -or $Daily)) { throw '请选择一种启动模式。' }
if ($Probe) { $arguments += ' --probe' }
$progressFile = [IO.Path]::ChangeExtension($report, 'progress')
if ($Integrated) { $arguments += ' --integrated' }
if ($Integrated -or $Daily) { $arguments += ' --progress "{0}"' -f $progressFile }
if ($Daily) {
    if (Get-Process -Name ChatGPT -ErrorAction SilentlyContinue) { throw '请先退出日常 Codex。' }
    $arguments += ' --daily'
}
if ($ObserveSkills) {
    if (!$Daily) { throw '日常 Skill 事件采集需要 -Daily。' }
    $arguments += ' --observe-skills'
}
if ($ReopenThread) {
    if (!$Daily -or $ReopenThread -notmatch '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$') {
        throw '会话恢复只接受日常启动和有效的本地会话 ID。'
    }
    $arguments += ' --reopen-thread "{0}"' -f $ReopenThread
}
if ($ProxyPort) { $arguments += ' --proxy-port {0}' -f $ProxyPort }
if ($Screenshot) {
    $target = [IO.Path]::GetFullPath($Screenshot)
    if (Test-Path -LiteralPath $target) { throw '截图目标已存在。' }
    $arguments += ' --screenshot "{0}"' -f $target
}
try {
    $launch = @{ PackageFamilyName = $package.PackageFamilyName; AppId = 'App'
                 Command = $python; Args = $arguments; PreventBreakaway = $true }
    Invoke-CommandInDesktopPackage @launch | Out-Null
    $deadline = if ($Daily) { [DateTime]::MaxValue } else { [DateTime]::UtcNow.AddSeconds(130 + $Wait + $Hold) }
    $previous = ''
    while ([DateTime]::UtcNow -lt $deadline) {
        if (($Integrated -or $Daily) -and (Test-Path -LiteralPath $progressFile)) {
            $next = Get-Content -LiteralPath $progressFile -Raw -Encoding UTF8 -ErrorAction SilentlyContinue
            if ($next -and $next -ne $previous) {
                $previous = $next
                Write-Output $next
            }
        }
        if (Test-Path -LiteralPath $report) {
            try {
                $result = Get-Content -LiteralPath $report -Raw -Encoding UTF8 | ConvertFrom-Json
            } catch {
                Start-Sleep -Milliseconds 150
                continue
            }
            $result | ConvertTo-Json -Depth 5
            if ($result.state -eq 'blocked' -or (!$Probe -and $result.state -ne 'mounted')) { exit 2 }
            if (!$Probe -and (!$result.aboveComposer -or !$result.removed)) { exit 2 }
            exit 0
        }
        Start-Sleep -Milliseconds 250
    }
    throw '测试进程没有返回。'
} finally {
    foreach ($owned in @($report, $progressFile, [IO.Path]::ChangeExtension($progressFile, 'tmp'))) {
        if (Test-Path -LiteralPath $owned -PathType Leaf) {
            Remove-Item -LiteralPath $owned -ErrorAction SilentlyContinue
        }
    }
}
