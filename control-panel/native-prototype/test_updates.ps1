$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Updates.ps1')
function Assert-Update($condition, $message) { if (!$condition) { throw $message } }
$current = [version]'0.2.0'
$name = 'CodexSkillBar-0.10.0-windows-x64-setup.exe'
$asset = @{name=$name; state='uploaded'; size=123; digest=('sha256:' + 'a'*64)
    browser_download_url="https://github.com/$repository/releases/download/v0.10.0/$name"}
$release = @{draft=$false; prerelease=$false; tag_name='v0.10.0'; assets=@($asset)}
$update = Get-UpdateCandidate $release $current
Assert-Update ($update.Ready -and $update.Version -eq [version]'0.10.0') 'Numeric version ordering'
$published = @{draft=$false; prerelease=$false; tag_name='CodexSkillBar-v0.2.0'; assets=@()}
$notice = Get-UpdateCandidate $published ([version]'0.1.0')
Assert-Update ($notice.Version -eq $current -and !$notice.Ready) 'Release page fallback must only notify'
$legacyAsset = $asset.Clone()
$legacyAsset.name = 'CodexSkillBar-0.2.0-windows-x64-setup.exe'
$legacyAsset.browser_download_url = "https://github.com/$repository/releases/download/CodexSkillBar-v0.2.0/$($legacyAsset.name)"
$published.assets = @($legacyAsset)
Assert-Update (Get-UpdateCandidate $published ([version]'0.1.0')).Ready 'Existing release URL'
$legacyAsset.browser_download_url = $legacyAsset.browser_download_url.Replace('CodexSkillBar-v0.2.0','v0.2.0')
Assert-Update (!(Get-UpdateCandidate $published ([version]'0.1.0')).Ready) 'Reject mismatched tag and URL'
foreach ($tag in @("'CodexSkillBar'v0.1.0",'CodexSkillBar-v0.2.0','v0.1.0','v0.2.0')) {
    $release.tag_name = $tag
    Assert-Update (!(Get-UpdateCandidate $release $current)) "No downgrade: $tag"
}
foreach ($tag in @('v0.3.0-rc1','v0.3.0/other','v0.3.0+build','0.3.0')) {
    $release.tag_name = $tag
    $failed = $false
    try { Get-UpdateCandidate $release $current | Out-Null } catch { $failed = $true }
    Assert-Update $failed "Unexpected tag accepted: $tag"
}
$release.tag_name = 'v0.10.0'
foreach ($flag in @('draft','prerelease')) {
    $release[$flag] = $true
    Assert-Update (!(Get-UpdateCandidate $release $current)) "Ignore $flag"
    $release[$flag] = $false
}
foreach ($mutation in @(@{digest=''},@{state='new'},@{size=0},@{size=67108865},@{name='wrong.exe'},@{browser_download_url='https://example.invalid/setup.exe'})) {
    $bad = $asset.Clone()
    foreach ($key in $mutation.Keys) { $bad[$key] = $mutation[$key] }
    $release.assets = @($bad)
    Assert-Update (!(Get-UpdateCandidate $release $current).Ready) "Unsafe asset: $key"
}
$release.assets = @($asset,$asset)
Assert-Update (!(Get-UpdateCandidate $release $current).Ready) 'Ambiguous files'
$release.assets = @()
Assert-Update (!(Get-UpdateCandidate $release $current).Ready) 'No files'
$valid = @{Status='Valid'; SignerCertificate=@{Thumbprint='abc'}}
$unsigned = @{Status='NotSigned'}
$other = @{Status='Valid'; SignerCertificate=@{Thumbprint='def'}}
$info = @{ProductName='Codex Skill Bar    '; FileVersion='0.10.0.0   '}
Assert-Update (Test-UpdateSignature $valid $valid $info $update.Version) 'Same publisher'
Assert-Update (!(Test-UpdateSignature $unsigned $valid $info $update.Version)) 'Unsigned bootstrap'
Assert-Update (!(Test-UpdateSignature $valid $unsigned $info $update.Version)) 'Unsigned installer'
Assert-Update (!(Test-UpdateSignature $valid $other $info $update.Version)) 'Certificate change'
Assert-Update (!(Test-UpdateSignature $valid $valid $info $current)) 'Wrong file version'
$info.ProductName = 'Other'
Assert-Update (!(Test-UpdateSignature $valid $valid $info $update.Version)) 'Wrong product'
Write-Output 'Update policy checks passed.'
