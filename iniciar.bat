@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3 -m venv .venv || goto erro
  .venv\Scripts\python.exe -m pip install -r requirements.txt || goto erro
)
.venv\Scripts\python.exe -m streamlit run app.py
goto fim
:erro
echo Falha na instalacao. Veja "Problemas comuns" no README.md.
:fim
pause
