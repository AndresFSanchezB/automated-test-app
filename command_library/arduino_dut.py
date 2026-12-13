"""Driver Python para el firmware PID_DUT.

Protocolo (ver arduino/PID_DUT/PID_DUT.ino):
  * ASCII sobre USB-Serial, 115200 baud, terminador '\n'.
  * Tres clases de líneas que el DUT envía:
      OK           - respuesta positiva sin dato
      OK: <dato>   - respuesta positiva con dato
      ERR: <razón> - respuesta negativa
      EVENT:<tipo>[:<dato>]  - evento push, no pedido

Ejecutamos un reader thread en background que clasifica cada línea entrante:
las respuestas OK/ERR van a una cola (una por request), los EVENT se
acumulan en una lista timestamped que los tests pueden inspeccionar con
`wait_for_event()`.
"""
from __future__ import annotations

import queue
import threading
import time
from dataclasses import dataclass, field

import serial

DEFAULT_BAUD = 115200
BOOT_TIMEOUT_S = 5.0
COMMAND_TIMEOUT_S = 2.0


class ArduinoProtocolError(RuntimeError):
    """Respuesta inesperada o ERR del firmware."""


@dataclass
class DutEvent:
    t_rel: float          # segundos desde connect()
    raw: str              # línea completa "EVENT:SETTLED" o "EVENT:OVERSHOOT:2.34"
    kind: str             # "SETTLED", "OVERSHOOT", "FAULT"
    payload: str          # "" | "2.34" | "no converge"


@dataclass
class TelemetrySample:
    t_rel: float          # segundos desde connect()
    t_dut_ms: int         # millis() reportado por el DUT
    temp: float
    output: float
    setpoint: float
    state: str


