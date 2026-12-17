$ErrorActionPreference = 'Stop'
$location = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../../dist'))
$output = Join-Path $location 'CodexSkillBar.exe'
$source = Join-Path $PSScriptRoot 'Launcher.cs'
$version = (Get-Content -LiteralPath (Join-Path $PSScriptRoot '../../VERSION') -Raw).Trim()
if ($version -notmatch '^[0-9]+\.[0-9]+\.[0-9]+$') { throw 'Invalid VERSION' }
$icon = Join-Path $PSScriptRoot 'SkillBar.ico'
$compiler = Join-Path ([Runtime.InteropServices.RuntimeEnvironment]::GetRuntimeDirectory()) 'csc.exe'
if (![IO.File]::Exists($compiler)) {
    $compiler = Join-Path $env:SystemRoot 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
}
if (![IO.File]::Exists($compiler)) {
    throw 'Windows .NET Framework C# compiler (csc.exe) was not found.'
}

[IO.Directory]::CreateDirectory($location) | Out-Null
$temporary = Join-Path $location ([Guid]::NewGuid().ToString('N') + '.exe')
$attributes = [IO.Path]::ChangeExtension($temporary, 'cs')
try {
    [IO.File]::WriteAllText($attributes, "[assembly: System.Reflection.AssemblyVersion(`"$version.0`")]`n[assembly: System.Reflection.AssemblyFileVersion(`"$version.0`")]")
    $compilerOutput = & $compiler /nologo /target:winexe /platform:x64 /optimize+ /codepage:65001 "/win32icon:$icon" "/out:$temporary" $source $attributes
    if ($LASTEXITCODE -ne 0) { throw ($compilerOutput -join [Environment]::NewLine) }
    if ([IO.File]::Exists($output)) {
        $backup = [IO.Path]::ChangeExtension($temporary, 'previous')
        try { [IO.File]::Replace($temporary, $output, $backup) }
        finally {
            # The running launcher can keep the previous EXE mapped until Codex exits.
            Remove-Item -LiteralPath $backup -ErrorAction SilentlyContinue
        }
    } else {
        [IO.File]::Move($temporary, $output)
    }
    $output
} finally {
    [IO.File]::Delete($temporary)
    [IO.File]::Delete($attributes)
}
