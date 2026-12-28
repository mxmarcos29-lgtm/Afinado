@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Cantoria - instalar
if not exist uv\uv.exe (
  echo Baixando o instalador do Python...
  mkdir uv 2>nul
  curl.exe -fL -o uv\uv.zip https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip || goto erro
  tar.exe -xf uv\uv.zip -C uv || goto erro
  del uv\uv.zip
)
set UV_PYTHON_INSTALL_DIR=%~dp0python
set UV_CACHE_DIR=%~dp0uv\cache
set UV_LINK_MODE=copy
echo Preparando o Python...
uv\uv.exe venv --clear --python 3.12 --managed-python .venv || goto erro
uv\uv.exe pip install --python .venv\Scripts\python.exe -r requirements.txt onnxruntime-directml || goto erro
rmdir /s /q uv\cache 2>nul
echo.
echo Pronto. Agora abra o iniciar.bat.
pause
exit /b 0
:erro
echo.
echo Nao deu certo. Confira a internet e rode de novo.
pause
exit /b 1
