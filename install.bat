@echo off
setlocal
if "%~1"=="" goto probe
if /i "%~1"=="probe" goto probe
if /i "%~1"=="native" goto native
echo Usage: install.bat [probe] ["path to your Saved Games DCS profile"]
echo        install.bat native ["path to DCS.exe"] ["path to your Saved Games DCS profile"]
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
exit /b 0

:native
set "game=%~2"
set "profile=%~3"
if not defined profile set "profile=%USERPROFILE%\Saved Games\DCS"
if not defined game set "game=%ProgramFiles%\Eagle Dynamics\DCS World\bin\DCS.exe"
if not exist "%game%" (
    echo Supply the full path to DCS.exe as the second argument.
    exit /b 1
)
if not exist "%profile%\" (
    echo Supply the active Saved Games DCS profile as the third argument.
    echo Example: install.bat native "C:\Path\bin\DCS.exe" "%USERPROFILE%\Saved Games\DCS.openbeta"
    exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\autoinstall-client.ps1" -DcsExecutable "%game%" -DcsProfile "%profile%"
exit /b %errorlevel%
