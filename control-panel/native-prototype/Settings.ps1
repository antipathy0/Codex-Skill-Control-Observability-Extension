$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
[Windows.Forms.Application]::EnableVisualStyles()
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
if (![IO.File]::Exists((Join-Path $root 'runtime\python.exe'))) { throw 'Settings require the installed edition.' }
$binary = Join-Path $root 'dist\CodexSkillBar.exe'
$version = (Get-Content -Raw -LiteralPath (Join-Path $root 'VERSION')).Trim()
$run = 'HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run'
$preferences = 'HKEY_CURRENT_USER\Software\CodexSkillBar'
$command = '"' + $binary + '" -WatchOnLogin'
$registered = [Microsoft.Win32.Registry]::GetValue($run,'CodexSkillBar','')
$form = [Windows.Forms.Form]::new()
$form.Text = "Codex Skill Bar  ·  v$version"
$form.Font = [Drawing.Font]::new('Microsoft YaHei UI',10)
$form.StartPosition = 'CenterScreen'
$form.FormBorderStyle = 'FixedDialog'
$form.MaximizeBox = $false
$form.ClientSize = [Drawing.Size]::new(496,324)
$form.Icon = [Drawing.Icon]::ExtractAssociatedIcon($binary)
function Add-SettingControl($kind,$text,$x,$y,$width,$height) {
    $control = New-Object "System.Windows.Forms.$kind"
    $control.Text = $text
    $control.SetBounds($x,$y,$width,$height)
    $form.Controls.Add($control)
    return $control
}
$login = Add-SettingControl CheckBox '登录 Windows 后监听 Codex 启动' 22 16 450 26
$login.Checked = $registered -eq $command
$hint = '从原入口打开 Codex 时尝试加载工具栏。不会主动打开 Codex。'
$watcher = $null
if ($registered -and !$login.Checked) {
    $login.Enabled = $false
    $hint = '已有其他安装目录的启动项，请先核对原安装。'
} elseif ([Threading.Mutex]::TryOpenExisting('Local\PersonalSkills.CodexWatcher',[ref]$watcher)) {
    $watcher.Dispose()
    if (!$login.Checked) { $hint = '已有监听器运行。此开关只管理安装版，旧版计划任务需单独关闭。' }
}
$null = Add-SettingControl Label $hint 41 46 432 44
$auto = Add-SettingControl CheckBox '自动检查并安装 Codex Skill Bar 稳定版' 22 92 450 26
$auto.Checked = [Microsoft.Win32.Registry]::GetValue($preferences,'AutoUpdate',0) -eq 1
$null = Add-SettingControl Label '在 Codex 正常退出后访问 GitHub，检查成功后 24 小时内不再自动检查。仅安装同一证书签名的更新，未签名版请手动下载。' 41 122 432 54
$status = Add-SettingControl Label '' 22 183 452 44
function Show-LastResult {
    $status.Text = [Microsoft.Win32.Registry]::GetValue($preferences,'UpdateStatus','尚未检查更新。')
}
Show-LastResult
$check = Add-SettingControl Button '检查更新' 22 231 104 34
$release = Add-SettingControl Button '查看发布页' 136 231 112 34
$save = Add-SettingControl Button '保存' 378 231 96 34
$null = Add-SettingControl Label '设置只对当前 Windows 用户生效。手动检查不会安装更新。' 22 282 460 28
$release.Add_Click({ Start-Process 'https://github.com/antipathy0/Codex-Skill-Control-Observability-Extension/releases/latest' })
$timer = [Windows.Forms.Timer]::new()
$timer.Interval = 350
$timer.Add_Tick({
    if (!$script:worker.HasExited) { return }
    $timer.Stop()
    Show-LastResult
    if ($script:worker.ExitCode -eq 2) { $status.Text = '另一次检查正在进行中。' }
    elseif ($script:worker.ExitCode) { $status.Text = '无法完成检查，请检查网络或打开发布页。' }
    $script:worker.Dispose()
    $check.Enabled = $true
})
$check.Add_Click({
    try {
        $script:worker = Start-Process -FilePath "$PSHOME\powershell.exe" -WindowStyle Hidden -PassThru -ArgumentList @(
            '-NoProfile','-NonInteractive','-ExecutionPolicy','RemoteSigned','-File',('"' + (Join-Path $PSScriptRoot 'Updates.ps1') + '"'),'-CheckOnly')
        $check.Enabled = $false
        $status.Text = '正在检查 GitHub 稳定版…'
        $timer.Start()
    } catch { $status.Text = '无法启动更新检查。' }
})
$save.Add_Click({
    try {
        if ($login.Enabled) {
            $key = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey('Software\Microsoft\Windows\CurrentVersion\Run')
            try {
                $existing = $key.GetValue('CodexSkillBar','')
                if ($existing -and $existing -ne $command) { throw 'Unexpected startup registration.' }
                if ($login.Checked) {
                    if ($command.Length -gt 260) { throw 'Startup path too long.' }
                    $key.SetValue('CodexSkillBar',$command)
                    Start-Process -FilePath $binary -ArgumentList '-WatchOnLogin' -WindowStyle Hidden
                } else { $key.DeleteValue('CodexSkillBar',$false) }
            } finally { $key.Dispose() }
        }
        [Microsoft.Win32.Registry]::SetValue($preferences,'AutoUpdate',[int]$auto.Checked)
        $form.Close()
    } catch { $status.Text = '保存未完成，请检查启动项或安装路径后重试。' }
})
try { [void]$form.ShowDialog() } finally { $timer.Dispose(); $form.Dispose() }
