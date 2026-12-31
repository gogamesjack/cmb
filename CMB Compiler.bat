@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv-win\Scripts\pythonw.exe" (
    echo Setting up CMB Compiler for Windows...
    py -3 -m venv ".venv-win" 2>nul
    if errorlevel 1 python -m venv ".venv-win"
    if errorlevel 1 goto missing_python
)

".venv-win\Scripts\python.exe" -c "import sys; assert sys.version_info >= (3, 10)" >nul 2>nul
if errorlevel 1 goto missing_python

".venv-win\Scripts\python.exe" -c "import nbtlib, tkinter" >nul 2>nul
if errorlevel 1 (
    echo Installing CMB Compiler dependencies...
    ".venv-win\Scripts\python.exe" -m pip install -e .
    if errorlevel 1 goto setup_failed
)

".venv-win\Scripts\python.exe" -c "import nbtlib, tkinter, cmb.gui" >nul 2>nul
if errorlevel 1 goto setup_failed
start "" ".venv-win\Scripts\pythonw.exe" -m cmb.gui
exit /b 0

:missing_python
echo Python 3.10 or newer is required. Install Python for Windows with Tkinter, then run this file again.
pause
exit /b 1

:setup_failed
echo CMB Compiler could not start. Check the error above, then run this file again.
pause
exit /b 1
