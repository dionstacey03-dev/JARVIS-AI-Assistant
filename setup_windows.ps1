[CmdletBinding()]
param(
    [switch]$WithGoogle,
    [switch]$WithOCR,
    [switch]$WithOfflineVoice
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

Write-Host "JARVIS Windows setup" -ForegroundColor Cyan
$PythonExe = $null
$Launcher = Get-Command py -ErrorAction SilentlyContinue
if ($Launcher) {
    foreach ($Version in @("3.13", "3.12", "3.11", "3.14")) {
        try {
            $Candidate = & py "-$Version" -c "import sys; print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $Candidate) {
                $PythonExe = $Candidate.Trim()
                break
            }
        } catch {}
    }
}
if (-not $PythonExe) {
    $PythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if ($PythonCommand) { $PythonExe = $PythonCommand.Source }
}
if (-not $PythonExe) {
    throw "Python 3.11 or newer was not found. Install Python 3.13 (recommended) and rerun."
}
$VersionText = & $PythonExe -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
$VersionParts = $VersionText.Split(".")
if ([int]$VersionParts[0] -ne 3 -or [int]$VersionParts[1] -lt 11) {
    throw "JARVIS requires Python 3.11 or newer. Detected $VersionText."
}
if ([int]$VersionParts[1] -ge 14) {
    Write-Warning "Python 3.14 selected. If PyAudio has no compatible wheel, install Python 3.13 and rerun this script."
}

$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    & $PythonExe -m venv (Join-Path $Root ".venv")
}
& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -r (Join-Path $Root "requirements.txt")
& $VenvPython -m pip install -r (Join-Path $Root "local_companion\requirements.txt")

if ($WithGoogle) {
    & $VenvPython -m pip install -r (Join-Path $Root "requirements-google.txt")
}
if ($WithOCR) {
    & $VenvPython -m pip install -r (Join-Path $Root "requirements-vision.txt")
    Write-Warning "OCR also requires the separate Tesseract OCR engine to be installed on Windows."
}
if ($WithOfflineVoice) {
    & $VenvPython -m pip install -r (Join-Path $Root "requirements-voice-offline.txt")
}

$RootEnv = Join-Path $Root ".env"
if (-not (Test-Path $RootEnv)) {
    Copy-Item (Join-Path $Root ".env.example") $RootEnv
    Write-Host "Created .env from .env.example. Add optional provider credentials there."
}

$CompanionEnv = Join-Path $Root "local_companion\.env"
if (-not (Test-Path $CompanionEnv)) {
    $Content = Get-Content (Join-Path $Root "local_companion\.env.example") -Raw
    $Bytes = New-Object byte[] 48
    $Rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $Rng.GetBytes($Bytes) } finally { $Rng.Dispose() }
    $Token = [Convert]::ToBase64String($Bytes).TrimEnd("=").Replace("+", "-").Replace("/", "_")
    $Content = [regex]::Replace($Content, "(?m)^JARVIS_COMPANION_TOKEN=.*$", "JARVIS_COMPANION_TOKEN=$Token")
    [System.IO.File]::WriteAllText($CompanionEnv, $Content, [System.Text.UTF8Encoding]::new($false))
    Write-Host "Created local_companion\.env with a fresh private token."
}

Write-Host ""
Write-Host "Setup complete." -ForegroundColor Green
Write-Host "1. Install/start Ollama, then run: ollama pull llama3"
Write-Host "2. For screen vision, run: ollama pull llava"
Write-Host "3. Copy JARVIS_COMPANION_TOKEN from local_companion\.env into the dashboard Assistant tab."
Write-Host "4. Start the companion with .\run_companion.ps1"
Write-Host "5. Start the desktop app with .\run_jarvis.ps1"
