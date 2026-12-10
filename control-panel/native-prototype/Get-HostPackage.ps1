param([switch]$RegistrationOnly)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$packages = @(Get-AppxPackage -Name OpenAI.Codex)
if ($packages.Count -ne 1 -or $packages[0].PackageFamilyName -ne 'OpenAI.Codex_2p2nqsd0c76g0') {
    throw '无法唯一核对已注册的 OpenAI Codex 安装包。'
}
$package = $packages[0]
$exe = Join-Path $package.InstallLocation 'app\ChatGPT.exe'
if (!(Test-Path -LiteralPath $exe -PathType Leaf)) {
    throw '找不到注册包内的 Codex 可执行文件。'
}
if (!$RegistrationOnly) {
    Import-Module (Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Security\Microsoft.PowerShell.Security.psd1')
    $signature = Get-AuthenticodeSignature -LiteralPath $exe
    if ($signature.Status -ne 'Valid' -or
            $signature.SignerCertificate.GetNameInfo(
                [Security.Cryptography.X509Certificates.X509NameType]::SimpleName, $false
            ) -ne 'OpenAI OpCo, LLC') {
        throw '注册包内的 Codex 可执行文件未通过发布者签名检查。'
    }
}
[ordered]@{
    build = $package.Version.ToString()
    family = $package.PackageFamilyName
    fullName = $package.PackageFullName
    path = $exe
} | ConvertTo-Json -Compress
