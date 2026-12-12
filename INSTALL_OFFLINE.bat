@echo off
rem Installs python-docx from the local "wheels" folder - no internet needed.
cd /d "%~dp0"
echo Installing python-docx offline...
python -m pip install --no-index --find-links "%~dp0wheels" python-docx
if errorlevel 1 (
  echo.
  echo "python" failed, trying the "py" launcher...
  py -m pip install --no-index --find-links "%~dp0wheels" python-docx
)
echo.
echo Done. Start the app with:  python main.py   (or: py main.py)
pause
