$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { throw "Virtual environment missing. Run .\setup_windows.ps1 first." }
if (-not (Test-Path (Join-Path $Root ".env"))) { throw "Root .env missing. Run .\setup_windows.ps1 first." }
Set-Location $Root
& $Python (Join-Path $Root "jarvis.py")
