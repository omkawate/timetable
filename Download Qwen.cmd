@echo off
cd /d "%~dp0"
python\python.exe -E -s -B download_model.py
if errorlevel 1 echo Download failed. Check your connection or see START_HERE.txt for manual setup.
pause
