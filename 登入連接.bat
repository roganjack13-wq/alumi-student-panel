@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8

if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -B -X utf8 "登入連接頁\login_connector.py"
  goto :after
)
where py >nul 2>&1
if %errorlevel%==0 (
  py -3 -B -X utf8 "登入連接頁\login_connector.py"
  goto :after
)
where python >nul 2>&1
if %errorlevel%==0 (
  python -B -X utf8 "登入連接頁\login_connector.py"
  goto :after
)
echo 找不到 Python。請先安裝 Python 3，並確認 py 或 python 已加入 PATH。
pause
exit /b 1

:after
if errorlevel 1 pause
endlocal
