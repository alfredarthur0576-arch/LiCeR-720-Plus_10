@echo off
REM ===================================================================
REM  LiCeR-720+ - start the engine and the website in one window.
REM
REM  Ctrl+C stops the site. Closing this window stops everything.
REM  Both are bound to 127.0.0.1 only, so nothing is reachable off
REM  this machine.
REM ===================================================================
setlocal
cd /d "%~dp0"

set "ENGINE_PORT=8720"
set "SITE_PORT=3000"

echo.
echo LiCeR-720+
echo ============================================================
echo.

where node >nul 2>nul
if errorlevel 1 (
    echo   Node.js is not on PATH. Install Node 18 or newer, then run this again.
    echo.
    pause
    exit /b 1
)
for /f "delims=" %%i in ('where node') do (
    if not defined NODE_SHOWN set "NODE_SHOWN=1" & set "NODE_PATH=%%i"
)
echo   Node.js: %NODE_PATH%
echo.

REM ------------------------------------------------------------------
REM Fail early and clearly if the previous run is still holding a port.
REM Uvicorn's own error for this is a bare "address already in use", which
REM gives no hint that the fix is to close the other window.
REM ------------------------------------------------------------------
for %%P in (%ENGINE_PORT% %SITE_PORT%) do (
    netstat -ano | find "LISTENING" | find ":%%P " >nul 2>nul
    if not errorlevel 1 (
        echo   Port %%P is already in use, so something is still running.
        echo   Close that other window, or run:
        echo.
        echo     powershell -c "Get-NetTCPConnection -LocalPort %ENGINE_PORT%,%SITE_PORT% -State Listen ^| ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }"
        echo.
        pause
        exit /b 1
    )
)

echo   Starting the engine on 127.0.0.1:%ENGINE_PORT% ...
REM /B so the engine shares this console: no second window to lose track of,
REM and Ctrl+C reaches it as well.
start "LiCeR-720+ engine" /B python "server\app.py" --host 127.0.0.1 --port %ENGINE_PORT%

REM ------------------------------------------------------------------
REM Wait for the engine before starting the site. Without this the first
REM page load races the API and the app bounces you to the lock screen
REM because of a connection error rather than because you need the
REM passkey - which looks like the passkey is broken.
REM ------------------------------------------------------------------
set /a TRIES=0
:waitforengine
REM The sleep lives inside the PowerShell probe on purpose. `timeout /t` prints
REM "Input redirection is not supported" when stdin is redirected, which is the
REM case whenever this is launched by a tool rather than from a real console.
powershell -NoProfile -Command ^
  "Start-Sleep -Milliseconds 700; try { $r = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:%ENGINE_PORT%/api/health' -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } } catch {}; exit 1" >nul 2>nul
if not errorlevel 1 goto engineup
set /a TRIES+=1
if %TRIES% GEQ 45 (
    echo.
    echo   The engine did not come up after ~45 seconds.
    echo   Read the error above. Common causes: a port already in use,
    echo   or a Python package missing.
    echo.
    pause
    exit /b 1
)
goto waitforengine

:engineup
echo   Engine is up.
echo   Starting the website on http://127.0.0.1:%SITE_PORT%
echo.
echo  --------------------------------------------------------
echo   Open  http://127.0.0.1:%SITE_PORT%  in your browser
echo  --------------------------------------------------------
echo.
echo   Ctrl+C here stops the site. Leave this window open otherwise.
echo.

REM ------------------------------------------------------------------
REM Start Next directly through node, NOT `npm run dev`.
REM The npm.cmd shim on this machine dies with "BATCH RECURSION exceeds
REM STACK limits", which kills the website while the engine keeps running -
REM so the site loads and then every API call fails, which looks like the app
REM is broken rather than the launcher being at fault. Calling the binary
REM avoids every .cmd shim on the way.
REM ------------------------------------------------------------------
if not exist "%~dp0web\node_modules\next\dist\bin\next" (
    echo   Next.js is not installed. Run this once first:
    echo.
    echo     cd web ^&^& npm install
    echo.
    pause
    exit /b 1
)
echo.
REM cd first: Next resolves the app/ directory from the WORKING directory, not
REM from the binary's location, so running it from the parent folder gives
REM "Couldn't find any `pages` or `app` directory".
cd /d "%~dp0web"
"%NODE_PATH%" "node_modules\next\dist\bin\next" dev -p %SITE_PORT%