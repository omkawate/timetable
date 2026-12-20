@echo off
cd /d "%~dp0"
python\python.exe -E -s -B restore_snapshot.py
pause