@dataclass
class ArduinoDUT:
    """Driver de un DUT PID remoto conectado por USB-Serial."""

    port: str
    baud: int = DEFAULT_BAUD
    ser: serial.Serial | None = None
    firmware_id: str = ""

    _responses: queue.Queue = field(default_factory=queue.Queue)
    _events: list[DutEvent] = field(default_factory=list)
    _events_lock: threading.Lock = field(default_factory=threading.Lock)
    _telemetry: list[TelemetrySample] = field(default_factory=list)
    _telemetry_lock: threading.Lock = field(default_factory=threading.Lock)
    # Lock que serializa _send: evita que el UI thread y el worker thread
    # escriban al puerto COM al mismo tiempo (causaba un crash
    # RPC_E_CANTCALLOUT_ININPUTSYNCCALL en Windows).
    _send_lock: threading.Lock = field(default_factory=threading.Lock)
    _reader: threading.Thread | None = None
    _stop: threading.Event = field(default_factory=threading.Event)
    _t0: float = 0.0
    log: list[str] = field(default_factory=list)

    # ---------------------------------------------------- lifecycle
    def connect(self) -> None:
        self.ser = serial.Serial(self.port, self.baud, timeout=0.05)
        time.sleep(2.0)                         # reset del R4 por DTR
        self.ser.reset_input_buffer()
        self._t0 = time.monotonic()
        self._stop.clear()
        self._reader = threading.Thread(target=self._reader_loop,
                                        name="arduino-reader", daemon=True)
        self._reader.start()

        # Handshake: HELLO debe devolver OK: <firmware_id>
        t0 = time.monotonic()
        while time.monotonic() - t0 < BOOT_TIMEOUT_S:
            try:
                self.firmware_id = self.hello()
                self.log.append(f"CONNECT {self.port} :: {self.firmware_id}")
                return
            except ArduinoProtocolError:
                time.sleep(0.2)
        raise ArduinoProtocolError(f"No hubo respuesta a HELLO en {self.port}")

    def close(self) -> None:
        self._stop.set()
        if self._reader is not None:
            self._reader.join(timeout=1.0)
            self._reader = None
        if self.ser is not None:
            try:
                self.ser.close()
            finally:
                self.ser = None
                self.log.append("CLOSE")

    # ---------------------------------------------------- reader background
    def _reader_loop(self) -> None:
        buf = bytearray()
        while not self._stop.is_set():
            try:
                chunk = self.ser.read(128) if self.ser else b""
            except Exception:  # noqa: BLE001
                break
            if not chunk:
                continue
            buf.extend(chunk)
            while b"\n" in buf:
                line, _, rest = buf.partition(b"\n")
                buf = bytearray(rest)
                raw = line.decode("ascii", errors="replace").rstrip("\r").strip()
                if not raw:
                    continue
                self._classify(raw)

    def _classify(self, raw: str) -> None:
        if raw.startswith("EVENT:"):
            body = raw[len("EVENT:"):]
            if ":" in body:
                kind, _, payload = body.partition(":")
            else:
                kind, payload = body, ""
            ev = DutEvent(
                t_rel=time.monotonic() - self._t0,
                raw=raw, kind=kind.strip(), payload=payload.strip(),
            )
            with self._events_lock:
                self._events.append(ev)
            self.log.append(f"<< {raw}  (push @ t={ev.t_rel:.2f}s)")
            return

        if raw.startswith("TELEMETRY:"):
            self._store_telemetry(raw)
            return

        # OK / ERR / "READY" / otras — van a la cola de respuestas
        self._responses.put(raw)
        self.log.append(f"<< {raw}")

    def _store_telemetry(self, raw: str) -> None:
        """Parsea TELEMETRY:t=1234,temp=22.5,out=0.0,sp=45.0,state=RUNNING"""
        try:
            kv_part = raw[len("TELEMETRY:"):]
            kv = {}
            for chunk in kv_part.split(","):
                k, _, v = chunk.partition("=")
                kv[k.strip()] = v.strip()
            sample = TelemetrySample(
                t_rel=time.monotonic() - self._t0,
                t_dut_ms=int(kv.get("t", 0)),
                temp=float(kv.get("temp", 0.0)),
                output=float(kv.get("out", 0.0)),
                setpoint=float(kv.get("sp", 0.0)),
                state=kv.get("state", "?"),
            )
            with self._telemetry_lock:
                self._telemetry.append(sample)
        except Exception:  # noqa: BLE001
            # No queremos que una línea mal formada rompa el reader thread.
            self.log.append(f"!! telemetry parse error: {raw!r}")

    # ---------------------------------------------------- send/recv
    def _send(self, cmd: str) -> str:
        if self.ser is None:
            raise ArduinoProtocolError("ArduinoDUT no conectado")
        with self._send_lock:
            # Vaciar respuestas viejas por si quedó algo del handshake.
            while not self._responses.empty():
                try:
                    self._responses.get_nowait()
                except queue.Empty:
                    break
            line = (cmd.strip() + "\n").encode("ascii")
            self.ser.write(line)
            self.log.append(f">> {cmd}")
            try:
                raw = self._responses.get(timeout=COMMAND_TIMEOUT_S)
            except queue.Empty:
                raise ArduinoProtocolError(f"timeout en '{cmd}'")
            if raw.startswith("ERR:"):
                raise ArduinoProtocolError(f"{cmd}: {raw[4:].strip()}")
            if raw.startswith("OK:"):
                return raw[3:].strip()
            if raw == "OK":
                return ""
            # Algunas respuestas pueden colarse (p.ej. "READY" al bootear).
            # Ignorar y reintentar una vez.
            try:
                raw = self._responses.get(timeout=COMMAND_TIMEOUT_S)
            except queue.Empty:
                raise ArduinoProtocolError(f"timeout tras '{raw}' en '{cmd}'")
            if raw.startswith("OK:"): return raw[3:].strip()
            if raw == "OK": return ""
            if raw.startswith("ERR:"):
                raise ArduinoProtocolError(f"{cmd}: {raw[4:].strip()}")
            raise ArduinoProtocolError(f"respuesta inesperada a '{cmd}': {raw!r}")

    # ---------------------------------------------------- Events API
    def events(self) -> list[DutEvent]:
        with self._events_lock:
            return list(self._events)

    def clear_events(self) -> None:
        with self._events_lock:
            self._events.clear()

    def wait_for_event(self, kind: str, timeout: float = 10.0) -> DutEvent:
        """Bloquea hasta recibir un evento del tipo indicado (SETTLED, OVERSHOOT, FAULT).

        Solo considera eventos recibidos a partir de este punto; eventos
        previos no cuentan (usar clear_events() para resetear la historia
        antes de comandos que vayan a generar nuevos eventos).
        """
        start_idx = len(self.events())
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            with self._events_lock:
                for ev in self._events[start_idx:]:
                    if ev.kind.upper() == kind.upper():
                        return ev
            time.sleep(0.05)
        raise ArduinoProtocolError(
            f"evento '{kind}' no llegó en {timeout}s"
            f" (eventos vistos: {[e.kind for e in self.events()[start_idx:]]})"
        )

    # ---------------------------------------------------- Domain API (PID)
    def hello(self) -> str:
        return self._send("HELLO")

    def set_setpoint(self, celsius: float) -> None:
        self._send(f"SET_SETPOINT {celsius:.3f}")

    def set_gains(self, kp: float, ki: float, kd: float) -> None:
        self._send(f"SET_GAINS {kp:.3f} {ki:.3f} {kd:.3f}")

    def set_ambient(self, celsius: float) -> None:
        self._send(f"SET_AMBIENT {celsius:.3f}")

    def set_seed(self, seed: int) -> None:
        self._send(f"SET_SEED {int(seed)}")

    def start(self) -> None:
        self._send("START")

    def stop(self) -> None:
        self._send("STOP")

    def reset(self) -> None:
        self._send("RESET")

    def get_temp(self) -> float:
        return float(self._send("GET_TEMP"))

    def get_setpoint(self) -> float:
        return float(self._send("GET_SETPOINT"))

    def get_output(self) -> float:
        return float(self._send("GET_OUTPUT"))

    def get_error(self) -> float:
        return float(self._send("GET_ERROR"))

    def get_state(self) -> str:
        return self._send("GET_STATE")

    def get_ambient(self) -> float:
        return float(self._send("GET_AMBIENT"))

    # ---------------------------------------------------- Streaming API
    def stream_on(self, period_ms: int) -> None:
        self._send(f"STREAM_ON {int(period_ms)}")

    def stream_off(self) -> None:
        self._send("STREAM_OFF")

    def telemetry_samples(self) -> list[TelemetrySample]:
        with self._telemetry_lock:
            return list(self._telemetry)

    def clear_telemetry(self) -> None:
        with self._telemetry_lock:
            self._telemetry.clear()
