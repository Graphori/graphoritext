@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Execute primeiro run_graphoritext.bat.
  pause
  exit /b 1
)
.venv\Scripts\python.exe -m pip install -r requirements-ocr.txt -r requirements-dev.txt
if errorlevel 1 goto erro
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean graphoritext.spec
if errorlevel 1 goto erro
echo Executavel gerado em dist\GraphoriText\GraphoriText.exe
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" instalador.iss
pause
exit /b 0
:erro
echo Falha ao gerar o executavel.
pause
