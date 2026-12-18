@echo off
chcp 65001 >nul
cd /d %~dp0
if not exist .venv\Scripts\activate.bat (
  echo [오류] .venv 폴더가 없습니다. README.md 의 설치 절차를 먼저 진행하세요.
  pause
  exit /b 1
)
call .venv\Scripts\activate.bat
start "" http://127.0.0.1:8765
python -m uvicorn app.main:app --host 127.0.0.1 --port 8765
pause
