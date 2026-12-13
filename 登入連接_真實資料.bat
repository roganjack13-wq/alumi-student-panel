@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set ALUMI_REAL=1
if not exist ".venv\Scripts\python.exe" (
  echo [ERROR] .venv not found. Run: python -m venv .venv  then  .venv\Scripts\python.exe -m pip install pandas pyarrow tkwebview2 pywebview==4.4.1
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -B -X utf8 start_real.py
if errorlevel 1 pause
endlocal
