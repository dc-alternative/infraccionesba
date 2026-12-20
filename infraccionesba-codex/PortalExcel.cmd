@echo off
cd /d "%~dp0"
if "%~1"=="" (
  echo Arrastra el archivo Excel sobre PortalExcel.cmd para iniciar.
  pause
  exit /b 1
)
python -B ejecutar.py portal --excel "%~f1" --iniciar-sesion
if errorlevel 1 pause
