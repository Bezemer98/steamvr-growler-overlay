@echo off
setlocal
if /i "%~1"=="mfd-test" goto mfd
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\autoinstall-client.ps1"
set "result=%errorlevel%"
pause
exit /b %result%

:mfd
set "mode=%~2"
if not defined mode set "mode=install"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\autoinstall-mfd.ps1" -Mode "%mode%" -Player "%~3" -DcsRoot "%~4"
exit /b %errorlevel%
