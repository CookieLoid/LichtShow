<#
  Installs the sound program on this PC, for when the app itself runs on a server. It then starts with Windows, without a window.
  Start it with install-sound.bat. Run it again to update; the pairing with your server stays.
    -Dir        another folder than "Licht Show Sound" in your user folder
    -Server     address of the server, for example 192.168.1.20:8443 (otherwise it asks)
    -Pairing    a pc-config.json from an earlier place, so you don't have to pair again
    -Uninstall  stops the program and removes it

  For testing, LICHTSHOW_STARTUP replaces the folder with programs that start with Windows.
#>
param([string]$Dir = (Join-Path $env:USERPROFILE 'Licht Show Sound'), [string]$Server, [string]$Pairing, [switch]$Uninstall)
$ErrorActionPreference = 'Stop'
$env:PYTHON_MANAGER_AUTOMATIC_INSTALL = 'false'       # looking for Python must not install one
$files = 'pc.py', 'video.py', 'sound.pyw', 'requirements.txt', 'install-sound.ps1', 'install-sound.bat'

function Stop-Sound {
    Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -and $_.CommandLine.IndexOf("$Dir\sound.pyw", [StringComparison]::OrdinalIgnoreCase) -ge 0 } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; Wait-Process -Id $_.ProcessId -Timeout 10 -ErrorAction SilentlyContinue }
}

function Find-Python {
    $ErrorActionPreference = 'Continue'
    $list = @(foreach ($hive in 'HKCU:', 'HKLM:') {
        Get-ChildItem "$hive\Software\Python\PythonCore" -ErrorAction SilentlyContinue | ForEach-Object {
            (Get-ItemProperty (Join-Path $_.PSPath 'InstallPath') -ErrorAction SilentlyContinue).ExecutablePath
        }
    }) + @(Get-Command python -All -CommandType Application -ErrorAction SilentlyContinue | ForEach-Object Source)
    foreach ($exe in $list) {
        if (-not $exe -or -not (Test-Path -LiteralPath $exe)) { continue }
        & $exe -c 'import sys, venv; sys.exit(sys.version_info < (3, 11) or sys.maxsize < 2**32)' 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) { return $exe }
    }
}

function Install-Sound {
    New-Item -ItemType Directory -Force $Dir | Out-Null
    Stop-Sound
    if ($PSScriptRoot -ne $Dir) { foreach ($f in $files) { Copy-Item -LiteralPath (Join-Path $PSScriptRoot $f) $Dir -Force } }
    $exe = "$Dir\venv\Scripts\python.exe"; $list = "$Dir\requirements.txt"; $done = "$Dir\venv\installed.txt"
    if (-not (Test-Path -LiteralPath $done) -or (Get-FileHash -LiteralPath $list).Hash -ne (Get-FileHash -LiteralPath $done).Hash) {
        $python = Find-Python
        if (-not $python) { throw 'This needs Python 3.11 or newer (64-bit). Get it from https://www.python.org/downloads/ and start again.' }
        Write-Host 'Installing components, this takes a minute the first time...'
        & $python -m venv "$Dir\venv" | Out-Host
        if ($LASTEXITCODE) { throw "Python could not make its folder $Dir\venv." }
        & $exe -m pip install -q --disable-pip-version-check --prefer-binary -r $list | Out-Host
        if ($LASTEXITCODE) { throw 'Installing the components failed. Check your internet connection and start again.' }
        Copy-Item -LiteralPath $list $done
    }
    if ($Pairing) { Copy-Item -LiteralPath $Pairing "$Dir\pc-config.json" -Force }
    if ($Server) { [IO.File]::WriteAllText("$Dir\server.txt", $Server) }
    if (-not (Test-Path -LiteralPath "$Dir\pc-config.json")) {      # the first time: the page asks whether this PC may connect
        & $exe "$Dir\pc.py" --pair | Out-Host
        if (-not (Test-Path -LiteralPath "$Dir\pc-config.json")) { throw 'This PC is not paired with the server yet. Start again to try once more.' }
    }
    New-Item -ItemType Directory -Force $startup | Out-Null
    $s = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
    $s.TargetPath = "$Dir\venv\Scripts\pythonw.exe"
    $s.Arguments = "`"$Dir\sound.pyw`""
    $s.WorkingDirectory = $Dir
    $s.Description = 'Sends the sound of this PC to Licht Show'
    $s.Save()
    Start-Process "$Dir\venv\Scripts\pythonw.exe" -ArgumentList "`"$Dir\sound.pyw`"" -WorkingDirectory $Dir
    Write-Host "The sound program runs in the background and starts with Windows. It is in $Dir, and says what it does in sound.log."
}

function Remove-Sound {
    if (-not (Test-Path -LiteralPath "$Dir\sound.pyw")) { throw "There is no sound program in $Dir. Nothing was removed." }
    Stop-Sound
    # only what belongs to the program, by name: whatever else is in this folder stays
    foreach ($item in @($link) + @($files + 'venv', 'pc-config.json', 'server.txt', 'sound.log', '__pycache__' | ForEach-Object { "$Dir\$_" })) {
        if (Test-Path -LiteralPath $item) { Remove-Item -LiteralPath $item -Recurse -Force }
    }
    if (-not (Get-ChildItem -LiteralPath $Dir -Force)) { Remove-Item -LiteralPath $Dir }
    Write-Host 'The sound program is removed.'
}

$Dir = [IO.Path]::GetFullPath($Dir).TrimEnd('\')
$startup = if ($env:LICHTSHOW_STARTUP) { $env:LICHTSHOW_STARTUP } else { [Environment]::GetFolderPath('Startup') }
$link = Join-Path $startup 'Licht Show Sound.lnk'
try { if ($Uninstall) { Remove-Sound } else { Install-Sound } } catch {
    Write-Host "`n$($_.Exception.Message)" -ForegroundColor Yellow
    exit 1
}
