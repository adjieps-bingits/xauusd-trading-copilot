@echo off
cd /d "%~dp0.."
call conda activate xauusd
set PYTHONPATH=src
echo === TPIE snapshot ===
python scripts\copilot_snapshot.py
echo.
echo === Starting Radar on http://0.0.0.0:8501 ===
python scripts\copilot_dashboard.py
pause
