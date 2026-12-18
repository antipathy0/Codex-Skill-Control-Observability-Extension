param([switch]$Automatic, [switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
$repository = 'antipathy0/Codex-Skill-Control-Observability-Extension'
$preferences = 'HKEY_CURRENT_USER\Software\CodexSkillBar'
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$binary = Join-Path $root 'dist\CodexSkillBar.exe'

function Get-UpdateCandidate($release, [version]$current) {
    if ($release.draft -ne $false -or $release.prerelease -ne $false) { return }
    # Both manual releases predate the vX.Y.Z tag convention.
    if ($release.tag_name -ceq "'CodexSkillBar'v0.1.0") { return }
    $tag = $release.tag_name
    if ($tag -ceq 'CodexSkillBar-v0.2.0') { $tag = 'v0.2.0' }
    if ($tag -cnotmatch '\Av((?:0|[1-9]\d{0,4})\.(?:0|[1-9]\d{0,4})\.(?:0|[1-9]\d{0,4}))\z') {
        throw 'Unexpected stable release tag'
    }
    $version = [version]$Matches[1]
    if ($version -le $current) { return }
    $name = "CodexSkillBar-$version-windows-x64-setup.exe"
    $assets = @($release.assets | Where-Object { $_.name -ceq $name -and $_.state -eq 'uploaded' })
    $url = "https://github.com/$repository/releases/download/$($release.tag_name)/$name"
    $asset = $assets[0]
    $ready = $assets.Count -eq 1 -and $asset.browser_download_url -ceq $url -and
        $asset.digest -cmatch '\Asha256:[a-f0-9]{64}\z' -and $asset.size -gt 0 -and $asset.size -le 67108864
    [pscustomobject]@{Version=$version; Ready=$ready; Url=$url; Size=$asset.size; Digest=$asset.digest; Name=$name}
}

function Test-UpdateSignature($installed, $setup, $info, $version) {
    return $installed.Status -eq 'Valid' -and $setup.Status -eq 'Valid' -and
        !!$installed.SignerCertificate.Thumbprint -and
        $installed.SignerCertificate.Thumbprint -eq $setup.SignerCertificate.Thumbprint -and
        ([string]$info.ProductName).Trim() -ceq 'Codex Skill Bar' -and ([string]$info.FileVersion).Trim() -eq "$version.0"
}

function Get-StableRelease($client) {
    $response = $client.GetAsync("https://api.github.com/repos/$repository/releases/latest").GetAwaiter().GetResult()
    try {
        if ([int]$response.StatusCode -notin @(403,429)) {
            $null = $response.EnsureSuccessStatusCode()
            return ConvertFrom-Json -InputObject $response.Content.ReadAsStringAsync().GetAwaiter().GetResult()
        }
    } finally { $response.Dispose() }
    # Rate-limited clients can still see the release. No API digest means no unattended install.
    $page = $client.GetAsync("https://github.com/$repository/releases/latest").GetAwaiter().GetResult()
    try {
        $null = $page.EnsureSuccessStatusCode()
        $prefix = "https://github.com/$repository/releases/tag/"
        $address = $page.RequestMessage.RequestUri.AbsoluteUri
        if (!$address.StartsWith($prefix,[StringComparison]::OrdinalIgnoreCase)) { throw 'Unexpected release redirect' }
        return @{tag_name=[Uri]::UnescapeDataString($address.Substring($prefix.Length)); draft=$false; prerelease=$false; assets=@()}
    } finally { $page.Dispose() }
}

function Test-UpdateIdle {
    if ([Microsoft.Win32.Registry]::GetValue($preferences,'AutoUpdate',0) -ne 1) { return $false }
    if (![IO.File]::Exists((Join-Path $root 'runtime\python.exe')) -or ![IO.File]::Exists($binary)) { return $false }
    if (Get-Process -Name ChatGPT -ErrorAction SilentlyContinue) { return $false }
    $handle = $null
    if ([Threading.Mutex]::TryOpenExisting('Local\CodexSkillBar.Installed',[ref]$handle)) {
        $handle.Dispose()
        return $false
    }
    return $true
}

function Set-UpdateStatus([string]$text) {
    [Microsoft.Win32.Registry]::SetValue($preferences,'UpdateStatus',((Get-Date -Format 'MM-dd HH:mm') + '  ' + $text))
}

function Invoke-SkillBarUpdate {
    $current = [version](Get-Content -Raw -LiteralPath (Join-Path $root 'VERSION')).Trim()
    $now = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    if ($Automatic) {
        # Wait for the launching EXE to release its installation mutex.
        Start-Sleep -Seconds 3
        if (!(Test-UpdateIdle)) { return }
        $last = [long][Microsoft.Win32.Registry]::GetValue($preferences,'LastChecked',0)
        if ($now -ge $last -and $now - $last -lt 86400) { return }
    }
    Add-Type -AssemblyName System.Net.Http
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $client = [Net.Http.HttpClient]::new()
    $client.DefaultRequestHeaders.UserAgent.ParseAdd("CodexSkillBar/$current")
    $client.MaxResponseContentBufferSize = 67108864
    $client.Timeout = [TimeSpan]::FromSeconds(45)
    $temp = $null
    try {
        $candidate = Get-UpdateCandidate (Get-StableRelease $client) $current
        if (!$candidate) {
            Set-UpdateStatus "已是最新稳定版或更高版本（v$current）。"
        } else {
            $version = $candidate.Version
            Set-UpdateStatus "发现 v$version，可在发布页手动下载。"
            if ($CheckOnly) { return }
            $installed = Get-AuthenticodeSignature -LiteralPath $binary
            if ($candidate.Ready -and $installed.Status -eq 'Valid') {
                $temp = Join-Path ([IO.Path]::GetTempPath()) ('SkillBar-' + [guid]::NewGuid().ToString('N'))
                New-Item -ItemType Directory -Path $temp | Out-Null
                $file = Join-Path $temp $candidate.Name
                $bytes = $client.GetByteArrayAsync($candidate.Url).GetAwaiter().GetResult()
                [IO.File]::WriteAllBytes($file,$bytes)
                if ($bytes.Length -ne $candidate.Size -or
                    ('sha256:' + (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash) -ne $candidate.Digest -or
                    !(Test-UpdateSignature $installed (Get-AuthenticodeSignature -LiteralPath $file) (Get-Item -LiteralPath $file).VersionInfo $version)) {
                    Set-UpdateStatus "v$version 校验未通过，已取消自动安装。"
                    return
                }
                if (!(Test-UpdateIdle)) { return }
                # Wait only for Setup. Its optional login watcher can live until logoff.
                $process = Start-Process -FilePath $file -WindowStyle Hidden -PassThru -ArgumentList @(
                    '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/SP-','/NOCLOSEAPPLICATIONS',('/DIR="' + $root + '"'))
                $process.WaitForExit()
                if ($process.ExitCode -ne 0 -or (Get-Item -LiteralPath $binary).VersionInfo.FileVersion -ne "$version.0") {
                    throw 'Installation not confirmed'
                }
                Set-UpdateStatus "已更新至 v$version。"
            }
        }
        if ($Automatic) { [Microsoft.Win32.Registry]::SetValue($preferences,'LastChecked',"$now") }
    } finally {
        $client.Dispose()
        if ($temp) {
            if ($file -and [IO.File]::Exists($file)) { [IO.File]::Delete($file) }
            if ([IO.Directory]::Exists($temp)) { [IO.Directory]::Delete($temp,$false) }
        }
    }
}

if ($Automatic -or $CheckOnly) {
    $lock = [Threading.Mutex]::new($false,'Local\CodexSkillBar.Update')
    $owned = $false
    try {
        try { $owned = $lock.WaitOne(0) } catch [Threading.AbandonedMutexException] { $owned = $true }
        if (!$owned) { exit 2 }
        Invoke-SkillBarUpdate
    } catch {
        Set-UpdateStatus '检查或安装失败，请稍后重试或查看发布页。'
        exit 1
    } finally {
        if ($owned) { $lock.ReleaseMutex() }
        $lock.Dispose()
    }
}
