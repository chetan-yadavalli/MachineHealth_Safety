# Machine Health & Safety Node

An ESP32-S3 edge prototype for vibration monitoring, operator proximity warnings, and a locally latched servo interlock. The embedded node makes safety-state decisions; the Python bridge only transports telemetry and operator commands.

> **Prototype safety notice:** This is an educational bench project, not a certified machine-safety system. The SG90 is a demonstration actuator, not a machine guard or emergency stop. Do not connect it to machinery or rely on this prototype to protect people. Test with low-voltage equipment and keep the actuator mechanically unloaded.

## Project layout

```text
backend/main.py                 FastAPI serial bridge and WebSocket
backend/requirements.txt        Python dependencies
firmware/machine_health_node.ino ESP32-S3 firmware
frontend/index.html             Live operator dashboard
```

## Run the dashboard

Use Python 3.10 or newer. From the project root, install dependencies and start the bridge:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r backend\requirements.txt
$env:SIMULATE = "true"
py -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>. Simulation is opt-in and labeled in the dashboard; it generates sample readings and a latched event so the controls can be exercised without a board. Press **Reset safety interlock** after a simulated lock. `Ctrl+C` stops the server.

## Connect an ESP32-S3

1. Install the Arduino libraries **Adafruit MPU6050**, **Adafruit Unified Sensor**, and **ESP32Servo**; select an ESP32-S3 board and upload `firmware/machine_health_node.ino`.
2. Connect the sensors and servo as in the pin table below. Use a separate regulated 5 V supply for the servo where possible; connect its ground to ESP32 ground.
3. Close Arduino Serial Monitor (only one process can own the serial port), then start the bridge with the correct port. On Windows, replace `COM3` as needed:

```powershell
$env:SIMULATE = "false"
$env:SERIAL_PORT = "COM3"
py -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

The bridge retries the serial connection if the board is absent at startup. Set `BAUD_RATE` to change the default 115200 baud. `CORS_ORIGINS` accepts a comma-separated list if the dashboard is hosted separately.

## Wiring

| Component | ESP32-S3 connection | Notes |
| --- | --- | --- |
| MPU-6050 VCC / GND | 3V3 / GND | Use the board's 3.3 V rail |
| MPU-6050 SDA / SCL | GPIO 8 / GPIO 9 | I2C |
| HC-SR04 VCC / GND | 5V / GND | Shared ground |
| HC-SR04 TRIG | GPIO 4 | 10 µs trigger pulse |
| HC-SR04 ECHO | GPIO 5 through divider | Never connect 5 V ECHO directly to ESP32 |
| SG90 signal | GPIO 6 | 50 Hz PWM |
| SG90 VCC / GND | External regulated 5 V / common GND | Avoid powering the servo from a GPIO |

For ECHO, put 1 kΩ between ECHO and GPIO 5, and 2 kΩ between GPIO 5 and GND. This brings a nominal 5 V echo down to about 3.33 V. Confirm your specific sensor's output level before wiring.

## Behavior and API

The firmware samples the MPU-6050 and ultrasonic sensor at approximately 10 Hz. It subtracts the gravity magnitude from total acceleration, then smooths that vibration metric with a five-sample moving average. NORMAL requires distance at least 25 cm and vibration at most 2.5 m/s². Either warning threshold produces WARNING. Distance below 10 cm or vibration above 6.0 m/s² latches LOCKED; only `RESET` clears it. A missing MPU-6050 causes a fail-locked state.

| Endpoint | Purpose |
| --- | --- |
| `GET /api/status` | Current telemetry and connection status |
| `WS /ws` | Dashboard telemetry stream |
| `POST /command/RESET` | Clear a latched lock; live sensors can immediately relock it |
| `POST /command/SERVO:180` | Brief actuator test, rejected while LOCKED |

The ESP32 does not expose a general-purpose servo-angle command. The actuator test is intentionally limited and the firmware's lock state takes priority over it.

## Bench checks

- With the IMU resting still, check that the smoothed vibration approaches zero after the buffer fills.
- Compare HC-SR04 readings against a ruler over a short, unobstructed range; readings outside the sensor's useful range are reported as 999 cm.
- Bring a target within 10 cm, then move it away. Confirm the firmware remains LOCKED until reset and that the servo moves to its demonstration position.
- Disconnect the MPU-6050 and confirm the firmware reports LOCKED.