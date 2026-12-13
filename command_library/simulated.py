"""Hardware simulado para desarrollo y validación del framework HIL.

Cada clase imita la interfaz mínima de un instrumento real: PSU programable,
generador de señal ECG y un DUT que lee BPM por un canal simulado.

Cuando se enchufe hardware real, estas clases se reemplazan por drivers que
hablan SCPI/VISA/Serial — la Command Library y los TPS no cambian.
"""
from __future__ import annotations

import random
import time
from dataclasses import dataclass, field


@dataclass
class SimulatedPSU:
    """Fuente programable simulada."""
    output_on: bool = False
    voltage: float = 0.0
    current_limit: float = 1.0
    log: list[str] = field(default_factory=list)

    def power_on(self, voltage: float) -> None:
        if not 0.0 <= voltage <= 30.0:
            raise ValueError(f"Voltage {voltage} V out of safe range [0, 30]")
        self.voltage = voltage
        self.output_on = True
        self.log.append(f"PSU ON @ {voltage:.2f} V")

    def power_off(self) -> None:
        self.output_on = False
        self.voltage = 0.0
        self.log.append("PSU OFF")


@dataclass
class SimulatedECGGenerator:
    """Generador de señal ECG simulado (IEC 60601-2-27-like)."""
    rate_bpm: float = 0.0
    running: bool = False
    log: list[str] = field(default_factory=list)

    def set_rate(self, bpm: float) -> None:
        if not 20.0 <= bpm <= 300.0:
            raise ValueError(f"BPM {bpm} out of range [20, 300]")
        self.rate_bpm = bpm
        self.log.append(f"ECG rate set to {bpm} BPM")

    def start(self) -> None:
        if self.rate_bpm == 0.0:
            raise RuntimeError("ECG rate not configured")
        self.running = True
        self.log.append("ECG generator START")

    def stop(self) -> None:
        self.running = False
        self.log.append("ECG generator STOP")


@dataclass
class SimulatedDUT:
    """DUT simulado: lee la señal del generador y reporta BPM con ruido realista."""
    powered: bool = False
    acquiring: bool = False
    ecg_source: SimulatedECGGenerator | None = None
    noise_std_bpm: float = 1.2
    log: list[str] = field(default_factory=list)

    def bind_ecg(self, generator: SimulatedECGGenerator) -> None:
        self.ecg_source = generator

    def reset(self) -> None:
        self.acquiring = False
        self.log.append("DUT RESET")

    def start_acquisition(self) -> None:
        if not self.powered:
            raise RuntimeError("DUT not powered")
        if self.ecg_source is None or not self.ecg_source.running:
            raise RuntimeError("No ECG signal available")
        self.acquiring = True
        self.log.append("DUT acquisition START")

    def read_bpm(self) -> float:
        if not self.acquiring:
            raise RuntimeError("DUT not acquiring")
        true_bpm = self.ecg_source.rate_bpm
        measured = true_bpm + random.gauss(0.0, self.noise_std_bpm)
        self.log.append(f"DUT read BPM = {measured:.2f}")
        return measured


def sleep_seconds(seconds: float) -> None:
    if seconds < 0:
        raise ValueError("WAIT seconds must be non-negative")
    time.sleep(seconds)
