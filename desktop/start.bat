@echo off
rem START-01c launcher. Pure ASCII on purpose (code page independent).
rem 1) locate this script dir with %~dp0, so the current dir does not matter
rem 2) three independent probes for an interpreter able to import webview
rem    (no 'call' to a parameterized subroutine: each probe is inline)
rem 3) if all probes fail: stop the HTTP service if it is already running,
rem    then 'exit /b 3'. Never silently degrade to HTTP-only.
setlocal enableextensions
set "HERE=%~dp0"
set "APP=%HERE%app.py"
set "PIDFILE=%HERE%.kdi-http.pid"
set "PYCMD="
set "PYPATH="
set "RC=1"

if not exist "%APP%" (
  echo [start.bat] missing "%APP%" 1>&2
  exit /b 2
)

rem ---- probe 1: python -c "import webview"
python -c "import webview" >nul 2>nul
if not errorlevel 1 (
  set "PYCMD=python"
  goto :probe_hit
)

rem ---- probe 2: py -3.13 -c "import webview"
py -3.13 -c "import webview" >nul 2>nul
if not errorlevel 1 (
  set "PYCMD=py -3.13"
  goto :probe_hit
)

rem ---- probe 3: py -3 -c "import webview"
py -3 -c "import webview" >nul 2>nul
if not errorlevel 1 (
  set "PYCMD=py -3"
  goto :probe_hit
)

echo [start.bat] probe failed: no interpreter can import webview 1>&2
echo [start.bat] tried: python, py -3.13, py -3 1>&2
goto :no_dep

:probe_hit
for /f "usebackq delims=" %%P in (`%PYCMD% -c "import sys; print(sys.executable)"`) do set "PYPATH=%%P"
echo [start.bat] interpreter: %PYCMD%
if defined PYPATH echo [start.bat] executable: %PYPATH%

pushd "%HERE%"
%PYCMD% "%APP%" %*
set "RC=%ERRORLEVEL%"
popd
if "%RC%"=="3" goto :no_dep
endlocal & exit /b %RC%

:no_dep
rem dependency missing: stop the HTTP service first (if it is up), then exit 3
set "SVC_PID="
if not exist "%PIDFILE%" goto :svc_checked
for /f "usebackq delims=" %%P in ("%PIDFILE%") do set "SVC_PID=%%P"
if not defined SVC_PID goto :svc_checked
echo [start.bat] stopping running HTTP service, pid=%SVC_PID% 1>&2
taskkill /PID %SVC_PID% /T /F >nul 2>nul
:svc_checked
if exist "%PIDFILE%" del /f /q "%PIDFILE%" >nul 2>nul
echo [start.bat] GUI dependencies missing, refusing HTTP-only fallback 1>&2
endlocal & exit /b 3
