@echo off
rem Double-click to run the Sales Autopilot setup wizard on Windows.
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>nul && (py -3 start.py) || (python start.py)
if errorlevel 9009 echo Python is not installed: get it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
pause
