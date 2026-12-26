<#
  Installs Licht Show on this PC for your own account, or brings it up to date. No administrator rights, no git.
  Get it with install-lichtshow.bat, or paste this in PowerShell:
    irm https://raw.githubusercontent.com/CookieLoid/LichtShow/main/install-lichtshow.ps1 | iex

  It downloads the app from GitHub, checks it, and only then puts it in place. Everything is in one folder: "Licht Show" in your user folder.
  Settings and learned songs are in "data" inside it and are never touched by an update.
    -Uninstall  removes the app, and asks whether your settings go too
    -Dir        another folder
    -AppOnly    only the files: no shortcuts, and don't start (used by start-windows.bat -Update)

  For testing, these variables replace the usual places: LICHTSHOW_ZIP, LICHTSHOW_SCRIPT, LICHTSHOW_DIR, LICHTSHOW_STARTMENU, LICHTSHOW_DESKTOP,
  LICHTSHOW_STARTUP, LICHTSHOW_PORT.
#>
param([switch]$Uninstall, [switch]$AppOnly, [string]$Dir)

function Use-Default($value, $default) { if ($value) { $value } else { $default } }

function Invoke-Retry([scriptblock]$do) {           # a virus scanner or a program that is just closing can hold a file for a moment
    for ($i = 1; ; $i++) { try { return & $do } catch { if ($i -ge 20) { throw }; Start-Sleep -Milliseconds 300 } }
}

function Remove-Folder([string]$path) {
    if (Test-Path -LiteralPath $path) { Invoke-Retry { Remove-Item -LiteralPath $path -Recurse -Force } }
}

function Test-Ours {          # is there a Licht Show in this folder, or what an earlier install or uninstall left of it?
    if (Test-Path -LiteralPath $mark) { return $true }
    foreach ($place in $root, $swap) {
        if ((Test-Path -LiteralPath "$place\server\app.py") -and ((Test-Path -LiteralPath "$place\start-windows.ps1") -or (Test-Path -LiteralPath "$place\agent\pc.py"))) { return $true }
    }
    return $false
}

function Get-Venvs {          # only the ones the app makes itself: "venv" and "venv-" with eight signs
    @(Get-ChildItem -LiteralPath $root -Directory -Filter 'venv*' | Where-Object { $_.Name -match '^venv(-[0-9a-f]{8})?$' })
}

function Stop-App {
    $mine = @(Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith("$root\venv", 'OrdinalIgnoreCase') })
    if (-not $mine) { return }
    Write-Host 'Licht Show is running: stopping it...'
    foreach ($p in $mine) { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue }
    foreach ($p in $mine) { Wait-Process -Id $p.ProcessId -Timeout 10 -ErrorAction SilentlyContinue }
}

function Get-NewVersion {
    $zip = Use-Default $env:LICHTSHOW_ZIP 'https://github.com/CookieLoid/LichtShow/archive/refs/heads/main.zip'
    Write-Host 'Downloading Licht Show...'
    Remove-Folder $new
    New-Item -ItemType Directory $new | Out-Null
    try { Invoke-WebRequest $zip -OutFile "$new\app.zip" -UseBasicParsing -TimeoutSec 30 }
    catch { throw "Could not download from $(([uri]$zip).Host) ($($_.Exception.Message.TrimEnd('.'))). Check your internet connection and try again." }
    try {
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [IO.Compression.ZipFile]::ExtractToDirectory("$new\app.zip", "$new\unpacked")
        $app = @(Get-ChildItem -LiteralPath "$new\unpacked" -Directory)[0].FullName
        foreach ($f in 'server\app.py', 'server\requirements-windows.txt', 'agent\pc.py', 'start-windows.ps1', 'install-lichtshow.ps1') {
            if (-not (Test-Path -LiteralPath (Join-Path $app $f))) { throw "$f is missing." }
        }
    } catch { throw "The download is damaged or not complete ($($_.Exception.GetBaseException().Message.TrimEnd('.'))). Try again." }
    $app
}

# The swap: old files go to "swap" and new ones come in, only by renaming. If it stops halfway, even by a power cut, "swap" is still there and
# everything is put back, now or the next time. Once complete, "swap" becomes "trash".
function Move-Whole([string]$from, [string]$to) {       # not Move-Item: that starts copying when a file is in use, and leaves half a folder behind
    Invoke-Retry { if ([IO.Directory]::Exists($from)) { [IO.Directory]::Move($from, $to) } else { [IO.File]::Move($from, $to) } }
}

