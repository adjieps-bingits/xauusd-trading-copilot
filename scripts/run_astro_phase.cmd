@echo off
REM Phase ASTRO (Python 3.14 / env xauusd) — uses skyfield, not pysweph
cd /d "%~dp0.."
set PYTHONPATH=src

echo === 0) skyfield (planet engine tanpa Visual C++) ===
pip install "skyfield>=1.49"
if errorlevel 1 goto :fail

echo === 1) Enrich silver/gold with planet features ===
python -m tpie enrich-astro --force
if errorlevel 1 goto :fail

echo === 2) Ablation A-E (Model E harus ada angka, bukan missing) ===
python -m tpie research --tag astro_ablation_E_v2 --notes "Model E with skyfield planets; valid screen" --target y_reversal --side fade --split valid --min-probability 0.65 --skip-label --skip-walk-forward
if errorlevel 1 goto :fail

echo === 3) Shuffle null test ===
python -m tpie shuffle-test --output data\gold\shuffle_test_astro.csv
if errorlevel 1 goto :fail

echo.
echo DONE. Cek: Model E harus punya AUC, bukan astrology features missing.
python -m tpie journal
goto :eof

:fail
echo FAILED
exit /b 1
