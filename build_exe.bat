@echo off
rem Builds a Windows program (no Python needed to run it) with PyInstaller.
rem NOTE: this script was written but could not be tested by its author - please check the result.
rem Needs internet once:  python -m pip install pyinstaller python-docx
cd /d "%~dp0"
python -m pip install pyinstaller
if errorlevel 1 goto :fail
pyinstaller --noconfirm --windowed --name ArabicProofreader --hidden-import lxml.etree --collect-submodules docx main.py
if errorlevel 1 goto :fail
rem the dictionaries stay next to the program so that you can add words and rules
xcopy /E /I /Y dictionaries dist\ArabicProofreader\dictionaries >nul
echo.
echo Done. Start dist\ArabicProofreader\ArabicProofreader.exe
pause
goto :eof
:fail
echo The build failed. Check the messages above.
pause
