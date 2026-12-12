@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto install
where py >nul 2>&1
if errorlevel 1 goto pythonpath
py -3 -m venv .venv
if errorlevel 1 goto failed
goto install
:pythonpath
python -m venv .venv
if errorlevel 1 goto failed
:install
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m streamlit run app.py --server.address localhost --browser.gatherUsageStats false
if errorlevel 1 goto failed
exit /b 0
:failed
echo Check Python 3.11-3.13 and your internet connection. See README.md.
pause
exit /b 1
