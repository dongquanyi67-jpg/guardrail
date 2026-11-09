param(
    [string]$Python312 = 'E:\Anaconda\python.exe',
    [string]$Git = 'D:\Git\cmd\git.exe',
    [string]$EnvironmentDir = '.integration-venv',
    [string]$Proxy = 'http://127.0.0.1:7897'
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
$versions = Get-Content -Raw -Encoding UTF8 framework_versions.json | ConvertFrom-Json
$spec = (Get-Content -Raw -Encoding UTF8 runtime_versions.json | ConvertFrom-Json).integration
$actual = & $Python312 -c 'import platform; print(platform.python_version())'
if ($LASTEXITCODE -ne 0 -or $actual -ne $spec.python_version) { throw 'Wrong integration Python version' }
$environmentRoot = [IO.Path]::GetFullPath((Join-Path $projectRoot $EnvironmentDir))
if (-not $environmentRoot.StartsWith($projectRoot + '\', [StringComparison]::OrdinalIgnoreCase) -or
    $environmentRoot -eq (Join-Path $projectRoot '.venv')) { throw 'Use a separate project integration environment' }
$environmentPython = Join-Path $environmentRoot 'Scripts/python.exe'
$gitOptions = @('-c', "http.proxy=$Proxy", '-c', 'http.version=HTTP/1.1', '-c', 'http.sslBackend=openssl')
foreach ($entry in @(@('deerflow', 'deer-flow'), @('openharness', 'openharness'))) {
    $key = $entry[0]
    $destination = Join-Path $projectRoot ('.upstream/' + $entry[1])
    $specification = $versions.$key
    if (-not (Test-Path -LiteralPath $destination)) {
        & $Git @gitOptions clone --depth 1 --filter=blob:none --sparse $specification.repository $destination
        if ($LASTEXITCODE -ne 0) { throw "Clone failed: $key" }
    }
    $upstreamChanges = & $Git -C $destination status --porcelain
    if ($LASTEXITCODE -ne 0 -or $upstreamChanges) { throw "Invalid or dirty upstream directory: $destination" }
    & $Git @gitOptions -C $destination fetch --depth 1 origin $specification.commit
    if ($LASTEXITCODE -ne 0) { throw "Fetch failed: $key" }
    & $Git @gitOptions -C $destination checkout --detach $specification.commit
    if ($LASTEXITCODE -ne 0) { throw "Checkout failed: $key" }
    if ($key -eq 'deerflow') {
        & $Git @gitOptions -C $destination sparse-checkout set backend/packages/harness backend/packages/extension-api
    } else {
        & $Git @gitOptions -C $destination sparse-checkout set src
    }
    if ($LASTEXITCODE -ne 0) { throw "Sparse checkout failed: $key" }
}
if (-not (Test-Path -LiteralPath $environmentPython)) {
    & $Python312 -m venv $environmentRoot
    if ($LASTEXITCODE -ne 0) { throw 'Could not create integration venv' }
}
$actual = & $environmentPython -c 'import platform; print(platform.python_version())'
if ($LASTEXITCODE -ne 0 -or $actual -ne $spec.python_version) { throw 'Existing venv has wrong Python version' }
$pipArguments = @('-m', 'pip', 'install', '--disable-pip-version-check', '--requirement', 'requirements-integration.lock.txt')
if ($Proxy) { $pipArguments += @('--proxy', $Proxy) }
& $environmentPython @pipArguments
if ($LASTEXITCODE -ne 0) { throw 'Could not install locked dependencies' }
& $environmentPython -X utf8 scripts/check_environment.py --profile integration
if ($LASTEXITCODE -ne 0) { throw 'Integration environment does not match lock' }
Write-Output 'Ready. Base .venv unchanged. Run scripts/run_integration.py next.'
