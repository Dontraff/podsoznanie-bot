$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:PYTHONPATH = $PSScriptRoot
$py = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
& $py (Join-Path $PSScriptRoot 'tests\test_core.py')
$code = $LASTEXITCODE
Write-Output "EXIT_CODE: $code"
exit $code
