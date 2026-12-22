param([switch]$MT5)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (!(Test-Path .venv\Scripts\python.exe)) {
    py -3.12 -m venv .venv
    if ($LASTEXITCODE) {throw 'Python 3.12 requis'}
}
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -r requirements.txt
if ($LASTEXITCODE) {throw 'Installation impossible'}
$env:MT5_DEMO='0'
if ($MT5) {
    & $python -m pip install MetaTrader5
    if ($LASTEXITCODE) {throw 'Module MT5 indisponible'}
    $env:MT5_DEMO='1'
}
$env:ATLAS_TOKEN = & $python -c 'import secrets; print(secrets.token_urlsafe(48))'
Write-Host "Jeton local temporaire : $env:ATLAS_TOKEN"
Write-Host 'Ouvrir http://127.0.0.1:8000'
& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
