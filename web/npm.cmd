@echo off
REM ---------------------------------------------------------------
REM  npm shim.
REM
REM  Why this exists: the Node installer adds itself to PATH by
REM  appending to the *machine* Path value. On a machine that has no
REM  system Path value, that append silently does nothing, so Node is
REM  installed and working but `npm` is not found. This shim locates
REM  Node anyway, so `npm install` and `npm run dev` work as typed.
REM
REM  cmd searches the current directory before PATH, so simply running
REM  this from the web\ folder is enough. It is not on your PATH, and
REM  it deliberately does not change any global setting.
REM
REM  If you would rather fix it properly once and for all, add
REM  C:\Program Files\nodejs to your user Path and this file becomes a
REM  harmless no-op.
REM ---------------------------------------------------------------
setlocal

set "LICER_NODE_DIR="

REM Already on PATH? Then just be npm.
where node >nul 2>nul
if not errorlevel 1 (
  call "%~dp0node_modules\npm\bin\npm-cli.js" %* 2>nul >nul
  "%~dp0..\node.exe" --version >nul 2>nul
  call npm %*
  exit /b %errorlevel%
)

REM Not on PATH. Look in the usual install locations.
for %%D in (
  "C:\Program Files\nodejs"
  "%ProgramFiles%\nodejs"
  "%ProgramFiles(x86)%\nodejs"
  "%LOCALAPPDATA%\Programs\nodejs"
  "%APPDATA%\nvm"
  "%NVM_SYMLINK%"
) do (
  if exist "%%~D\node.exe" if not defined LICER_NODE_DIR set "LICER_NODE_DIR=%%~D"
)

if not defined LICER_NODE_DIR (
  echo.
  echo   Node.js was not found.
  echo.
  echo   Install the LTS build from https://nodejs.org and tick
  echo   "Add to PATH". Then run this again.
  echo.
  exit /b 1
)

set "PATH=%LICER_NODE_DIR%;%PATH%"
"%LICER_NODE_DIR%\npm.cmd" %*
exit /b %errorlevel%
