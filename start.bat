@echo off
cd /d "%~dp0"
py -3 -c "import PyQt6" 2>nul || py -3 -m pip install --user -r requirements.txt
if errorlevel 1 (
  echo PyQt6 konnte nicht installiert werden. Ist Python 3.10 oder neuer installiert?
  pause
  exit /b 1
)
start "" pyw -3 RegaInspektor.pyw
