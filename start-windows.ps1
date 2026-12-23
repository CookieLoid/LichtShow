<#
  Licht Show on your own Windows PC, without Docker or a server.

  Start it with start-windows.bat, or from the Start menu after install-lichtshow.bat.
    -Phone      also let phones and tablets on your network open the page
    -Port       another port than 8443 (the page itself uses the next one)
    -NoBrowser  don't open the page
    -Update     get the newest version first
#>
param([switch]$Phone, [int]$Port = $env:LICHTSHOW_PORT, [switch]$NoBrowser, [switch]$Update, [switch]$Prepare, [string]$Base)      # Prepare and Base: for the installer
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$env:PYTHONIOENCODING = 'utf-8:replace'
$env:PYTHON_MANAGER_AUTOMATIC_INSTALL = 'false'       # looking for Python must not install one: we ask first

function Test-Python([string]$exe, [string]$code) {
    $ErrorActionPreference = 'Continue'
    try { & $exe -c $code 2>$null | Out-Null; $LASTEXITCODE -eq 0 } catch { $false }
}

function Find-Python {
    $found = foreach ($hive in 'HKCU:', 'HKLM:') {
        Get-ChildItem "$hive\Software\Python\PythonCore" -ErrorAction SilentlyContinue | Where-Object { $_.PSChildName -match '^3\.\d+$' } | ForEach-Object {
            $key = Get-ItemProperty (Join-Path $_.PSPath 'InstallPath') -ErrorAction SilentlyContinue
            $exe = if ($key.ExecutablePath) { $key.ExecutablePath } elseif ($key.'(default)') { Join-Path $key.'(default)' 'python.exe' }
            if ($exe) { [pscustomobject]@{ Exe = $exe; Rank = [array]::IndexOf(@('3.13', '3.12', '3.14', '3.11'), $_.PSChildName) -band 15 } }     # newer than these: last
        }
    }
    $list = @($found | Sort-Object Rank | ForEach-Object Exe) + @(Get-Command python -All -CommandType Application -ErrorAction SilentlyContinue | ForEach-Object Source)
    foreach ($exe in $list) {
        if ((Test-Path -LiteralPath $exe) -and (Test-Python $exe 'import sys, venv; sys.exit(sys.version_info < (3, 11) or sys.maxsize < 2**32)')) { return $exe }
    }
}

function Get-Python {
    $python = Find-Python
    if ($python) { return $python }
    Write-Host "`nLicht Show needs Python 3.11 or newer (64-bit), a free programming language. This PC does not have it yet."
    $self = 'Install Python yourself from https://www.python.org/downloads/ and start again.'
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { throw $self }
    Write-Host 'Windows can get Python 3.13 now, with winget: only for your account, without administrator rights. You can remove it later under Settings > Apps.'
    if ((Read-Host 'Install Python now? (y/n)') -notmatch '^\s*[yjo]') { throw "Nothing was installed. $self" }
    Start-Process winget -ArgumentList 'install --id Python.Python.3.13 --exact --source winget --scope user' -NoNewWindow -Wait
    $python = Find-Python
    if (-not $python) { throw "Installing Python did not work. $self" }
    $python
}

function Get-Packages {
    # The packages live in a folder of their own, named after the list: a new version of the app with another list never touches the packages of the old one.
    $want = ((Get-Content (Join-Path $root 'server\requirements*.txt')) + (Get-Content (Join-Path $root 'agent\requirements.txt'))) -join "`n"
    $hash = [BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes($want))).Replace('-', '').Substring(0, 8).ToLower()
    $venv = Join-Path $Base "venv-$hash"
    $exe = Join-Path $venv 'Scripts\python.exe'
    $done = Join-Path $venv 'installed.txt'
    if (-not (Test-Path $done) -or -not (Test-Python $exe 'import aiohttp')) {       # unfinished, or its Python is gone
        $python = Get-Python
        Write-Host 'Installing components, this takes a few minutes the first time...'
        if (Test-Path $done) { Remove-Item $done }
        & $python -m venv --clear $venv | Out-Host
        if ($LASTEXITCODE) { throw "Python could not make its folder $venv." }
        $ErrorActionPreference = 'Continue'             # what pip says on its error channel is not an error of this script
        & $exe -m pip install -q --disable-pip-version-check --prefer-binary --timeout 20 --retries 2 -r (Join-Path $root 'server\requirements-windows.txt') 2>&1 |
            ForEach-Object { "$_" } | Tee-Object (Join-Path $log 'pip.txt') | Out-Host
        if ($LASTEXITCODE) { throw 'Installing the components failed. Check your internet connection and start again.' }
        Set-Content $done $want -Encoding ascii
    }
    $venv
}

function Test-Port([int]$p) {
    $address = if ($Phone) { [Net.IPAddress]::Any } else { [Net.IPAddress]::Loopback }
    $l = New-Object Net.Sockets.TcpListener $address, $p
    $l.ExclusiveAddressUse = $true
    try { $l.Start(); $true } catch { $false } finally { $l.Stop() }
}

function Get-FreePort {
    if ($Port) { $try = @($Port) } else { $try = 8443, 8543, 8643, 8743 }
    if (-not (Test-Port $try[0])) {             # perhaps still our own app, left behind by a window that was forced to stop
        Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith("$Base\venv", 'OrdinalIgnoreCase') } |
            ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; Start-Sleep 1 }
    }
    foreach ($p in $try) {
        if ((Test-Port $p) -and (Test-Port ($p + 1))) { return $p }
        $id = Get-NetTCPConnection -State Listen -LocalPort $p, ($p + 1) -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty OwningProcess
        $who = if ($id) { (Get-Process -Id $id -ErrorAction SilentlyContinue).ProcessName }
        Write-Host "Port $p or $($p + 1) is not available$(if ($who) { " (in use by $who)" })."
    }
    throw 'Licht Show needs two free ports. Close the other program, or choose another port: start-windows.bat -Port 9443'
}

