$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$CompanionScript = Join-Path $Root "run_companion.ps1"
$DesktopScript = Join-Path $Root "run_jarvis.ps1"
$CompanionArgument = '"' + $CompanionScript + '"'
Start-Process -FilePath "powershell.exe" -ArgumentList @("-NoExit", "-ExecutionPolicy", "Bypass", "-File", $CompanionArgument)
& $DesktopScript
