@echo off
setlocal
cd /d "%~dp0"
call "%~dp0config.bat"

if not exist ".venv\Scripts\python.exe" (
    echo Virtual environment not found. Create .venv and install backend\requirements.txt first.
    pause
    exit /b 1
)

echo Starting backend in USB mode on %SERIAL_PORT%...
echo Edit config.bat to change backend settings.
".venv\Scripts\python.exe" -m uvicorn backend.main:app --host "%HOST%" --port "%PORT%"

endlocal