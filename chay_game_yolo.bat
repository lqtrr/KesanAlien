@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Chua co moi truong Python. Hay chay cai_dat.bat truoc.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -c "import ultralytics" >nul 2>&1
if errorlevel 1 (
  echo Chua cai YOLO. Hay chay cai_dat_yolo.bat mot lan truoc.
  pause
  exit /b 1
)
call "%~dp0chay_game.bat" --yolo
