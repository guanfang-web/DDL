@echo off
powershell -ExecutionPolicy Bypass -File "%~dp0scripts\build_windows.ps1" %*
pause
