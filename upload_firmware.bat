@echo off
setlocal
cd /d "%~dp0"
call "%~dp0config.bat"

set "ARDUINO_CLI=arduino-cli"
where arduino-cli >nul 2>&1
if errorlevel 1 (
    if exist "%ProgramFiles%\Arduino CLI\arduino-cli.exe" (
        set "ARDUINO_CLI=%ProgramFiles%\Arduino CLI\arduino-cli.exe"
    ) else (
        echo Arduino CLI was not found. Install it or add it to PATH.
        pause
        exit /b 1
    )
)

echo Compiling for %BOARD_FQBN% with %AUTO_UNLOCK_SECONDS% second safe delay...
"%ARDUINO_CLI%" compile --fqbn "%BOARD_FQBN%" --build-property "compiler.cpp.extra_flags=-DAUTO_UNLOCK_DELAY_SECONDS=%AUTO_UNLOCK_SECONDS%UL" "firmware\machine_health_node"
if errorlevel 1 exit /b 1

echo Uploading to %SERIAL_PORT%...
"%ARDUINO_CLI%" upload --fqbn "%BOARD_FQBN%" --port "%SERIAL_PORT%" "firmware\machine_health_node"
if errorlevel 1 exit /b 1

echo Firmware uploaded successfully.
endlocal