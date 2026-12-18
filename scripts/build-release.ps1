param(
    [Parameter(Mandatory = $true)]
    [string]$RuntimeRoot,
    [string]$Version = '1.1.0'
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$DistRoot = Join-Path $ProjectRoot 'dist'
$Stage = Join-Path $DistRoot "Meccha-Chameleon-UE584-Compat-v$Version-win-x64"
$Zip = "$Stage.zip"
$RuntimeRoot = [IO.Path]::GetFullPath($RuntimeRoot)

foreach ($required in @('py312', 'tool.exe_extracted')) {
    $path = Join-Path $RuntimeRoot $required
    if (-not (Test-Path -LiteralPath $path -PathType Container)) {
        throw "Missing runtime directory: $path"
    }
}

if (Test-Path -LiteralPath $Stage) {
    $resolved = [IO.Path]::GetFullPath($Stage)
    if (-not $resolved.StartsWith([IO.Path]::GetFullPath($DistRoot), [StringComparison]::OrdinalIgnoreCase)) {
        throw "Refusing to remove path outside dist: $resolved"
    }
    Remove-Item -LiteralPath $resolved -Recurse -Force
}
if (Test-Path -LiteralPath $Zip) {
    Remove-Item -LiteralPath $Zip -Force
}

New-Item -ItemType Directory -Force -Path $Stage | Out-Null
$FixedRuntime = Join-Path $Stage 'fixed_runtime'
New-Item -ItemType Directory -Force -Path $FixedRuntime | Out-Null

$csc = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path -LiteralPath $csc)) {
    throw "C# compiler not found: $csc"
}
$launcher = Join-Path $Stage 'Meccha Chameleon Tools (UE5.8.4 Fixed).exe'
& $csc /nologo /target:winexe /platform:x64 /optimize+ "/out:$launcher" (Join-Path $ProjectRoot 'launcher\Program.cs')
if ($LASTEXITCODE -ne 0) {
    throw "Launcher compilation failed: $LASTEXITCODE"
}

Copy-Item -LiteralPath (Join-Path $RuntimeRoot 'py312') -Destination $Stage -Recurse
Copy-Item -LiteralPath (Join-Path $RuntimeRoot 'tool.exe_extracted') -Destination $Stage -Recurse
Copy-Item -LiteralPath (Join-Path $ProjectRoot 'src\compat_ue584_v2.py') -Destination $FixedRuntime
Copy-Item -LiteralPath (Join-Path $ProjectRoot 'src\fixed_launcher.py') -Destination $FixedRuntime
Copy-Item -LiteralPath (Join-Path $ProjectRoot 'README.md') -Destination $Stage
Copy-Item -LiteralPath (Join-Path $ProjectRoot 'LICENSE') -Destination $Stage
Copy-Item -LiteralPath (Join-Path $ProjectRoot 'THIRD_PARTY_NOTICES.md') -Destination $Stage

$hashes = Get-ChildItem -LiteralPath $Stage -File -Recurse | ForEach-Object {
    $hash = Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256
    '{0} *{1}' -f $hash.Hash, $_.FullName.Substring($Stage.Length + 1).Replace('\', '/')
}
[IO.File]::WriteAllLines((Join-Path $Stage 'SHA256SUMS.txt'), $hashes, [Text.UTF8Encoding]::new($false))

Compress-Archive -LiteralPath $Stage -DestinationPath $Zip -CompressionLevel Optimal
Write-Output $Zip
