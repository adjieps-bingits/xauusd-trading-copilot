@echo off
REM Run Copilot collector on Navacloud (MT5 must be open + logged in)
cd /d "%~dp0.."
call conda activate xauusd
set PYTHONPATH=src
echo.
echo === Copilot collector (Ctrl+C to stop) ===
python scripts\copilot_collect.py
pause
