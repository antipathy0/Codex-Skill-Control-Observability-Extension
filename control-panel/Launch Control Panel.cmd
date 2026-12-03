@echo off
setlocal
cd /d "%~dp0"
where pythonw.exe >nul 2>nul
if errorlevel 1 goto console
start "" pythonw.exe -B "%~dp0app.py" %*
exit /b
:console
python.exe -B "%~dp0app.py" %*
if errorlevel 1 pause
