@echo off
chcp 65001 >nul
set "LOG=%~dp0lifecycle_check_result.txt"
set "ROOT=%~dp0.."
>"%LOG%" echo start %DATE% %TIME%
>>"%LOG%" echo root=%ROOT%
cd /d "%ROOT%"
if errorlevel 1 (
  >>"%LOG%" echo FAIL cd
  echo Gagal masuk folder. Lihat %LOG%
  pause
  exit /b 1
)
call "%LOCALAPPDATA%\miniconda3\condabin\conda.bat" activate xauusd
>>"%LOG%" echo where:
where python >>"%LOG%" 2>&1
python "%~dp0copilot_lifecycle_check.py" >>"%LOG%" 2>&1
>>"%LOG%" echo exit=%ERRORLEVEL%
echo.
type "%LOG%"
echo.
pause
