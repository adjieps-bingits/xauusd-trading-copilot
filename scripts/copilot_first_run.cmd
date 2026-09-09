@echo off
REM One-shot validate + collect (MT5 open first)
cd /d "%~dp0.."
call conda activate xauusd
set PYTHONPATH=src
echo === Phase 0.5 validate ===
python scripts\copilot_validate_feed.py
if errorlevel 1 (
  echo VALIDATION FAILED - open MT5 / fix path then retry
  pause
  exit /b 1
)
echo === Phase 1 collect once ===
python scripts\copilot_collect.py --once
pause
