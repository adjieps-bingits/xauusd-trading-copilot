@echo off
REM Phase B: confluence (session + near fib) on VALID first.
cd /d "%~dp0.."
set PYTHONPATH=src

echo === 1/3 RETRAIN fade model + confluence overlap+fib0.35 @ valid min_p 0.65 ===
python -m tpie research --tag conf_train_ov_f35_v065 --notes "B: restore fade + overlap + near fib 0.35ATR; screen VALID" --target y_reversal --side fade --split valid --min-probability 0.65 --session overlap --max-fib-dist-atr 0.35 --skip-label
if errorlevel 1 goto :fail

echo === 2/3 tighter fib 0.25 @ valid ===
python -m tpie research --tag conf_ov_f25_v065 --notes "B: tighter fib 0.25 on VALID" --target y_reversal --side fade --split valid --min-probability 0.65 --session overlap --max-fib-dist-atr 0.25 --skip-label --skip-ablation --skip-walk-forward
if errorlevel 1 goto :fail

echo === 3/3 london_ny + fib 0.35 @ valid ===
python -m tpie research --tag conf_lny_f35_v065 --notes "B: london/ny session + fib 0.35 VALID" --target y_reversal --side fade --split valid --min-probability 0.65 --session london_ny --max-fib-dist-atr 0.35 --skip-label --skip-ablation --skip-walk-forward
if errorlevel 1 goto :fail

echo.
echo DONE. Kabarin AI. Jangan run TEST dulu — tunggu verdict.
python -m tpie journal
goto :eof

:fail
echo FAILED
exit /b 1
