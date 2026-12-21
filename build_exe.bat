@echo off
REM Dong goi thanh thu muc chay duoc (khong can cai Python). CHUA duoc kiem thu tren may that.
cd /d "%~dp0"
call .venv\Scripts\activate
pip install pyinstaller
pyinstaller --noconfirm --onedir --name KeSanAlien --collect-data mediapipe --collect-binaries mediapipe ke_san_alien_contra.py
echo.
echo Xong. Chay: dist\KeSanAlien\KeSanAlien.exe
echo Neu dung --yolo, hay copy file yolov8n.pt vao dist\KeSanAlien\
pause