function Open-Page {
    $pc = Get-Content $link -Raw | ConvertFrom-Json
    $page = "http://127.0.0.1:$([int]($pc.server -split ':')[-1] + 1)/"
    if (-not $NoBrowser -and $env:LICHTSHOW_NO_BROWSER -ne '1') { Start-Process ($page + '#code=' + $pc.key) }
    $page
}

function Start-Part([string]$folder, [string]$file, [string]$name) {
    $p = Start-Process (Join-Path $venv 'Scripts\python.exe') -ArgumentList '-u', $file -WorkingDirectory (Join-Path $root $folder) -NoNewWindow -PassThru `
        -RedirectStandardOutput (Join-Path $log "$name.txt") -RedirectStandardError (Join-Path $log "$name-errors.txt")
    $null = $p.Handle
    $p
}

function Start-Show {
    $data = Join-Path $Base 'data'
    New-Item -ItemType Directory -Force $data | Out-Null
    $link = Join-Path $data 'pc.json'
    $lock = $server = $sound = $null
    try { $lock = [IO.File]::Open((Join-Path $data 'running.lock'), 'OpenOrCreate', 'ReadWrite', 'None') } catch [IO.IOException] {}
    if (-not $lock) {
        for ($i = 0; $i -lt 60 -and -not (Test-Path $link); $i++) { Start-Sleep -Milliseconds 500 }
        Write-Host "Licht Show is already running: $(Open-Page)"
        Start-Sleep 2
        return
    }
    try {
        if (Test-Path $link) { Remove-Item $link }
        $venv = Get-Packages
        $Port = Get-FreePort
        $env:LOCAL = '1'; $env:PORT = "$Port"; $env:DATA_DIR = $data; $env:LICHTSHOW_PC = $link
        $env:PHONE = if ($Phone) { '1' } else { '0' }
        if (-not $env:MUSIC_DIR) { $env:MUSIC_DIR = [Environment]::GetFolderPath('MyMusic') }
        Write-Host 'Starting...'
        $server = Start-Part 'server' 'app.py' 'show'
        for ($i = 0; $i -lt 120 -and -not (Test-Path $link) -and -not $server.HasExited; $i++) { Start-Sleep -Milliseconds 500 }
        if (-not (Test-Path $link)) {
            Get-Content (Join-Path $log 'show-errors.txt') -Tail 5 -ErrorAction SilentlyContinue | Write-Host
            throw 'The app did not start.'
        }
        Start-Sleep -Milliseconds 300
        $page = Open-Page
        $Host.UI.RawUI.WindowTitle = 'Licht Show is running - close this window to stop'
        Write-Host "`nLicht Show is running: $page"
        if ($Phone) {
            $ip = (Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway } | Select-Object -First 1).IPv4Address.IPAddress
            Write-Host "On your phone: https://${ip}:$Port  (Windows may ask whether Python may use your network)"
        }
        Write-Host "Keep this window open. Close it, or press Ctrl+C, to stop.`n"
        $sound = Start-Part 'agent' 'pc.py' 'sound'
        $server.WaitForExit()
        if ($server.ExitCode -notin 0, -1) { throw "The app stopped unexpectedly (code $($server.ExitCode))." }     # -1: stopped on purpose, by the installer
    } finally {
        foreach ($p in $sound, $server) { if ($p -and -not $p.HasExited) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue } }
        if (Test-Path $link) { Remove-Item $link -ErrorAction SilentlyContinue }
        $lock.Close()
    }
}

$root = $PSScriptRoot
if (-not $Base) { $Base = $root }
$log = Join-Path $Base 'log'
if ($Prepare) {                 # the installer: get everything ready and check that this version really starts, answer with the folder of the packages
    $venv = Get-Packages
    Push-Location (Join-Path $root 'server')
    try { & (Join-Path $venv 'Scripts\python.exe') -c 'import app' | Out-Host } finally { Pop-Location }
    if ($LASTEXITCODE) { throw 'This version does not work on this PC.' }
    return $venv
}
try {
    if (-not (Test-Path (Join-Path $root 'server\app.py'))) {                  # this file on its own
        $setup = Join-Path $env:TEMP 'install-lichtshow.ps1'
        $from = if ($env:LICHTSHOW_SCRIPT) { $env:LICHTSHOW_SCRIPT } else { 'https://raw.githubusercontent.com/CookieLoid/LichtShow/main/install-lichtshow.ps1' }
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest $from -OutFile $setup -UseBasicParsing -TimeoutSec 30
        & $setup
        return
    }
    New-Item -ItemType Directory -Force $log | Out-Null
    if ($Update) {
        if (Test-Path (Join-Path $root '.git')) { Write-Host 'This is a git folder: update it with git pull.' }
        else {
            & (Join-Path $root 'install-lichtshow.ps1') -Dir $root -AppOnly
            $null = $PSBoundParameters.Remove('Update')
            & (Join-Path $root 'start-windows.ps1') @PSBoundParameters         # the new version of this file
            return
        }
    }
    Start-Show
} catch {
    Write-Host "`n$($_.Exception.Message)" -ForegroundColor Yellow
    if (Test-Path $log) { Write-Host "Details are in the folder $log" }
    try { Read-Host 'Press Enter to close' | Out-Null } catch {}
    exit 2
}
