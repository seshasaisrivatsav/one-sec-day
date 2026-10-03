@echo off
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
 echo Run Setup.cmd in the repository first.
 pause
 exit /b 1
)
".venv\Scripts\python.exe" monthly_summary\app.py
if errorlevel 1 pause
