@echo off
setlocal
call "%~dp0autoinstall.bat" mfd-test remove
set "result=%errorlevel%"
pause
exit /b %result%
