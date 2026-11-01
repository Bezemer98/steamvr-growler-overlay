@echo off
setlocal
pushd "%~dp0" || exit /b 1
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\update-dcs-server.ps1" %*
set "GROWLER_UPDATE_EXIT=%ERRORLEVEL%"
echo.
if not "%GROWLER_UPDATE_EXIT%"=="0" echo Growler server update failed. Read the error above.
popd
pause
exit /b %GROWLER_UPDATE_EXIT%
