@echo off
setlocal
if "%~1"=="" goto probe
if /i "%~1"=="probe" goto probe
echo Usage: install.bat [probe] ["path to your Saved Games DCS profile"]
exit /b 2

:probe
set "profile=%USERPROFILE%\Saved Games\DCS"
if not "%~2"=="" set "profile=%~2"
if not exist "%profile%\" (
    echo DCS profile not found: "%profile%"
    echo Supply the active profile as the second argument.
    exit /b 1
)
set "hooks=%profile%\Scripts\Hooks"
if not exist "%hooks%\" mkdir "%hooks%"
if not exist "%hooks%\" exit /b 1
copy /Y "%~dp0dcs\Growler_EWSessionProbe.lua" "%hooks%\Growler_EWSessionProbe.lua" >nul
if errorlevel 1 (
    echo Probe install failed.
    exit /b 1
)
echo Read-only Growler probe installed in "%hooks%".
echo Restart DCS, join the test server on 4G, and stay connected for 40 seconds.
echo Report the GrowlerEWProbe lines in "%profile%\Logs\dcs.log".
if "%~1"=="" pause
