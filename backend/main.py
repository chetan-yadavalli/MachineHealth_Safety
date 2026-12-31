import asyncio
import json
import logging
import math
import os
import re
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

try:
    import serial
except ImportError:
    serial = None


logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("machine-health")

SERIAL_PORT = os.getenv("SERIAL_PORT", "COM3")
BAUD_RATE = int(os.getenv("BAUD_RATE", "115200"))
SIMULATE = os.getenv("SIMULATE", "false").lower() in {"1", "true", "yes"}
FRONTEND_FILE = Path(__file__).resolve().parents[1] / "frontend" / "index.html"


class TelemetryBridge:
    def __init__(self):
        self._lock = threading.Lock()
        self._serial = None
        self._snapshot = {
            "state": "OFFLINE",
            "shake": None,
            "dist_cm": None,
            "connected": False,
            "transport": "simulation" if SIMULATE else "USB serial",
            "updated_at": None,
        }
        self._sim_locked = False
        self._started_at = time.monotonic()

    def snapshot(self):
        with self._lock:
            return self._snapshot.copy()

    def _update(self, **values):
        with self._lock:
            self._snapshot.update(values)
            self._snapshot["updated_at"] = time.time()

    async def run(self):
        if SIMULATE:
            await self._run_simulator()
            return

        while True:
            device = None
            try:
                if serial is None:
                    raise RuntimeError("pyserial is not installed; install backend/requirements.txt")

                device = await asyncio.to_thread(
                    serial.Serial, SERIAL_PORT, BAUD_RATE, timeout=1
                )
                with self._lock:
                    self._serial = device
                self._update(connected=True, transport=f"USB serial · {SERIAL_PORT}")
                logger.info("Connected to %s at %s baud", SERIAL_PORT, BAUD_RATE)

                while True:
                    raw_line = await asyncio.to_thread(device.readline)
                    if raw_line:
                        self._accept_line(raw_line)
            except asyncio.CancelledError:
                raise
            except Exception as error:
                logger.warning("Serial unavailable (%s); retrying in 2 seconds", error)
                self._update(connected=False, state="OFFLINE")
                await asyncio.sleep(2)
            finally:
                with self._lock:
                    if self._serial is device:
                        self._serial = None
                if device is not None:
                    await asyncio.to_thread(device.close)

    def _accept_line(self, raw_line):
        try:
            data = json.loads(raw_line.decode("utf-8", errors="ignore").strip())
            state = data.get("state")
            shake = float(data["shake"])
            distance = float(data["dist_cm"])
            if state not in {"NORMAL", "WARNING", "LOCKED"}:
                return
            if not math.isfinite(shake) or not math.isfinite(distance):
                return
            self._update(
                state=state,
                shake=max(0.0, shake),
                dist_cm=max(0.0, distance),
                connected=True,
            )
        except (ValueError, TypeError, KeyError, json.JSONDecodeError):
            logger.debug("Ignored non-telemetry serial line")

    def _write_command(self, command):
        with self._lock:
            device = self._serial
            if device is None or not device.is_open:
                raise ConnectionError("ESP32 is not connected")
            device.write((command + "\n").encode("utf-8"))

    async def send_command(self, command):
        if SIMULATE:
            if command == "RESET":
                self._sim_locked = False
                self._update(state="NORMAL")
            return
        try:
            await asyncio.to_thread(self._write_command, command)
        except ConnectionError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error

    async def _run_simulator(self):
        self._update(connected=True, state="NORMAL", transport="SIMULATION")
        while True:
            phase = (time.monotonic() - self._started_at) % 30
            distance = 38.0
            shake = 0.18 + 0.08 * abs(math.sin(time.monotonic() * 1.7))
            if 8 <= phase < 12:
                distance = 21.5
                shake = 3.1
            if 20 <= phase < 20.5:
                distance = 8.0
                shake = 7.2
                self._sim_locked = True
            state = "LOCKED" if self._sim_locked else (
                "WARNING" if distance < 25 or shake > 2.5 else "NORMAL"
            )
            self._update(
                state=state,
                shake=round(shake, 2),
                dist_cm=round(distance, 1),
                connected=True,
                transport="SIMULATION",
            )
            await asyncio.sleep(0.1)


bridge = TelemetryBridge()


@asynccontextmanager
async def lifespan(app):
    reader = asyncio.create_task(bridge.run())
    try:
        yield
    finally:
        reader.cancel()
        try:
            await reader
        except asyncio.CancelledError:
            pass


app = FastAPI(title="Machine Health & Safety Node", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv(
        "CORS_ORIGINS", "http://127.0.0.1:8000,http://localhost:8000"
    ).split(","),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.get("/")
async def dashboard():
    return FileResponse(FRONTEND_FILE)


@app.get("/api/status")
async def status():
    return bridge.snapshot()


@app.post("/command/{cmd}")
async def send_command(cmd: str):
    if cmd == "RESET":
        await bridge.send_command(cmd)
        return {"status": "sent", "command": cmd}

    match = re.fullmatch(r"SERVO:(\d{1,3})", cmd)
    if match and int(match.group(1)) == 180:
        if bridge.snapshot()["state"] == "LOCKED":
            raise HTTPException(
                status_code=409, detail="Actuation test is disabled while the node is LOCKED"
            )
        await bridge.send_command(cmd)
        return {"status": "sent", "command": cmd}

    raise HTTPException(status_code=400, detail="Supported commands: RESET, SERVO:180")


@app.websocket("/ws")
async def telemetry_stream(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            await websocket.send_text(json.dumps(bridge.snapshot()))
            await asyncio.sleep(0.1)
    except WebSocketDisconnect:
        logger.debug("Dashboard disconnected")