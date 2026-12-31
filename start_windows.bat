@echo off
setlocal
cd /d "%~dp0"
set "runtime=.venv-smartsched\Scripts\python.exe"
set "probe=from run import supported; raise SystemExit(0 if supported() else 1)"
if exist "%runtime%" (
    "%runtime%" -c "%probe%" >nul 2>&1
    if not errorlevel 1 goto install
    echo Rename .venv-smartsched and retry. Keep your data folder.
    goto failed
)
for %%V in (3.14 3.13 3.12 3.11 3.10) do (
    py -%%V -c "%probe%" >nul 2>&1
    if not errorlevel 1 (
        py -%%V -m venv .venv-smartsched
        if errorlevel 1 goto failed
        goto install
    )
)
python -c "%probe%" >nul 2>&1
if not errorlevel 1 (
    python -m venv .venv-smartsched
    if errorlevel 1 goto failed
    goto install
)
set "launcher=py"
py -V >nul 2>&1
if errorlevel 1 set "launcher=python"
%launcher% -V || goto failed
where uv >nul 2>&1
if errorlevel 1 (
    %launcher% -m uv --version >nul 2>&1
    if errorlevel 1 (
        echo Installing uv to run the solver with isolated Python 3.14.
        %launcher% -m pip install --user uv || goto failed
    )
)
%launcher% run.py || goto failed
exit /b 0

:install
fc /b requirements.lock .venv-smartsched\installed.lock >nul 2>&1
if not errorlevel 1 goto launch
"%runtime%" -m pip install --only-binary=:all: -r requirements.lock || goto failed
copy /y requirements.lock .venv-smartsched\installed.lock >nul || goto failed

:launch
echo Open http://127.0.0.1:8000 after startup. Press Ctrl+C to stop.
"%runtime%" run.py || goto failed
exit /b 0

:failed
echo SmartSched could not start. Check the error above or use the portable Windows download.
pause
exit /b 1
