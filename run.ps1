param([ValidateSet('lite','pro')][string]$App = 'lite')
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw 'Сначала выполните .\setup.ps1' }
if ($App -eq 'pro' -and -not (Test-Path 'pro\data\requests.xlsx')) {
    & $python scripts/reset_pro.py --example
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
$port = if ($App -eq 'lite') { 8020 } else { 8021 }
& $python -m uvicorn "${App}.app:app" --host 127.0.0.1 --port $port
