@echo off
rem  Licht Show for Windows. This small file gets the installer from GitHub and runs it; no administrator rights needed.
rem  What the installer does is readable here: https://github.com/CookieLoid/LichtShow/blob/main/install-lichtshow.ps1
setlocal
title Licht Show
if not defined LICHTSHOW_SCRIPT set "LICHTSHOW_SCRIPT=https://raw.githubusercontent.com/CookieLoid/LichtShow/main/install-lichtshow.ps1"
echo Getting the Licht Show installer...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor 3072; $f = Join-Path $env:TEMP 'install-lichtshow.ps1'; try { Invoke-WebRequest $env:LICHTSHOW_SCRIPT -OutFile $f -UseBasicParsing -TimeoutSec 30 } catch { Write-Host ('Could not reach GitHub: ' + $_.Exception.Message); Write-Host 'Check your internet connection and double-click this file again.'; exit 1 }; & $f; exit $LASTEXITCODE"
if errorlevel 1 if not errorlevel 2 pause
