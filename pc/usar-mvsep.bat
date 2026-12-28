@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  call instalar.bat || exit /b 1
)
set PYTHONUTF8=1
title Cantoria - MVSep
.venv\Scripts\python.exe -m cantoria_pc --mvsep
pause
