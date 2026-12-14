param(
    [Parameter(Mandatory)][string]$Shortcut,
    [ValidateRange(1,65535)][int]$ProxyPort,
    [switch]$Restore,
    [switch]$Check
)
$ErrorActionPreference = 'Stop'
if ($Restore -and $Check) { throw '请分别运行检查或恢复。' }
$item = Get-Item -LiteralPath $Shortcut
if ($item.PSIsContainer -or $item.Extension -ne '.lnk' -or
        ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw '请选择已有的 ChatGPT .lnk 快捷方式。'
}
$path = $item.FullName
$backup = $path + '.personal-skills-original'
$previous = $path + '.personal-skills-previous'
$legacyLauncher = Join-Path $PSScriptRoot 'LaunchBackground.pyw'
$launcher = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../../dist/CodexSkillBar.exe'))
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($path)
$oldExe = $link.TargetPath -ieq [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../../dist/PersonalSkillsLauncher.exe'))
$attached = $oldExe -or $link.TargetPath -ieq $launcher
if (!$ProxyPort -and $oldExe -and $link.Arguments -match '^-ProxyPort (\d{1,5})$') { $ProxyPort = [int]$Matches[1] }
$legacyPattern = '^"' + [regex]::Escape($legacyLauncher) + '"(?:\s+-ProxyPort\s+(\d{1,5}))?$'
$legacy = ([IO.Path]::GetFileName($link.TargetPath)) -ieq 'pythonw.exe' -and $link.Arguments -match $legacyPattern
if (!$ProxyPort -and $legacy -and $Matches[1]) { $ProxyPort = [int]$Matches[1] }
$storeExe = $link.TargetPath -match '(?i)\\WindowsApps\\OpenAI\.Codex_[^\\]+__2p2nqsd0c76g0\\app\\ChatGPT\.exe$'
$storeLink = ([IO.Path]::GetFileName($link.TargetPath)) -ieq 'explorer.exe' -and
    $link.Arguments -eq 'shell:AppsFolder\OpenAI.Codex_2p2nqsd0c76g0!App'

if ($Check) {
    [pscustomobject]@{ shortcut = $path; eligible = ($storeExe -or $storeLink -or $attached -or $legacy)
                     attached = ($attached -or $legacy); executable = $attached
                     backup = ([IO.File]::Exists($backup) -or [IO.File]::Exists($previous)) }
    return
}
if ($Restore) {
    $restoreFrom = if ([IO.File]::Exists($backup)) { $backup } elseif ($attached) { $previous }
    if (!($attached -or $legacy) -or !$restoreFrom -or ![IO.File]::Exists($restoreFrom)) {
        throw '未找到本安装对应的快捷方式和备份。'
    }
    [IO.File]::Copy($restoreFrom, $path, $true)
    [pscustomobject]@{ state = 'restored'; shortcut = $path; backup = $restoreFrom }
    return
}
if (!$attached -and !$legacy -and !$storeExe -and !$storeLink) {
    throw '此快捷方式未指向 Windows 注册的 ChatGPT 客户端。'
}
if (!$ProxyPort -and $storeExe -and
        $link.Arguments -match '^--proxy-server="?http://127\.0\.0\.1:(\d{1,5})"?$') {
    $ProxyPort = [int]$Matches[1]
}
if ($ProxyPort -and ($ProxyPort -lt 1 -or $ProxyPort -gt 65535)) { throw '代理端口超出范围。' }

$python = Get-Command python.exe -CommandType Application | Select-Object -First 1 -ExpandProperty Source
$pythonw = & $python -E -P -c "from pathlib import Path; import sys, yaml; assert sys.version_info >= (3, 11); print(Path(sys.executable).with_name('pythonw.exe'))"
if ($LASTEXITCODE -ne 0 -or ![IO.File]::Exists($pythonw) -or ![IO.File]::Exists((Join-Path $PSScriptRoot 'Launch.ps1'))) {
    throw '需要 Python 3.11 或更新版本、PyYAML 和完整的 Codex Skill Bar 文件夹。'
}
$source = Get-Item -LiteralPath (Join-Path $PSScriptRoot 'Launcher.cs')
if (![IO.File]::Exists($launcher) -or [IO.File]::GetLastWriteTimeUtc($launcher) -lt $source.LastWriteTimeUtc) {
    & (Join-Path $PSScriptRoot 'Build-Launcher.ps1') | Out-Null
}
$originalBytes = [IO.File]::ReadAllBytes($path)
if ($attached) {
    if (![IO.File]::Exists($backup) -and ![IO.File]::Exists($previous)) {
        throw '入口已指向工具栏，原始备份缺失。'
    }
    if (!$oldExe -and (!$ProxyPort -or $link.Arguments -eq "-ProxyPort $ProxyPort")) {
        [pscustomobject]@{ state = 'already-attached'; shortcut = $path; launcher = $launcher }
        return
    }
} else {
    $saveAs = if ($legacy) { $previous } else { $backup }
    if (![IO.File]::Exists($saveAs)) {
        [IO.File]::Copy($path, $saveAs, $false)
    } elseif ((Get-FileHash -LiteralPath $saveAs).Hash -ne (Get-FileHash -LiteralPath $path).Hash) {
        throw '已有备份对应不同的快捷方式，请先核对原入口。'
    }
}
$options = if ($ProxyPort) { "-ProxyPort $ProxyPort" } else { '' }
try {
    if (!$link.IconLocation -or $link.IconLocation -eq ',0') {
        $package = & (Join-Path $PSScriptRoot 'Get-HostPackage.ps1') | ConvertFrom-Json
        $link.IconLocation = $package.path + ',0'
    }
    $link.TargetPath = $launcher
    $link.Arguments = $options
    $link.WorkingDirectory = $PSScriptRoot
    $link.Save()
    $saved = $shell.CreateShortcut($path)
    if ($saved.TargetPath -ine $launcher -or $saved.Arguments -ne $options) {
        throw '快捷方式回读与预期不一致。'
    }
} catch {
    [IO.File]::WriteAllBytes($path, $originalBytes)
    throw
}
[pscustomobject]@{ state = 'attached'; shortcut = $path; launcher = $launcher }
