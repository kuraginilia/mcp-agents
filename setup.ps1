$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:UV_CACHE_DIR = Join-Path $PSScriptRoot '.uv-cache'
uv venv --allow-existing --python 3.14
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
uv pip sync requirements.lock
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& '.\.venv\Scripts\python.exe' scripts/reset_pro.py --example
exit $LASTEXITCODE
