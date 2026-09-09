@echo off
REM Terminal 1 suggestion: live MT5 + decision loop
cd /d "%~dp0.."
call conda activate xauusd
set PYTHONPATH=src
echo === LIVE LOOP (Ctrl+C stop) — MT5 harus terbuka ===
python scripts\copilot_live_loop.py --interval 60
pause
