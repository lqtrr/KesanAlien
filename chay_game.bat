@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\activate (
  echo Chua cai dat. Hay chay cai_dat.bat truoc.
  pause
  exit /b 1
)
call .venv\Scripts\activate
python ke_san_alien_contra.py %*
if errorlevel 1 pause
