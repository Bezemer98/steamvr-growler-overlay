@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist ".venv-server\Scripts\python.exe" (
  echo Server Python environment missing: .venv-server\Scripts\python.exe
  popd
  exit /b 1
)
if not exist "config\private\server.crt" (
  echo Server certificate missing: config\private\server.crt
  popd
  exit /b 1
)
if not exist "config\private\server.key" (
  echo Server key missing: config\private\server.key
  popd
  exit /b 1
)
".venv-server\Scripts\python.exe" -m server.bridge --cert "config\private\server.crt" --key "config\private\server.key"
set "BRIDGE_EXIT_CODE=%ERRORLEVEL%"
popd
exit /b %BRIDGE_EXIT_CODE%
