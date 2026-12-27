$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$CompanionScript = Join-Path $Root "run_companion.ps1"
$DesktopScript = Join-Path $Root "run_jarvis.ps1"
Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-File", $CompanionScript
& $DesktopScript