function Restore-Old {
    if (-not (Test-Path -LiteralPath $swap)) { return }
    Stop-App
    Write-Host 'Putting the previous version back...'
    foreach ($item in Get-ChildItem -LiteralPath $swap -Force) {
        $to = Join-Path $root $item.Name
        Remove-Folder $to
        Move-Whole $item.FullName $to
    }
    Remove-Folder $swap
}

function Install-Version([string]$app) {
    foreach ($own in 'pc-config.json', 'server.txt', 'spotify-analyse') {       # what the sound program saved next to itself
        $file = Join-Path $root "agent\$own"
        if (Test-Path -LiteralPath $file) { Copy-Item -LiteralPath $file (Join-Path $app 'agent') -Recurse -Force }
    }
    Remove-Folder $trash
    New-Item -ItemType Directory $swap | Out-Null
    try {
        foreach ($item in Get-ChildItem -LiteralPath $app -Force) {
            $to = Join-Path $root $item.Name
            if (Test-Path -LiteralPath $to) { Move-Whole $to (Join-Path $swap $item.Name) }
            Move-Whole $item.FullName $to
        }
        Move-Whole $swap $trash
    } catch {
        $why = $_.Exception.Message
        Restore-Old
        throw "The new version could not be put in place ($($why.TrimEnd('.'))). The previous version is back."
    }
}

function New-Link([string]$folder, [string]$name, [string]$script, [int]$window = 1) {
    New-Item -ItemType Directory -Force $folder | Out-Null
    $file = Join-Path $folder "$name.lnk"
    [IO.File]::WriteAllBytes($file, [byte[]]@())
    $link = (New-Object -ComObject Shell.Application).NameSpace($folder).ParseName("$name.lnk").GetLink        # unlike WScript.Shell this can write any letter in a path
    $link.Path = Join-Path $PSHOME 'powershell.exe'
    $link.Arguments = "-NoProfile -ExecutionPolicy Bypass -File $script"
    $link.WorkingDirectory = $env:USERPROFILE
    $link.ShowCommand = $window
    $link.SetIconLocation((Join-Path $root 'server\static\icon.ico'), 0)
    $link.Save($file)
}

function Add-Shortcuts {
    $first = -not (Test-Path -LiteralPath $menu)
    $start = "`"$root\start-windows.ps1`""
    $setup = "`"$root\install-lichtshow.ps1`""
    New-Link $menu 'Licht Show' $start
    New-Link $menu 'Licht Show with phone or tablet' "$start -Phone"
    New-Link $menu 'Update Licht Show' $setup
    New-Link $menu 'Uninstall Licht Show' "$setup -Uninstall"
    if (-not $first) { return }             # an update leaves your choices alone
    New-Link $desktop 'Licht Show' $start
    if ((Read-Host 'Start Licht Show by itself when you sign in to Windows? (y/n)') -match '^\s*[yjo]') { New-Link $startup 'Licht Show' "$start -NoBrowser" 7 }
}

function Remove-App {
    if (-not (Test-Ours)) { throw "There is no Licht Show in $root. Nothing was removed." }
    if ((Read-Host "Remove Licht Show from $root`? (y/n)") -notmatch '^\s*[yjo]') { Write-Host 'Nothing was removed.'; return }
    $data = Join-Path $root 'data'
    $all = (Test-Path -LiteralPath $data) -and (Read-Host 'Also delete your settings, the connection to your lights and all learned songs? This cannot be undone. (y/n)') -match '^\s*[yjo]'
    Stop-App
    foreach ($link in (Join-Path $desktop 'Licht Show.lnk'), (Join-Path $startup 'Licht Show.lnk')) { if (Test-Path -LiteralPath $link) { Remove-Item -LiteralPath $link } }
    Remove-Folder $menu
    # only what belongs to the app, by name: whatever else you put in this folder stays
    $names = 'server', 'agent', 'docs', 'spicetify', 'tests', '.dockerignore', '.gitattributes', '.gitignore', 'docker-compose.yml', 'Dockerfile', 'LICENSE', 'README.md', 'PRIVACY.md', 'TERMS.md',
        'start-windows.bat', 'start-windows.ps1', 'install-lichtshow.bat', 'install-lichtshow.ps1', 'new', 'swap', 'trash', 'log'
    if ($all) { $names += 'data' }
    if ($all -or -not (Test-Path -LiteralPath $data)) { $names += Split-Path $mark -Leaf }
    $names += @(Get-Venvs | ForEach-Object Name)
    foreach ($name in $names) { Remove-Folder (Join-Path $root $name) }
    if (-not (Get-ChildItem -LiteralPath $root -Force)) { Invoke-Retry { Remove-Item -LiteralPath $root } }
    Write-Host "`nLicht Show is removed."
    if (-not $all -and (Test-Path -LiteralPath $data)) { Write-Host "Your settings and learned songs are still in $data" }
    Write-Host 'Python itself stays, other programs may use it. You can remove it under Settings > Apps.'
}

