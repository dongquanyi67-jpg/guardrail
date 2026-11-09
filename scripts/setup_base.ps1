param(
    [Parameter(Mandatory=$true)][string]$Python39,
    [string]$PipBootstrapPython = '',
    [string]$EnvironmentDir = '.venv',
    [string]$Proxy = ''
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
$spec = (Get-Content -Raw -Encoding UTF8 runtime_versions.json | ConvertFrom-Json).base
$actual = & $Python39 -c 'import platform; print(platform.python_version())'
if ($LASTEXITCODE -ne 0 -or $actual -ne $spec.python_version) { throw 'Wrong base Python version' }
$environmentRoot = [IO.Path]::GetFullPath((Join-Path $projectRoot $EnvironmentDir))
if (-not $environmentRoot.StartsWith($projectRoot + '\', [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Environment must be inside the project directory'
}
$environmentPython = Join-Path $environmentRoot 'Scripts/python.exe'
if (-not (Test-Path -LiteralPath $environmentPython)) {
    if ($PipBootstrapPython) { & $Python39 -m venv --without-pip $environmentRoot }
    else { & $Python39 -m venv $environmentRoot }
    if ($LASTEXITCODE -ne 0) { throw 'Could not create base venv' }
}
$actual = & $environmentPython -c 'import platform; print(platform.python_version())'
if ($LASTEXITCODE -ne 0 -or $actual -ne $spec.python_version) { throw 'Existing venv has wrong Python version' }
$pipArguments = @('-m', 'pip')
if ($PipBootstrapPython) { $pipArguments += @('--python', $environmentPython) }
$pipArguments += @('install', '--disable-pip-version-check', '-r', 'requirements-base.lock.txt')
if ($Proxy) { $pipArguments += @('--proxy', $Proxy) }
if ($PipBootstrapPython) { & $PipBootstrapPython @pipArguments }
else { & $environmentPython @pipArguments }
if ($LASTEXITCODE -ne 0) { throw 'Could not install pinned bootstrap dependencies' }
& $environmentPython -X utf8 scripts/check_environment.py --profile base
if ($LASTEXITCODE -ne 0) { throw 'Base environment does not match lock' }
