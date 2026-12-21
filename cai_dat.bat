@echo off
cd /d "%~dp0"
echo === CAI DAT KE SAN ALIEN ===
if not exist .venv (
  py -3.11 -m venv .venv 2>nul || py -3.10 -m venv .venv 2>nul || py -3 -m venv .venv
)
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo [LOI] Cai dat that bai. Kiem tra ket noi mang hoac phien ban Python.
  pause
  exit /b 1
)
echo.
echo Cai dat xong. Chay game bang chay_game.bat
pause
