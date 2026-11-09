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
for %%P in ("%profile%\.") do set "profile=%%~fP"
for %%P in ("%profile%") do set "profileName=%%~nxP"
set "profileSelector="
if /i not "%profileName%"=="DCS" set "profileSelector=%profileName%"
set "connection=%~dp0config\connection.session.json"
if not exist "%connection%" set "connection=%~dp0config\connection.lan.json"
rem Qt wheels contain deep paths. Keep the runtime outside the checkout.
if not defined LOCALAPPDATA (
    echo LOCALAPPDATA is unavailable. Run the installer as your usual DCS user.
    exit /b 1
)
set "runtime=%LOCALAPPDATA%\Growler\native-venv"
set "python=%runtime%\Scripts\python.exe"
pushd "%~dp0" || exit /b 1
if not exist "%python%" (
    where py.exe >nul 2>&1
    if not errorlevel 1 (
        py -3 -m venv "%runtime%"
    ) else (
        python -c "import sys; sys.exit(not (sys.version_info >= (3, 11) and sys.maxsize > 2**32))" >nul 2>&1
        if errorlevel 1 (
            echo Install 64-bit Python 3.11 or newer, add it to PATH, and reopen PowerShell.
            goto failed
        )
        python -m venv "%runtime%"
    )
    if errorlevel 1 goto failed
)
"%python%" -m pip install -r requirements.txt
if errorlevel 1 goto failed
if defined profileSelector (
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "scripts\install-native-panel.ps1" -DcsProfile "%profile%" -DcsExecutable "%game%" -Connection "%connection%" -Python "%python%" -ProfileSelector "%profileSelector%"
) else (
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "scripts\install-native-panel.ps1" -DcsProfile "%profile%" -DcsExecutable "%game%" -Connection "%connection%" -Python "%python%"
)
if errorlevel 1 goto failed
if defined profileSelector echo Launch DCS with -w "%profileSelector%" so the relay finds this profile.
popd
exit /b 0

:failed
popd
exit /b 1
