@echo off
rem  Puts the sound program of Licht Show on this PC, without a window and starting with Windows. See install-sound.ps1.
title Licht Show Sound
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install-sound.ps1" %*
pause
