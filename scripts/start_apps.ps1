$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$python = Join-Path $root '.venv\Scripts\python.exe'
$runtime = Join-Path $root '.runtime'
New-Item -ItemType Directory -Force -Path $runtime > $null
foreach ($app in @('lite','pro')) {
    $port = if ($app -eq 'lite') { 8020 } else { 8021 }
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
        throw "Порт $port уже занят. Не запускаю второй процесс."
    }
    $process = Start-Process -FilePath $python -ArgumentList @('-m','uvicorn',"${app}.app:app",'--host','127.0.0.1','--port',"$port") `
        -WorkingDirectory $root -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $runtime "$app.stdout.log") `
        -RedirectStandardError (Join-Path $runtime "$app.stderr.log")
    $process.Id | Set-Content (Join-Path $runtime "$app.pid")
    Write-Output "$app started: http://127.0.0.1:$port (PID $($process.Id))"
}
