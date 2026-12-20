@echo off
cd /d "%~dp0"
python -B ejecutar.py portal
if errorlevel 1 pause
