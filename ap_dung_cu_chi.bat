@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
if not exist ".venv\Scripts\activate.bat" (
  echo Chua cai dat. Hay chay cai_dat.bat truoc.
  pause
  exit /b 1
)
call ".venv\Scripts\activate.bat"
if not "%~2"=="" (
  echo Chi keo mot tep .xlsx vao day moi lan.
  pause
  exit /b 1
)
if "%~1"=="" (
  echo Keo tep .xlsx vao ap_dung_cu_chi.bat de ap dung.
  pause
  exit /b 1
)
python ap_dung_cu_chi.py "%~f1"
set "result=%errorlevel%"
pause
exit /b %result%
