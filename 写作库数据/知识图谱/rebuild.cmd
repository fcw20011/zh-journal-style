@echo off
setlocal
set "PY=%~dp0..\..\.runtime\Scripts\python.exe"
if not exist "%PY%" (
  echo Journal Python environment not found. Keep this directory under the local journal data directory.
  pause
  exit /b 1
)
"%PY%" -I -B -X utf8 "%~dp0build.py"
if errorlevel 1 (
  echo Graph update failed. The previous working HTML has been kept.
  pause
  exit /b 1
)
echo Graph ready. Open index.html or refresh your existing tab.
