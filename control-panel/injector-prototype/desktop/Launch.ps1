param(
    [string]$Project,
    [string]$StateDir,
    [string]$SmokeImage,
    [string]$SmokeResult,
    [string]$BuildDir,
    [switch]$Diagnostics,
    [switch]$Uninstall
)
$ErrorActionPreference = 'Stop'
foreach ($module in @('Microsoft.PowerShell.Utility','Microsoft.PowerShell.Security')) {
    Import-Module (Join-Path $PSHOME "Modules\$module\$module.psd1")
}
$framework = Join-Path $env:windir 'Microsoft.NET\Framework64\v4.0.30319'
$source = Join-Path $PSScriptRoot 'Host.cs'
$build = if ($BuildDir) { [IO.Path]::GetFullPath($BuildDir) } else { Join-Path $PSScriptRoot 'local-build' }
$exe = Join-Path $build 'PersonalSkillsHost.exe'
$receiptPath = Join-Path $build 'workbench-install.json'
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
$required = @('Microsoft.Web.WebView2.Core.dll', 'Microsoft.Web.WebView2.Wpf.dll', 'WebView2Loader.dll')
$ownedNames = @('PersonalSkillsHost.exe') + $required
if (Test-Path -LiteralPath $build) {
    $resolvedBuild = (Resolve-Path -LiteralPath $build).Path
    if ($resolvedBuild -ne $build -or (Get-Item -LiteralPath $build).Attributes.HasFlag([IO.FileAttributes]::ReparsePoint)) {
        throw '本地构建目录必须是普通目录。'
    }
}
if ($Diagnostics) {
    Get-AppxPackage -Name OpenAI.Codex -ErrorAction SilentlyContinue | Select-Object Name,Version | Out-Host
    & codex --version
    Write-Output '当前可用宿主为 Personal Skills 本地工作台。Codex 原生挂载入口尚未验证。'
    return
}
if ($Uninstall) {
    if (!(Test-Path -LiteralPath $receiptPath -PathType Leaf)) { Write-Output '未发现本工具的安装记录。'; return }
    $receipt = Get-Content -LiteralPath $receiptPath -Raw | ConvertFrom-Json
    if ($receipt.owner -ne 'personal-skills-workbench' -or $receipt.format -ne 1) { throw '安装记录无法验证。' }
    if (@(Get-Process -Name PersonalSkillsHost -ErrorAction SilentlyContinue | Where-Object Path -EQ $exe).Count) {
        throw '请先关闭此工作台窗口，再运行卸载。'
    }
    foreach ($name in $ownedNames) {
        $candidate = Join-Path $build $name
        if (Test-Path -LiteralPath $candidate) {
            if ((Get-Item -LiteralPath $candidate).Attributes.HasFlag([IO.FileAttributes]::ReparsePoint) -or
                (Get-FileHash -LiteralPath $candidate).Hash -ne $receipt.files.$name) { throw "外部修改的文件已保留：$name" }
        }
    }
    foreach ($name in $ownedNames) {
        $candidate = Join-Path $build $name
        if (Test-Path -LiteralPath $candidate -PathType Leaf) { Remove-Item -LiteralPath $candidate }
    }
    Remove-Item -LiteralPath $receiptPath
    Write-Output '工作台程序与其依赖已移除。项目设置及 WebView2 本地数据已保留。'
    return
}
$assemblyRoot = $null
if (Test-Path -LiteralPath $vswhere) {
    foreach ($install in (& $vswhere -all -prerelease -property installationPath)) {
        $candidate = Join-Path $install 'Common7\IDE\PrivateAssemblies'
        if (@($required | Where-Object { !(Test-Path -LiteralPath (Join-Path $candidate $_)) }).Count -eq 0) {
            $assemblyRoot = $candidate
            break
        }
    }
}
if (!$assemblyRoot) { throw '未找到本机 Visual Studio 提供的 WebView2 桌面程序集。' }
$null = New-Item -Path $build -ItemType Directory -Force
foreach ($name in $required) {
    $original = Join-Path $assemblyRoot $name
    $copy = Join-Path $build $name
    $hash = (Get-FileHash -LiteralPath $original).Hash
    if (!(Test-Path -LiteralPath $copy) -or (Get-FileHash -LiteralPath $copy).Hash -ne $hash) {
        $signature = Get-AuthenticodeSignature -LiteralPath $original
        if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation') {
            throw "WebView2 程序集签名未通过：$name"
        }
        Copy-Item -LiteralPath $original -Destination $copy -Force
    }
}
$wpf = Join-Path $framework 'WPF'
$references = @('System.Web.Extensions.dll','System.Windows.Forms.dll','System.Xaml.dll') | ForEach-Object {
    '/reference:' + (Join-Path $framework $_)
}
$references += @('WindowsBase.dll','PresentationCore.dll','PresentationFramework.dll') | ForEach-Object {
    '/reference:' + (Join-Path $wpf $_)
}
$references += $required | Where-Object { $_ -ne 'WebView2Loader.dll' } | ForEach-Object {
    '/reference:' + (Join-Path $build $_)
}
$stamps = @($source) + ($required | ForEach-Object { Join-Path $build $_ })
if (!(Test-Path -LiteralPath $exe) -or @(Get-Item -LiteralPath $stamps | Where-Object LastWriteTimeUtc -GT (Get-Item -LiteralPath $exe).LastWriteTimeUtc).Count) {
    & (Join-Path $framework 'csc.exe') /nologo /target:winexe /platform:x64 /codepage:65001 "/out:$exe" @references $source
    if ($LASTEXITCODE -ne 0) { throw '本地工作台编译失败。' }
}
$ownedHashes = @{}
foreach ($name in $ownedNames) { $ownedHashes[$name] = (Get-FileHash -LiteralPath (Join-Path $build $name)).Hash }
$receipt = @{ owner = 'personal-skills-workbench'; format = 1; files = $ownedHashes }
[IO.File]::WriteAllText($receiptPath, ($receipt | ConvertTo-Json -Depth 3), [Text.UTF8Encoding]::new($false))
$python = (Get-Command python.exe -ErrorAction Stop).Source
if (!$StateDir) { $StateDir = Join-Path (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path 'data' }
$argsForHost = @($python, (Join-Path $PSScriptRoot 'bridge.py'), $StateDir, (Join-Path $build 'webview-data'))
$previousProject = $env:PERSONAL_SKILLS_DESKTOP_PROJECT
try {
    if ($Project) { $env:PERSONAL_SKILLS_DESKTOP_PROJECT = (Resolve-Path -LiteralPath $Project).Path }
    if ($SmokeImage -and $SmokeResult) {
        $argsForHost += @($SmokeImage, $SmokeResult)
        $p = Start-Process -FilePath $exe -ArgumentList ($argsForHost | ForEach-Object { '"' + $_ + '"' }) -Wait -PassThru
        exit $p.ExitCode
    }
    Start-Process -FilePath $exe -ArgumentList ($argsForHost | ForEach-Object { '"' + $_ + '"' })
} finally {
    $env:PERSONAL_SKILLS_DESKTOP_PROJECT = $previousProject
}
