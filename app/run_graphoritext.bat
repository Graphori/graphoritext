@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Primeira vez: cria o ambiente Python (.venv) e instala as dependências. Depois só abre o programa.
if not exist .venv\Scripts\python.exe (
  py -3 -m venv .venv
  if errorlevel 1 goto erro
  .venv\Scripts\python.exe -m pip install -r requirements.txt
  if errorlevel 1 goto erro
)
rem OCR local (opcional): .venv\Scripts\python.exe -m pip install -r requirements-ocr.txt
.venv\Scripts\python.exe app.py
if errorlevel 1 goto erro
exit /b 0
:erro
echo Nao foi possivel iniciar. Verifique o Python 3.10 a 3.13 e a conexao na primeira instalacao.
pause
