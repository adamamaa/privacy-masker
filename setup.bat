@echo off
chcp 65001 >nul
setlocal
cd /d %~dp0

echo [1/3] Python 찾는 중...
set "PYEXE="
if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
if not defined PYEXE if exist "%ProgramFiles%\Python311\python.exe" set "PYEXE=%ProgramFiles%\Python311\python.exe"
if not defined PYEXE (
  py -3.11 -c "import sys" >nul 2>&1 && set "PYEXE=py -3.11"
)
if not defined PYEXE (
  python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1 && set "PYEXE=python"
)
if not defined PYEXE if exist "%USERPROFILE%\anaconda3\python.exe" set "PYEXE=%USERPROFILE%\anaconda3\python.exe"
if not defined PYEXE (
  echo [오류] Python 3.10 이상을 찾지 못했습니다. README 의 'Python 설치' 를 참고하세요.
  pause
  exit /b 1
)
echo       사용할 Python: %PYEXE%

if not exist .venv\Scripts\python.exe (
  echo       가상환경 만드는 중...
  if "%PYEXE%"=="py -3.11" (py -3.11 -m venv .venv) else if "%PYEXE%"=="python" (python -m venv .venv) else ("%PYEXE%" -m venv .venv)
  if not exist .venv\Scripts\python.exe (
    echo [오류] 가상환경을 만들지 못했습니다. 위 메시지를 캡처해서 보내주세요.
    pause
    exit /b 1
  )
)

echo [2/3] 패키지 설치 중... (1~3분)
.venv\Scripts\python.exe -m pip install --upgrade pip -q
.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt -q
if errorlevel 1 (
  echo [오류] 패키지 설치에 실패했습니다. 위 오류 메시지를 캡처해서 보내주세요.
  pause
  exit /b 1
)

echo [3/3] 환경 점검 중...
.venv\Scripts\python.exe scripts\check_env.py
pause
