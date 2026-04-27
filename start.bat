@echo off
cd /d "%~dp0"
title TextVoiceBot
echo Starting TextVoiceBot... (close this window to stop)
echo.
".venv\Scripts\python.exe" bot.py
echo.
echo Bot stopped.
pause
