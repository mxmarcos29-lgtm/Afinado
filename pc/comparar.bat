@echo off
chcp 65001 >nul
cd /d "%LOCALAPPDATA%\Cantoria" 2>nul
if not exist .venv\Scripts\python.exe (
  echo Instale a Cantoria antes: abra o Cantoria.bat.
  pause
  exit /b 1
)
set PYTHONUTF8=1
title Cantoria - comparar separacao
uv\uv.exe pip install -q --python .venv\Scripts\python.exe pyarrow || goto erro
.venv\Scripts\python.exe -m cantoria_pc.comparar %*
if exist comparacao\relatorio.html start "" comparacao\relatorio.html
pause
exit /b 0
:erro
echo Nao deu certo. Confira a internet e rode de novo.
pause
exit /b 1
