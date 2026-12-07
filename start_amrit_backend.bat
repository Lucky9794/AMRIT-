@echo off
setlocal
cd /d "%~dp0"
echo ===============================================
echo AMRIT - WHO GLASS backend
 echo.
where py >nul 2>nul
if %errorlevel%==0 (
  set PY=py
) else (
  set PY=python
)
%PY% -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo Could not install Python packages.
  pause
  exit /b 1
)
echo.
echo Starting AMRIT backend at http://localhost:8000 ...
echo Keep this window open while using the dashboard.
echo.
%PY% amrit_backend.py
pause
