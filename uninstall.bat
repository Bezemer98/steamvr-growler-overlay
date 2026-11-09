@echo off
setlocal
if "%~1"=="" (
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\uninstall-native-panel.ps1"
) else (
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\uninstall-native-panel.ps1" -DcsProfile "%~1"
)
set "result=%errorlevel%"
pause
exit /b %result%
