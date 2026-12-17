param([switch]$SimulateUpdate, [switch]$WithoutCodex, [switch]$RequireSigned)
$ErrorActionPreference = 'Stop'
if ($WithoutCodex -and $SimulateUpdate) { throw 'Simulation requires Codex.' }
$repo = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$version = (Get-Content -Raw -LiteralPath (Join-Path $repo 'VERSION')).Trim()
$setup = Join-Path $repo "dist\CodexSkillBar-$version-windows-x64-setup.exe"
$setupInfo = (Get-Item -LiteralPath $setup).VersionInfo
if ($setupInfo.FileVersion.Trim() -ne "$version.0" -or $setupInfo.ProductName.Trim() -ne 'Codex Skill Bar') { throw 'Wrong setup version.' }
if ($RequireSigned -and (Get-AuthenticodeSignature -LiteralPath $setup).Status -ne 'Valid') { throw 'Invalid installer signature.' }
$registration = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{DBA94401-7C32-442A-9600-AB27BF46DE0F}_is1'
foreach ($root in 'HKCU:', 'HKLM:') {
    if (Test-Path -LiteralPath "$root\$registration") { throw 'Use a test account without an existing installation.' }
}
$id = [guid]::NewGuid().ToString('N')
$group = "Skill Bar Test $id"
$base = Join-Path $repo "build\$group"
$app = Join-Path $base 'App'
$bin = Join-Path $app 'dist\CodexSkillBar.exe'
$python = Join-Path $app 'runtime\python.exe'
$launch = Join-Path $app 'control-panel\native-prototype\Launch.ps1'
$links = Join-Path ([Environment]::GetFolderPath('Programs')) 'Codex Skill Bar'
$uninstall = Join-Path $app 'unins000.exe'
$quiet = @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART')
if ((Test-Path -LiteralPath $base) -or (Test-Path -LiteralPath $links)) { throw 'Test directory exists.' }

function Invoke-TestSetup($program, $options) {
    $process = Start-Process -FilePath $program -ArgumentList $options -WindowStyle Hidden -Wait -PassThru
    if ($process.ExitCode -ne 0) { throw "Installer exit code $($process.ExitCode)" }
}
function Test-IsolatedState($operation) {
    $savedHome = $env:USERPROFILE
    try {
        $env:USERPROFILE = $base
        @'
import loader, sys
from controller import Preferences
from pathlib import Path
assert loader.state_root() == Path(sys.argv[2]) / ".personal-skills" / "SkillBar"
p = Preferences(loader.state_root())
if sys.argv[1] == "save":
    p.data["test"] = 123
    p.save()
    p.record({"test": 123})
assert p.data["test"] == 123 and p.audit_path.is_file()
'@ | & $python -B - $operation $base
        if ($LASTEXITCODE) { throw 'State check failed.' }
    } finally { $env:USERPROFILE = $savedHome }
}

$originalPath = $env:PATH
try {
    $language = if ((Get-UICulture).Name -like 'zh-*') { 'chinesesimp' } else { 'english' }
    $options = $quiet + @("/LANG=$language",('/DIR="' + $app + '"'),'/MERGETASKS=!desktopicon')
    Invoke-TestSetup $setup $options
    if (!(Test-Path -LiteralPath $bin) -or !(Test-Path -LiteralPath $uninstall)) { throw 'Missing installed launcher.' }
    $shell = New-Object -ComObject WScript.Shell
    $shortcuts = @(Get-ChildItem -LiteralPath $links -Filter '*.lnk' | ForEach-Object { $shell.CreateShortcut($_.FullName) })
    if ($RequireSigned) {
        $signature = Get-AuthenticodeSignature -LiteralPath $bin
        if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Thumbprint -ne
            (Get-AuthenticodeSignature -LiteralPath $setup).SignerCertificate.Thumbprint) { throw 'Invalid inner signature.' }
    }
    if ($shortcuts.Count -ne 4 -or ($shortcuts | Where-Object { $_.TargetPath -ine $bin }) -or
        ($shortcuts.Arguments -notcontains '-Settings') -or
        ($shortcuts.Arguments -notcontains '-CheckCompatibility') -or ($shortcuts.Arguments -notcontains '-NoSkillAudit')) {
        $actual = $shortcuts | ForEach-Object { "[$($_.Arguments)] -> $($_.TargetPath)" }
        throw "Shortcut mismatch in $links (language $language). Expected four entries for $bin. Found $($shortcuts.Count): $($actual -join ', ')"
    }
    $env:PATH = "$env:SystemRoot\System32;$env:SystemRoot;$env:SystemRoot\System32\WindowsPowerShell\v1.0"
    if (Get-Command python.exe -ErrorAction SilentlyContinue) { throw 'Unexpected system Python.' }
    Test-IsolatedState save
    $stateWritten = $true
    Invoke-TestSetup $setup $options
    Test-IsolatedState verify
    Write-Output 'Install, shortcuts, reinstall and retained preferences passed.'
    if ($WithoutCodex) { return }
    $probe = Start-Process -FilePath $bin -ArgumentList '-MountStatus' -WindowStyle Hidden -Wait -PassThru
    if ($probe.ExitCode) { throw 'Installed launcher failed.' }
    Write-Output 'CodexSkillBar.exe started with no system Python on PATH.'
    $status = & powershell.exe -NoProfile -NonInteractive -File $launch -MountStatus
    if ($LASTEXITCODE) { throw "Mount status failed: $status" }
    $status
    if ($SimulateUpdate) {
        & powershell.exe -NoProfile -NonInteractive -File $launch -SimulateUpdate -Wait 90
        if ($LASTEXITCODE) { throw 'Isolated update simulation failed.' }
    }
} finally {
    $env:PATH = $originalPath
    if (Test-Path -LiteralPath $uninstall -PathType Leaf) {
        Invoke-TestSetup $uninstall $quiet
        if ((Test-Path -LiteralPath $app) -or
            (Test-Path -LiteralPath "HKCU:\$registration") -or (Test-Path -LiteralPath $links)) {
            throw 'Uninstall left unexpected files or registry entries.'
        }
        if ($stateWritten -and !(Test-Path -LiteralPath (Join-Path $base '.personal-skills\SkillBar\preferences.json'))) { throw 'User data missing.' }
        if ($stateWritten -and !(Test-Path -LiteralPath (Join-Path $base '.personal-skills\SkillBar\audit.jsonl'))) { throw 'Usage data missing.' }
        Write-Output 'Uninstall passed.'
    }
}
