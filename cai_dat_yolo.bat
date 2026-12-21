@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Chua co moi truong Python. Hay chay cai_dat.bat truoc.
  pause
  exit /b 1
)
echo Cai YOLO va PyTorch (co the tai tep rat lon, can Internet)...
".venv\Scripts\python.exe" -m pip install -r requirements_yolo.txt
if errorlevel 1 (
  echo Cai YOLO that bai. Hay kiem tra ket noi mang va dung luong dia.
  pause
  exit /b 1
)
echo Da cai YOLO. Hay chay chay_game_yolo.bat.
pause
