@echo off
rem Sestavi dist\HddScan.exe - cela aplikace vcetne Pythonu v jednom souboru.
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe python -m venv .venv || goto :error
.venv\Scripts\python -m pip install -q -r requirements.txt -r requirements-build.txt || goto :error
.venv\Scripts\python -m PyInstaller --noconfirm --clean HddScan.spec || goto :error
echo.
echo Hotovo: dist\HddScan.exe
goto :eof
:error
echo Sestaveni selhalo.
pause
exit /b 1