function Install-LichtShow {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    if ($Dir -match '[\[\]]') { throw "The name of the folder cannot have square brackets: $Dir. Choose another folder." }
    $root = [IO.Path]::GetFullPath($Dir).TrimEnd('\')
    $menu = Join-Path (Use-Default $env:LICHTSHOW_STARTMENU ([Environment]::GetFolderPath('Programs'))) 'Licht Show'
    $desktop = Use-Default $env:LICHTSHOW_DESKTOP ([Environment]::GetFolderPath('Desktop'))
    $startup = Use-Default $env:LICHTSHOW_STARTUP ([Environment]::GetFolderPath('Startup'))
    $new = "$root\new"; $swap = "$root\swap"; $trash = "$root\trash"; $log = "$root\log"; $mark = "$root\.licht-show"
    if (Test-Path -LiteralPath "$root\.git") { throw "$root is a git folder: update it with git pull." }
    if ($Uninstall) { Remove-App; return }

    if (-not (Test-Ours) -and (Test-Path -LiteralPath $root) -and (Get-ChildItem -LiteralPath $root -Force | Select-Object -First 1)) {
        throw "$root already has other files in it, and installing here could replace them. Nothing was changed. Choose an empty or a new folder, for example $root\Licht Show"
    }
    New-Item -ItemType Directory -Force $log | Out-Null
    [IO.File]::WriteAllText($mark, "This folder belongs to Licht Show. The installer looks for this file before it changes anything here.")
    try { $busy = [IO.File]::Open("$log\install.lock", 'OpenOrCreate', 'ReadWrite', 'None') } catch { throw 'The installer is already running in another window.' }
    try {
        Start-Transcript "$log\install.txt" -Force | Out-Null
        try {
            Restore-Old
            $had = Test-Path -LiteralPath "$root\server\app.py"
            Write-Host $(if ($had) { "Updating Licht Show in $root" } else { "Installing Licht Show in $root" })
            $app = Get-NewVersion
            $venv = & (Join-Path $app 'start-windows.ps1') -Prepare -Base $root
            Stop-App
            Install-Version $app
            foreach ($old in Get-Venvs) { if ($old.FullName -ne $venv) { try { Remove-Folder $old.FullName } catch {} } }
            if (-not $AppOnly) { try { Add-Shortcuts } catch { Write-Host "The shortcuts could not be made ($($_.Exception.Message)) Start the app with $root\start-windows.bat" } }
            Write-Host "`nLicht Show is $(if ($had) { 'up to date' } else { 'installed' })."
        } catch {
            Write-Host "`n$($_.Exception.Message)" -ForegroundColor Yellow
            if ($had) { Write-Host 'The version you have still works, and your settings are unchanged.' }
            Write-Host "Details are in the folder $log"
            throw 'told'
        } finally {
            foreach ($left in $new, $trash) { try { Remove-Folder $left } catch {} }
            Stop-Transcript | Out-Null
        }
    } finally { $busy.Close() }
}

if (-not $PSCommandPath) {          # pasted in PowerShell with "irm ... | iex": run it as a file, so nothing changes in your own window
    $file = Join-Path $env:TEMP 'install-lichtshow.ps1'
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest (Use-Default $env:LICHTSHOW_SCRIPT 'https://raw.githubusercontent.com/CookieLoid/LichtShow/main/install-lichtshow.ps1') -OutFile $file -UseBasicParsing -ErrorAction Stop
    powershell -NoProfile -ExecutionPolicy Bypass -File $file
    return
}
if (-not $Dir) {                    # an installed copy of this file works on its own folder
    $Dir = if (Test-Path (Join-Path $PSScriptRoot 'server\app.py')) { $PSScriptRoot } else { Use-Default $env:LICHTSHOW_DIR (Join-Path $env:USERPROFILE 'Licht Show') }
}
try { Install-LichtShow } catch {
    if ($_.Exception.Message -ne 'told') { Write-Host "`n$($_.Exception.Message)" -ForegroundColor Yellow }
    if ($AppOnly) { return }
    try { Read-Host 'Press Enter to close' | Out-Null } catch {}
    exit 2
}
if ($AppOnly) { return }
if ($Uninstall) { Read-Host 'Press Enter to close' | Out-Null; return }
& (Join-Path $Dir 'start-windows.ps1')
