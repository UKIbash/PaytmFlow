@echo off
setlocal
cd /d "%~dp0"
python -m venv .venv
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pip install --only-binary=:all: --no-binary=paytmchecksum -r requirements.txt
if errorlevel 1 goto fail
".venv\Scripts\python.exe" tests\run_all.py
if errorlevel 1 goto fail
echo Setup passed. Run Start Flow.cmd.
pause
exit /b 0
:fail
echo Setup failed. Use 64-bit Python 3.12 and check connectivity.
pause
exit /b 1
