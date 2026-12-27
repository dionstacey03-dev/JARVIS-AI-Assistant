$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$EnvFile = Join-Path $Root "local_companion\.env"
if (-not (Test-Path $Python)) { throw "Virtual environment missing. Run .\setup_windows.ps1 first." }
if (-not (Test-Path $EnvFile)) { throw "Local companion .env missing. Run .\setup_windows.ps1 first." }
Set-Location $Root
& $Python -m uvicorn local_companion.app:app --host 127.0.0.1 --port 8765 --env-file $EnvFile
