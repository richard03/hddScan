@echo off
rem Spusti HDD Scan primo ze zdrojovych kodu (bez sestaveni .exe).
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Vytvarim virtualni prostredi...
  python -m venv .venv || goto :error
)
fc /b requirements.txt .venv\requirements.installed >nul 2>&1
if errorlevel 1 (
  echo Instaluji zavislosti...
  .venv\Scripts\python -m pip install -q -r requirements.txt || goto :error
  copy /y requirements.txt .venv\requirements.installed >nul
)
start "HDD Scan (ze zdrojaku)" /min cmd /c ".venv\Scripts\python.exe main.py || pause"
goto :eof
:error
echo Instalace selhala. Je nainstalovany Python 3.12+?
pause
exit /b 1
