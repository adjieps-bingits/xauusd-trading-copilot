@echo off
REM Public Copilot UI on Navacloud (0.0.0.0:8501)
cd /d "%~dp0.."
call conda activate xauusd
set PYTHONPATH=src

if "%COPILOT_UI_PASSWORD%"=="" (
  if not exist ".streamlit\secrets.toml" (
    echo Creating .streamlit\secrets.toml from example — EDIT THE PASSWORD
    copy /Y ".streamlit\secrets.toml.example" ".streamlit\secrets.toml"
    echo Open .streamlit\secrets.toml and change password, then re-run this script.
    notepad ".streamlit\secrets.toml"
    pause
    exit /b 1
  )
)

echo.
echo === Copilot public UI ===
echo Open from phone/PC:  http://YOUR_VPS_PUBLIC_IP:8501
echo Password required. Keep MT5 + collector running separately.
echo.
python scripts\copilot_dashboard.py --address 0.0.0.0 --port 8501
pause
