@echo off
cd /d "%~dp0"
echo Avvio RailWatch Dashboard locale su http://127.0.0.1:8080 ...
python -m railwatch.server --port 8080 --open
pause
