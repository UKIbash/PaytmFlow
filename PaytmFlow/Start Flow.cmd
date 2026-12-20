@echo off
setlocal
cd /d "%~dp0"
set "FLOW_PY=%~dp0..\.flow-env\Scripts\python.exe"
if not exist "%FLOW_PY%" set "FLOW_PY=%~dp0.venv\Scripts\python.exe"
if not exist "%FLOW_PY%" (
  echo Run Setup Flow.cmd once with internet access and Python 3.12 installed.
  pause
  exit /b 1
)
"%FLOW_PY%" launch.py
if errorlevel 1 pause
