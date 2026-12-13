"""ExecutionContext: estado compartido entre los STEP de un TPS.

Cada bloque CODE del .tps se ejecuta con un único símbolo global expuesto:
`ctx`. Toda la comunicación entre comandos pasa por este contexto —
mediciones, resultados, referencias a instrumentos y DUT.

Backend selector
----------------
Por defecto todos los instrumentos son simulados. Si se define la variable
de entorno HIL_BACKEND=arduino, se conecta un ArduinoDUT real al puerto
indicado en HIL_SERIAL_PORT (por defecto COM3). El resto del framework no
cambia: las plantillas pueden referirse a `ctx.arduino.*` cuando el backend
real está activo, o a `ctx.dut.*`/`ctx.ecg.*`/`ctx.psu.*` para el flujo
simulado.
"""
from __future__ import annotations

import contextlib
import os
from dataclasses import dataclass, field
from typing import Any

from .simulated import SimulatedDUT, SimulatedECGGenerator, SimulatedPSU


@dataclass
class ExecutionContext:
    psu: SimulatedPSU = field(default_factory=SimulatedPSU)
    ecg: SimulatedECGGenerator = field(default_factory=SimulatedECGGenerator)
    dut: SimulatedDUT = field(default_factory=SimulatedDUT)

    # Backend real (puede ser None si HIL_BACKEND no está activado).
    arduino: Any = None

    values: dict[str, Any] = field(default_factory=dict)
    results: list[dict[str, Any]] = field(default_factory=list)
    step_log: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.dut.bind_ecg(self.ecg)
        if os.environ.get("HIL_BACKEND", "").lower() == "arduino":
            self._attach_arduino()

    def _attach_arduino(self) -> None:
        """Conecta el ArduinoDUT. Lazy-imported para no exigir PySerial en flujo simulado."""
        from .arduino_dut import ArduinoDUT

        port = os.environ.get("HIL_SERIAL_PORT", "COM3")
        self.arduino = ArduinoDUT(port=port)
        self.arduino.connect()

    def record_step(self, step_num: int, command: str, status: str,
                    detail: dict[str, Any] | None = None) -> None:
        self.step_log.append({
            "step": step_num,
            "command": command,
            "status": status,
            "detail": detail or {},
        })

    def close(self) -> None:
        """Libera recursos (puerto serial, etc)."""
        if self.arduino is not None:
            with contextlib.suppress(Exception):
                self.arduino.close()
