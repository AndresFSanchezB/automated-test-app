"""Widget de gráfico en vivo para la telemetría del DUT.

Durante la ejecución, el RunnerView:
  1. Recibe el ExecutionContext apenas arranca (vía on_context_ready).
  2. Si ctx.arduino existe, llama a `start(ctx.arduino, period_ms=100)`:
     enciende el STREAM del DUT y arranca un QTimer que redibuja el plot.
  3. Al terminar el test, `stop()` apaga el stream y detiene el timer.

Diseño: dos PlotItems apilados dentro de un GraphicsLayoutWidget
(patrón idiomático de pyqtgraph, sin ViewBox manual).
  * Superior:  Temperatura actual + Setpoint (°C)
  * Inferior:  Output heater (%)
Los ejes X están link-eados — hacer zoom/pan en uno mueve el otro.
"""
from __future__ import annotations

import contextlib
from typing import Any

import pyqtgraph as pg
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

pg.setConfigOption("background", "w")
pg.setConfigOption("foreground", "#1f2937")
pg.setConfigOption("antialias", True)


class LivePlot(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._arduino: Any = None
        self._timer = QTimer(self)
        self._timer.setInterval(100)   # 10 Hz refresh (más conservador)
        self._timer.timeout.connect(self._refresh)

        root = QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)

        header = QHBoxLayout()
        self.status_label = QLabel("Esperando ejecución…")
        self.status_label.setStyleSheet("color:#6b7280;")
        header.addWidget(self.status_label)
        header.addStretch()
        self.last_sample_label = QLabel("")
        self.last_sample_label.setStyleSheet("font-family:Consolas; color:#1f2937;")
        header.addWidget(self.last_sample_label)
        root.addLayout(header)

        # Layout con dos plots verticales, ejes X link-eados.
        self.layout_widget = pg.GraphicsLayoutWidget()
        root.addWidget(self.layout_widget, stretch=1)

        self.plot_temp = self.layout_widget.addPlot(row=0, col=0)
        self.plot_temp.setLabel("left", "Temperatura", units="°C")
        self.plot_temp.showGrid(x=True, y=True, alpha=0.3)
        self.plot_temp.addLegend(offset=(10, 10))
        self.plot_temp.setMouseEnabled(x=True, y=False)

        self.temp_curve = self.plot_temp.plot(
            pen=pg.mkPen("#2563eb", width=2.4), name="Temperatura"
        )
        self.sp_curve = self.plot_temp.plot(
            pen=pg.mkPen("#059669", width=1.8, style=Qt.DashLine), name="Setpoint"
        )

        self.plot_out = self.layout_widget.addPlot(row=1, col=0)
        self.plot_out.setLabel("left", "Output heater", units="%")
        self.plot_out.setLabel("bottom", "Tiempo", units="s")
        self.plot_out.showGrid(x=True, y=True, alpha=0.3)
        self.plot_out.setYRange(-5, 105)
        self.plot_out.setXLink(self.plot_temp)   # eje X compartido
        self.plot_out.setMouseEnabled(x=True, y=False)

        self.out_curve = self.plot_out.plot(
            pen=pg.mkPen("#f59e0b", width=2.0), name="Output (%)"
        )

        # Altura mínima del plot inferior para que no se aplaste.
        self.plot_out.setMinimumHeight(140)

    # ---------------------------------------------------- lifecycle API
    def clear(self) -> None:
        """Borra las curvas y el label. Seguro de llamar desde el UI thread."""
        self._timer.stop()
        self._arduino = None
        self._reset_curves()
        self.status_label.setText("Esperando ejecución…")
        self.last_sample_label.setText("")

    def start(self, arduino: Any, period_ms: int = 100) -> None:
        self._reset_curves()
        self._arduino = arduino
        if arduino is None:
            self.status_label.setText("Backend simulado (sin telemetría HW)")
            return
        try:
            arduino.clear_telemetry()
            arduino.stream_on(period_ms)
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"No se pudo iniciar stream: {exc}")
            self._arduino = None
            return
        self.status_label.setText(f"Streaming @ {period_ms} ms")
        self._timer.start()

    def stop(self) -> None:
        self._timer.stop()
        if self._arduino is not None:
            with contextlib.suppress(Exception):
                self._arduino.stream_off()
        self.status_label.setText("Detenido.")
        self._arduino = None

    # ---------------------------------------------------- internals
    def _reset_curves(self) -> None:
        self.temp_curve.setData([], [])
        self.sp_curve.setData([], [])
        self.out_curve.setData([], [])

    def _refresh(self) -> None:
        # Toda la función va envuelta: si hay un error de pyqtgraph durante
        # el repaint, no queremos matar la app — preferimos un plot congelado.
        try:
            if self._arduino is None:
                return
            samples = self._arduino.telemetry_samples()
            if not samples:
                return
            # Limitamos puntos mostrados a los últimos N para evitar que el
            # plot acumule demasiado.
            if len(samples) > 1500:
                samples = samples[-1500:]
            t0 = samples[0].t_dut_ms
            xs = [(s.t_dut_ms - t0) / 1000.0 for s in samples]
            self.temp_curve.setData(xs, [s.temp for s in samples])
            self.sp_curve.setData(xs,   [s.setpoint for s in samples])
            self.out_curve.setData(xs,  [s.output for s in samples])

            last = samples[-1]
            self.last_sample_label.setText(
                f"t={xs[-1]:5.2f}s · temp={last.temp:6.2f}°C · "
                f"sp={last.setpoint:5.2f}°C · out={last.output:5.1f}% · {last.state}"
            )
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"Plot error: {exc}")
