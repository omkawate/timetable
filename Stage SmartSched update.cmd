@echo off
cd /d "%~dp0"
python\python.exe -E -s -B offline_update.py
pause
