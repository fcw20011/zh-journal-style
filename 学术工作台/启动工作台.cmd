@echo off
setlocal
set "PY=%~dp0..\.runtime\Scripts\python.exe"
if not exist "%PY%" (
    echo Please keep the workbench inside the journal library with its Python runtime.
    pause
    exit /b 1
)
"%PY%" -I -B -X utf8 "%~dp0server.py" --open
if errorlevel 1 pause
endlocal
