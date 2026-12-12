@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -m venv .venv
  if errorlevel 1 goto failure
)
.venv\Scripts\python.exe -c "import streamlit, pypdf, openai, dotenv, pandas" >nul 2>&1
if errorlevel 1 (
  .venv\Scripts\python.exe -m pip install -r requirements.txt
  if errorlevel 1 goto failure
)
.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
exit /b
:failure
echo Install Python 3.11 or 3.12 and check your Internet connection, then try again.
pause
exit /b 1
