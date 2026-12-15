@echo off
setlocal
call "%~dp0autoinstall.bat" mfd-test install
set "result=%errorlevel%"
pause
exit /b %result%
