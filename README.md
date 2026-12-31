# Machine Health & Safety Node

An ESP32-S3 or Arduino Mega 2560 edge prototype for vibration monitoring, operator proximity warnings, and a locally latched servo interlock. The embedded node makes safety-state decisions; the Python bridge only transports telemetry and operator commands.

> **Prototype safety notice:** This is an educational bench project, not a certified machine-safety system. The SG90 is a demonstration actuator, not a machine guard or emergency stop. Do not connect it to machinery or rely on this prototype to protect people. Test with low-voltage equipment and keep the actuator mechanically unloaded.

## Project layout

```text
backend/main.py                 FastAPI serial bridge and WebSocket
backend/requirements.txt        Python dependencies
firmware/machine_health_node/machine_health_node.ino ESP32-S3 / Mega 2560 firmware
frontend/index.html             Live operator dashboard
```

## Run the dashboard

Use Python 3.10 or newer. From the project root, install dependencies and start the bridge. In Command Prompt, run:

```bat
py -m venv .venv
.venv\Scripts\activate.bat
py -m pip install -r backend\requirements.txt
set SIMULATE=true
py -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

The `set` command applies to the current Command Prompt window. Alternatively, in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r backend\requirements.txt
$env:SIMULATE = "true"
py -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

On Windows, after setting up the virtual environment and installing dependencies, use `start_backend.bat` to start the backend and `stop_backend.bat` to stop it. Edit `config.bat` to set the board, serial port, simulation mode, baud rate, auto-unlock duration, server host and port, logging level, or CORS origins. After changing firmware settings such as the board or auto-unlock duration, stop the backend, close Serial Monitor, then run `upload_firmware.bat` to compile and upload the sketch.

The current `config.bat` settings target an Arduino Mega 2560 (`BOARD_FQBN=arduino:avr:mega`) in USB mode (`SIMULATE=false`), use `COM3` at `115200` baud, set auto-unlock to 5 seconds, and serve the dashboard at <http://127.0.0.1:8000> (`HOST=127.0.0.1`, `PORT=8000`). Change `AUTO_UNLOCK_SECONDS` in `config.bat` and run `upload_firmware.bat` to apply a different delay to the board.

Open <http://127.0.0.1:8000>. Simulation is opt-in and labeled in the dashboard; it generates sample readings and a latched event so the controls can be exercised without a board. Press **Reset safety interlock** after a simulated lock. `Ctrl+C` stops the server.

## Connect an ESP32-S3 or Mega 2560

1. Install **Adafruit MPU6050** and **Adafruit Unified Sensor**. For Mega 2560, also install **Servo**; for ESP32-S3, install **ESP32Servo**. Select the matching board and open `firmware/machine_health_node/machine_health_node.ino`.
2. Connect the sensors and servo as in the pin table below. Use a separate regulated 5 V supply for the servo where possible; connect its ground to ESP32 ground.
3. Close Arduino Serial Monitor (only one process can own the serial port), then start the bridge with the correct port. On Windows, replace `COM3` as needed:

```powershell
$env:SIMULATE = "false"
$env:SERIAL_PORT = "COM3"
py -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

The bridge retries the serial connection if the board is absent at startup. Set `BAUD_RATE` to change the default 115200 baud. `CORS_ORIGINS` accepts a comma-separated list if the dashboard is hosted separately.

## Wiring

| Component | ESP32-S3 connection | Mega 2560 connection | Notes |
| --- | --- | --- | --- |
| GY-521 (MPU-6050) VCC / GND | 3V3 / GND | 3V3 / GND | Shared ground |
| GY-521 SDA / SCL | GPIO 8 / GPIO 9 | SDA 20 / SCL 21 | I2C |
| HC-SR04 VCC / GND | 5V / GND | 5V / GND | Shared ground |
| HC-SR04 TRIG | GPIO 4 | D9 | 10 µs trigger pulse |
| HC-SR04 ECHO | GPIO 5 through divider | D10 | Divide 5 V ECHO before connecting to ESP32; Mega inputs are 5 V tolerant |
| SG90 signal (orange wire) | GPIO 6 | D6 | Servo signal |
| SG90 VCC / GND | External regulated 5 V / common GND | External regulated 5 V / common GND | Avoid powering the servo from a GPIO |

For ESP32 ECHO, put 1 kΩ between ECHO and GPIO 5, and 2 kΩ between GPIO 5 and GND. This brings a nominal 5 V echo down to about 3.33 V. The Mega 2560 can accept the HC-SR04's 5 V ECHO directly. Confirm your specific sensor's output level before wiring.

## Behavior and API

The firmware samples the MPU-6050 and ultrasonic sensor at approximately 10 Hz. It subtracts the gravity magnitude from total acceleration, then smooths that vibration metric with a five-sample moving average. NORMAL requires distance at least 25 cm and vibration at most 2.5 m/s². Either warning threshold produces WARNING. Distance below 10 cm, vibration above 6.0 m/s², or a missing ultrasonic echo latches LOCKED; it automatically releases after valid distance and vibration readings remain in the NORMAL range for `AUTO_UNLOCK_SECONDS` continuous seconds. `RESET` remains available as a manual reset. A missing MPU-6050 causes a fail-locked state.

| Endpoint | Purpose |
| --- | --- |
| `GET /api/status` | Current telemetry and connection status |
| `WS /ws` | Dashboard telemetry stream |
| `POST /command/RESET` | Manually clear a latched lock; live sensors can immediately relock it |
| `POST /command/SERVO:180` | Brief actuator test, rejected while LOCKED |

The ESP32 does not expose a general-purpose servo-angle command. The actuator test is intentionally limited and the firmware's lock state takes priority over it.

## Bench checks

- With the IMU resting still, check that the smoothed vibration approaches zero after the buffer fills.
- Compare HC-SR04 readings against a ruler over a short, unobstructed range; readings outside the sensor's useful range are reported as 999 cm.
- Bring a target within 10 cm, then move it at least 25 cm away. Confirm the firmware unlocks after five continuous safe seconds and the servo returns to its normal position.
- Disconnect the MPU-6050 and confirm the firmware reports LOCKED.