@echo off
rem Edit these values to configure the backend and local server.
set "SIMULATE=false"
set "SERIAL_PORT=COM3"
set "BAUD_RATE=115200"
set "BOARD_FQBN=arduino:avr:mega"
set "AUTO_UNLOCK_SECONDS=5"
set "HOST=127.0.0.1"
set "PORT=8000"
set "LOG_LEVEL=INFO"
set "CORS_ORIGINS=http://127.0.0.1:8000,http://localhost:8000"