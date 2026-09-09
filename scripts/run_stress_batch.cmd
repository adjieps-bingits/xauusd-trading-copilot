@echo off
REM XAUUSD stress batch — run satu-satu ATAU biarin jalan berurutan.
REM Copas ke CMD dari folder project, atau double-click file ini.

cd /d "%~dp0.."
set PYTHONPATH=src

echo === 1/4 VALID split min_prob 0.75 (kritis) ===
python -m tpie research --tag bt_valid_minprob_075 --notes "OOS stress: same policy on valid 2024-2025" --min-probability 0.75 --split valid --skip-label --skip-ablation --skip-walk-forward
if errorlevel 1 goto :fail

echo === 2/4 TEST cooldown 16 bars + 0.75 ===
python -m tpie research --tag bt_test_cd16_075 --notes "anti re-entry cluster: cooldown 16 on test" --min-probability 0.75 --split test --cooldown-bars 16 --skip-label --skip-ablation --skip-walk-forward
if errorlevel 1 goto :fail

echo === 3/4 VALID cooldown 16 + 0.75 ===
python -m tpie research --tag bt_valid_cd16_075 --notes "cooldown 16 on valid" --min-probability 0.75 --split valid --cooldown-bars 16 --skip-label --skip-ablation --skip-walk-forward
if errorlevel 1 goto :fail

echo === 4/4 TEST short-only 0.75 (regime check) ===
python -m tpie research --tag bt_test_short_075 --notes "force SHORT only; check if fade longs hurt" --min-probability 0.75 --split test --side short --skip-label --skip-ablation --skip-walk-forward
if errorlevel 1 goto :fail

echo.
echo ALL DONE. Jalankan: python -m tpie journal
echo Lalu kabarin AI cek LATEST / index.csv
goto :eof

:fail
echo FAILED. Stop batch.
exit /b 1
