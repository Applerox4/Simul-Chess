@echo off
rem Double-click this file to build dist\Chess.exe
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Could not find .venv in this folder. Set it up first - see the instructions.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" build_exe.py %*
pause
