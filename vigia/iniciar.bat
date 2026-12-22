@echo off
cd /d "%~dp0"
if not exist .venv\pronto (
  echo A instalar, so na primeira vez...
  py -3 -m venv .venv || goto erro
  .venv\Scripts\python -m pip install -r requirements.txt || goto erro
  echo ok> .venv\pronto
)
.venv\Scripts\python app.py
pause
exit /b
:erro
echo.
echo A instalacao falhou. Confirme que o Python esta instalado (python.org) e que tem internet.
pause
