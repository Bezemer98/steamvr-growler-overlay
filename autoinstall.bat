@echo off
setlocal
if /i "%~1"=="mfd-test" goto mfd
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\autoinstall-client.ps1"
set "result=%errorlevel%"
pause
exit /b %result%

:mfd
python "%~dp0scripts\mfd_test.py" "%~2" "%~3"
exit /b %errorlevel%
