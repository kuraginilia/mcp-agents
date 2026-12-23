param([string]$Channel = 'msedge')
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
& '.\.venv\Scripts\python.exe' scripts/e2e.py pro --channel $Channel
exit $LASTEXITCODE
