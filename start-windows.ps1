<#
  Licht Show on your own Windows PC, without Docker or a server.

  Start it with start-windows.bat, or with this file alone: it then downloads the rest itself.
    -Phone    also let phones and tablets on your network open the page
    -Port     another port than 8443 (the page itself uses the next one)
    -Update   get the newest version first
#>
param([switch]$Phone, [int]$Port = 8443, [switch]$Update)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$zip = 'https://github.com/CookieLoid/LichtShow/archive/refs/heads/main.zip'

function Get-App([string]$to) {
    Write-Host 'Downloading Licht Show...'
    $tmp = Join-Path $env:TEMP ('lichtshow-' + [guid]::NewGuid())
    New-Item -ItemType Directory $tmp | Out-Null
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest $zip -OutFile "$tmp\app.zip" -UseBasicParsing
        Expand-Archive "$tmp\app.zip" "$tmp\app"
        New-Item -ItemType Directory -Force $to | Out-Null
        Copy-Item (Join-Path (Get-ChildItem "$tmp\app" -Directory | Select-Object -First 1).FullName '*') $to -Recurse -Force
    } finally { Remove-Item $tmp -Recurse -Force }
}

function Find-Python {
    foreach ($name in 'py', 'python') {
        if (-not (Get-Command $name -ErrorAction SilentlyContinue)) { continue }
        $path = $null
        try { $path = & $name -c 'import sys; print(sys.executable if sys.version_info >= (3, 11) else 0)' } catch { continue }
        if ($LASTEXITCODE -eq 0 -and $path -and (Test-Path $path)) { return $path }
    }
}

# --- the app itself ---
$root = $PSScriptRoot
if (-not $root -or -not (Test-Path (Join-Path $root 'server\app.py'))) {
    $root = Join-Path $env:USERPROFILE 'Licht Show'
    if ($Update -or -not (Test-Path (Join-Path $root 'server\app.py'))) { Get-App $root }
} elseif ($Update) {
    if (Test-Path (Join-Path $root '.git')) { Write-Host 'This is a git folder: update it with git pull.' } else { Get-App $root }
}

# --- Python ---
$python = Find-Python
if (-not $python) {
    Write-Host 'Licht Show needs Python 3.11 or newer, and this PC does not have it yet.'
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { throw 'Install Python from https://www.python.org/downloads/ and start again.' }
    if ((Read-Host 'Install Python 3.13 now? (y/n)') -notmatch '^[yj]') { return }
    winget install --id Python.Python.3.13 --exact --source winget --scope user
    $python = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'
    if (-not (Test-Path $python)) { throw 'Python is not ready yet. Close this window and start again.' }
}

# --- its packages, in a folder of their own ---
$venv = Join-Path $root 'venv\Scripts\python.exe'
if (-not (Test-Path $venv)) { & $python -m venv (Join-Path $root 'venv') }
$want = ((Get-Content (Join-Path $root 'server\requirements*.txt')) + (Get-Content (Join-Path $root 'agent\requirements.txt'))) -join "`n"
$done = Join-Path $root 'venv\installed.txt'
if (-not (Test-Path $done) -or ((Get-Content $done) -join "`n") -ne $want) {
    Write-Host 'Installing components, this takes a minute the first time...'
    & $venv -m pip install -q --disable-pip-version-check -r (Join-Path $root 'server\requirements-windows.txt')
    if ($LASTEXITCODE) { throw 'Installing the components failed. Check your internet connection and start again.' }
    Set-Content $done $want -Encoding ascii
}

# --- start ---
$data = Join-Path $root 'data'
New-Item -ItemType Directory -Force $data | Out-Null
$link = Join-Path $data 'pc.json'
if (Test-Path $link) { Remove-Item $link }
$env:LOCAL = '1'; $env:PORT = "$Port"; $env:DATA_DIR = $data; $env:LICHTSHOW_PC = $link
$env:PHONE = if ($Phone) { '1' } else { '0' }
if (-not $env:MUSIC_DIR) { $env:MUSIC_DIR = [Environment]::GetFolderPath('MyMusic') }

$server = Start-Process $venv -ArgumentList '-u', 'app.py' -WorkingDirectory (Join-Path $root 'server') -NoNewWindow -PassThru
$null = $server.Handle
$sound = $null
try {
    for ($i = 0; $i -lt 120 -and -not (Test-Path $link) -and -not $server.HasExited; $i++) { Start-Sleep -Milliseconds 500 }
    if (-not (Test-Path $link)) { throw "The app did not start. Is port $Port already in use? Try: start-windows.bat -Port 8543" }
    Start-Sleep -Milliseconds 300
    $code = (Get-Content $link -Raw | ConvertFrom-Json).key
    $page = "http://127.0.0.1:$($Port + 1)/"
    if ($env:LICHTSHOW_NO_BROWSER -ne '1') { Start-Process ($page + '#code=' + $code) }
    Write-Host "`nLicht Show is running: $page"
    if ($Phone) {
        $ip = (Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway } | Select-Object -First 1).IPv4Address.IPAddress
        Write-Host "On your phone: https://${ip}:$Port  (Windows may ask whether Python may use your network)"
    }
    Write-Host "Keep this window open. Close it, or press Ctrl+C, to stop.`n"
    $sound = Start-Process $venv -ArgumentList '-u', 'pc.py' -WorkingDirectory (Join-Path $root 'agent') -NoNewWindow -PassThru
    $null = $sound.Handle
    $server.WaitForExit()
} finally {
    foreach ($p in $sound, $server) { if ($p -and -not $p.HasExited) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue } }
}
