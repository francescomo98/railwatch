@echo off
cd /d "%~dp0"
python -m railwatch.setup_telegram
echo.
pause
