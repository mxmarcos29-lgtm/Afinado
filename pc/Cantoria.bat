@echo off
chcp 65001 >nul
setlocal
title Cantoria PC
if not exist "%~dp0cantoria_pc\janela.py" (
  echo Extraia o ZIP inteiro antes: botao direito no arquivo, Extrair tudo.
  pause
  exit /b 1
)
set "CASA=%LOCALAPPDATA%\Cantoria"
if /i "%~dp0"=="%CASA%\" goto pronta
echo Copiando a Cantoria para %CASA%
xcopy "%~dp0*" "%CASA%\" /E /I /Y /Q >nul
if errorlevel 1 (
  echo Nao consegui copiar os arquivos. Feche a Cantoria na bandeja e abra de novo.
  pause
  exit /b 1
)
:pronta
cd /d "%CASA%"
if exist .venv\instalada goto abrir
if not exist uv\uv.exe (
  echo Baixando o instalador do Python...
  mkdir uv 2>nul
  curl.exe -fL -o uv\uv.zip https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip
  if errorlevel 1 goto erro
  tar.exe -xf uv\uv.zip -C uv
  if errorlevel 1 goto erro
  del uv\uv.zip
)
set "UV_PYTHON_INSTALL_DIR=%CASA%\python"
set "UV_CACHE_DIR=%CASA%\uv\cache"
set UV_LINK_MODE=copy
echo Preparando o Python...
uv\uv.exe venv --clear --python 3.12 --managed-python .venv
if errorlevel 1 goto erro
uv\uv.exe pip install --python .venv\Scripts\python.exe -r requirements.txt onnxruntime-directml
if errorlevel 1 goto erro
rmdir /s /q uv\cache 2>nul
echo Criando os atalhos...
.venv\Scripts\python.exe -m cantoria_pc.janela --atalhos
if errorlevel 1 echo Os atalhos nao foram criados. Abra sempre por este arquivo.
echo ok> .venv\instalada
:abrir
start "" .venv\Scripts\pythonw.exe -m cantoria_pc.janela
exit /b 0
:erro
echo.
echo Nao deu certo. Confira a internet e abra de novo.
pause
exit /b 1
