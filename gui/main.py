"""HIL Framework — ventana principal con pestañas Editor + Runner.

  * Editor: construir el procedimiento (dropdown de comandos, widgets tipados
    por parámetro, REPEAT visual, comentarios, preview del .tps en vivo).
    "Generar TPS →" crea el archivo y automáticamente lo carga en la pestaña
    Runner.
  * Runner: ejecuta el .tps cargado mostrando el estado en vivo y exporta
    reportes JSON/HTML.

Lanzamiento:
    python -m gui.main
"""
from __future__ import annotations

import faulthandler
import json
import os
import sys
from pathlib import Path
from typing import Any, ClassVar

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Capturar segfaults de C++ a archivo. Se crea/trunca al arrancar la app.
# Queda abierto toda la vida del proceso (faulthandler escribe en él).
_fault_log = open(ROOT / "gui_fault.log", "w", encoding="utf-8")  # noqa: SIM115
faulthandler.enable(file=_fault_log)

# Forzar renderer software de Qt. Evita un crash 0x8001010d
# (RPC_E_CANTCALLOUT_ININPUTSYNCCALL) que ocurre con pyqtgraph en Windows
# cuando el paint event del plot interactúa con COM durante la aceleración
# gráfica. Debe ir ANTES de crear QApplication.
os.environ.setdefault("QT_OPENGL", "software")
os.environ.setdefault("QSG_RHI_BACKEND", "software")

from PySide6.QtCore import QObject, Qt, QThread, Signal, Slot
from PySide6.QtGui import QAction, QColor, QFont
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QSplitter,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from executor import tps_runner
from executor.html_report import render_html

from .editor import ProcedureEditor
from .live_plot import LivePlot

DICTIONARY_PATH = ROOT / "dictionary" / "commands.json"


STATUS_COLORS = {
    "PASS":    QColor(220, 252, 231),
    "FAIL":    QColor(254, 226, 226),
    "ERROR":   QColor(254, 243, 199),
    "RUNNING": QColor(219, 234, 254),
    "PENDING": QColor(249, 250, 251),
}


class RunnerSignals(QObject):
    step_started = Signal(dict)
    step_finished = Signal(dict)
    block_event = Signal(dict)
    context_ready = Signal(object)   # ExecutionContext
    finished = Signal(dict)
    error = Signal(str)


class RunnerWorker(QObject):
    def __init__(self, parsed: tps_runner.ParsedTPS, signals: RunnerSignals):
        super().__init__()
        self.parsed = parsed
        self.signals = signals

    @Slot()
    def run(self) -> None:
        try:
            callbacks = tps_runner.RunnerCallbacks(
                on_step_start=lambda e: self.signals.step_started.emit(e),
                on_step_end=lambda e: self.signals.step_finished.emit(e),
                on_block=lambda e: self.signals.block_event.emit(e),
                on_context_ready=lambda ctx: self.signals.context_ready.emit(ctx),
            )
            report = tps_runner.run(self.parsed, callbacks=callbacks)
            self.signals.finished.emit(report)
        except Exception as exc:  # noqa: BLE001
            self.signals.error.emit(f"{type(exc).__name__}: {exc}")


class RunnerView(QWidget):
    """Widget que carga y ejecuta archivos .tps en vivo."""

    COLUMNS: ClassVar[list[str]] = [
        "#", "Comando", "Parámetros", "Requisito", "Iter",
        "Estado", "Duración (s)", "Detalle",
    ]

    status_message = Signal(str)

    def __init__(self, root_dir: Path, parent: QWidget | None = None):
        super().__init__(parent)
        self.root_dir = root_dir
        self.parsed: tps_runner.ParsedTPS | None = None
        self.tps_path: Path | None = None
        self.last_report: dict[str, Any] | None = None
        self.worker_thread: QThread | None = None
        self._row_index: dict[tuple[int, int | None], int] = {}
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)

        toolbar = QToolBar()
        self.action_open = QAction("Abrir TPS…", self)
        self.action_open.triggered.connect(self._open_tps)
        toolbar.addAction(self.action_open)
        self.action_run = QAction("Ejecutar", self)
        self.action_run.triggered.connect(self._run_tps)
        self.action_run.setEnabled(False)
        toolbar.addAction(self.action_run)
        self.action_export_html = QAction("Exportar HTML…", self)
        self.action_export_html.triggered.connect(self._export_html)
        self.action_export_html.setEnabled(False)
        toolbar.addAction(self.action_export_html)
        self.action_export_json = QAction("Exportar JSON…", self)
        self.action_export_json.triggered.connect(self._export_json)
        self.action_export_json.setEnabled(False)
        toolbar.addAction(self.action_export_json)
        root.addWidget(toolbar)

        self.header_label = QLabel("Sin TPS cargado.")
        self.header_label.setStyleSheet("font-size:13px; color:#374151;")
        root.addWidget(self.header_label)

        splitter = QSplitter(Qt.Horizontal)

        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        hh = self.table.horizontalHeader()
        hh.setStretchLastSection(True)
        hh.setSectionResizeMode(QHeaderView.ResizeToContents)
        splitter.addWidget(self.table)

        right = QTabWidget()
        mono = QFont("Consolas")
        mono.setStyleHint(QFont.Monospace)

        self.log_view = QPlainTextEdit(); self.log_view.setReadOnly(True); self.log_view.setFont(mono)
        right.addTab(self.log_view, "Log")
        self.measurements_view = QPlainTextEdit(); self.measurements_view.setReadOnly(True); self.measurements_view.setFont(mono)
        right.addTab(self.measurements_view, "Mediciones")
        self.verifications_view = QPlainTextEdit(); self.verifications_view.setReadOnly(True); self.verifications_view.setFont(mono)
        right.addTab(self.verifications_view, "Verificaciones")
        self.instruments_view = QPlainTextEdit(); self.instruments_view.setReadOnly(True); self.instruments_view.setFont(mono)
        right.addTab(self.instruments_view, "Instrumentos")

        self.live_plot = LivePlot()
        right.addTab(self.live_plot, "Gráfico en vivo")

        splitter.addWidget(right)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        root.addWidget(splitter, stretch=1)

        progress_bar = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress.setMaximumWidth(260)
        self.progress.setFormat("%v / %m")
        progress_bar.addStretch()
        progress_bar.addWidget(QLabel("Progreso:"))
        progress_bar.addWidget(self.progress)
        root.addLayout(progress_bar)

    # ---------------------------------------------------- public API
    def load_tps(self, path: Path) -> None:
        try:
            parsed = tps_runner.parse_tps(path)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Error al parsear TPS", str(exc))
            return
        self.parsed = parsed
        self.tps_path = path
        self._populate_table()
        self._clear_right_panels()
        self.log_view.appendPlainText(f"[OPEN] {path}")
        self.action_run.setEnabled(True)
        self.action_export_html.setEnabled(False)
        self.action_export_json.setEnabled(False)
        header = parsed.header
        self.header_label.setText(
            f"Test: <b>{header.get('TEST_ID','?')}</b> &middot; "
            f"Generado: {header.get('GENERATION_DATE','?')} &middot; "
            f"Diccionario: {header.get('DICTIONARY_VERSION','?')} &middot; "
            f"Requisitos: {header.get('REQUIREMENTS','-')}"
        )
        self.status_message.emit(f"TPS cargado — {len(parsed.steps)} pasos declarados.")

    # ---------------------------------------------------- actions
    def _open_tps(self) -> None:
        default_dir = str(self.root_dir / "generated")
        path_str, _ = QFileDialog.getOpenFileName(
            self, "Abrir archivo .tps", default_dir, "TPS (*.tps);;Todos (*.*)"
        )
        if not path_str:
            return
        self.load_tps(Path(path_str))

    def _populate_table(self) -> None:
        self.table.setRowCount(0)
        self._row_index.clear()
        if self.parsed is None:
            return

        logical = tps_runner._expand_repeats(
            self.parsed.steps, tps_runner.RunnerCallbacks()
        )
        self.table.setRowCount(len(logical))
        for row, item in enumerate(logical):
            step = item["step"]
            iteration = item["iteration"]
            iter_cell = f"{iteration}/{item['iter_total']}" if iteration else "-"
            key = (step.number, iteration)
            self._row_index[key] = row

            cells = [
                str(step.number), step.command, step.parameters,
                step.requirement or "-", iter_cell, "PENDING", "-",
                step.notes or "-",
            ]
            for col, text in enumerate(cells):
                it = QTableWidgetItem(text)
                if col in (0, 4, 5, 6):
                    it.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row, col, it)
            self._paint_row(row, "PENDING")

        self.progress.setMaximum(len(logical) if logical else 1)
        self.progress.setValue(0)
        self.table.resizeColumnsToContents()

    def _clear_right_panels(self) -> None:
        self.log_view.clear()
        self.measurements_view.clear()
        self.verifications_view.clear()
        self.instruments_view.clear()

    def _run_tps(self) -> None:
        if self.parsed is None:
            return
        self._populate_table()
        self._clear_right_panels()
        self.live_plot.clear()      # borra curvas aunque el plot esté visible
        self.log_view.appendPlainText(
            f"[RUN] Iniciando {self.tps_path.name if self.tps_path else '?'}"
        )
        self.action_run.setEnabled(False)
        self.action_open.setEnabled(False)
        self.action_export_html.setEnabled(False)
        self.action_export_json.setEnabled(False)

        signals = RunnerSignals()
        signals.step_started.connect(self._on_step_started)
        signals.step_finished.connect(self._on_step_finished)
        signals.block_event.connect(self._on_block_event)
        signals.context_ready.connect(self._on_context_ready)
        signals.finished.connect(self._on_finished)
        signals.error.connect(self._on_error)
        self._signals = signals  # keep-alive

        thread = QThread(self)
        worker = RunnerWorker(self.parsed, signals)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        self.worker_thread = thread
        self._worker = worker
        thread.start()

    # ---------------------------------------------------- slots
    @Slot(dict)
    def _on_step_started(self, entry: dict[str, Any]) -> None:
        key = (entry["step"], entry.get("iteration"))
        row = self._row_index.get(key)
        if row is None:
            return
        self._set_cell(row, 5, "RUNNING")
        self._paint_row(row, "RUNNING")
        iter_tag = f" iter {entry['iteration']}/{entry['iter_total']}" if entry.get("iteration") else ""
        self.log_view.appendPlainText(
            f"[STEP {entry['step']}{iter_tag}] {entry['command']}  {entry.get('parameters','')}"
        )
        self.table.scrollToItem(self.table.item(row, 0))

    @Slot(dict)
    def _on_step_finished(self, entry: dict[str, Any]) -> None:
        key = (entry["step"], entry.get("iteration"))
        row = self._row_index.get(key)
        if row is None:
            return
        status = entry["status"]
        self._set_cell(row, 5, status)
        self._set_cell(row, 6, f"{entry.get('duration_s', 0):.4f}")
        detail = entry.get("error") or entry.get("notes") or ""
        self._set_cell(row, 7, detail or "-")
        self._paint_row(row, status)
        self.progress.setValue(self.progress.value() + 1)

        tag = "OK " if status == "PASS" else ("FAIL" if status == "FAIL" else "ERR ")
        msg = f"  └─ [{tag}] {status}  ({entry.get('duration_s', 0):.3f}s)"
        if entry.get("error"):
            msg += f"  :: {entry['error']}"
        self.log_view.appendPlainText(msg)

    @Slot(dict)
    def _on_block_event(self, event: dict[str, Any]) -> None:
        if event.get("event") == "REPEAT_START":
            self.log_view.appendPlainText(
                f"[REPEAT] bloque STEP {event['step']} se repetirá {event['count']} veces"
            )
        elif event.get("event") == "REPEAT_END":
            self.log_view.appendPlainText(f"[REPEAT] fin del bloque en STEP {event['step']}")

    @Slot(object)
    def _on_context_ready(self, ctx: Any) -> None:
        """Al arrancar el runner recibimos el ExecutionContext. Si tiene
        arduino, encendemos el streaming de telemetría para que el plot
        se vaya llenando mientras los pasos se ejecutan."""
        arduino = getattr(ctx, "arduino", None)
        self.live_plot.start(arduino, period_ms=100)

    @Slot(dict)
    def _on_finished(self, report: dict[str, Any]) -> None:
        self.last_report = report
        overall = report["status"]
        self.status_message.emit(f"Finalizado — {overall}")
        self.log_view.appendPlainText(f"[DONE] Estado global: {overall}")
        self.measurements_view.setPlainText(json.dumps(
            report.get("measurements", {}), indent=2, default=str
        ))
        self.verifications_view.setPlainText(json.dumps(
            report.get("verifications", []), indent=2, default=str
        ))
        logs_text = []
        for name, entries in report.get("instrument_logs", {}).items():
            logs_text.append(f"=== {name.upper()} ===")
            logs_text.extend(entries or ["(vacío)"])
            logs_text.append("")
        self.instruments_view.setPlainText("\n".join(logs_text))
        self.live_plot.stop()
        self._cleanup_thread()
        self.action_run.setEnabled(True)
        self.action_open.setEnabled(True)
        self.action_export_html.setEnabled(True)
        self.action_export_json.setEnabled(True)

    @Slot(str)
    def _on_error(self, message: str) -> None:
        self.log_view.appendPlainText(f"[FATAL] {message}")
        self.status_message.emit("Error durante la ejecución.")
        self.live_plot.stop()
        self._cleanup_thread()
        self.action_run.setEnabled(True)
        self.action_open.setEnabled(True)

    def _cleanup_thread(self) -> None:
        if self.worker_thread is not None:
            self.worker_thread.quit()
            self.worker_thread.wait()
            self.worker_thread = None

    # ---------------------------------------------------- export
    def _export_html(self) -> None:
        if self.last_report is None:
            return
        test_id = self.last_report.get("test_id", "report")
        default = str(self.root_dir / "reports" / f"{test_id}_report.html")
        path_str, _ = QFileDialog.getSaveFileName(
            self, "Guardar reporte HTML", default, "HTML (*.html)"
        )
        if not path_str:
            return
        Path(path_str).write_text(render_html(self.last_report), encoding="utf-8")
        self.status_message.emit(f"HTML guardado en {path_str}")

    def _export_json(self) -> None:
        if self.last_report is None:
            return
        test_id = self.last_report.get("test_id", "report")
        default = str(self.root_dir / "reports" / f"{test_id}_report.json")
        path_str, _ = QFileDialog.getSaveFileName(
            self, "Guardar reporte JSON", default, "JSON (*.json)"
        )
        if not path_str:
            return
        Path(path_str).write_text(
            json.dumps(self.last_report, indent=2, default=str), encoding="utf-8"
        )
        self.status_message.emit(f"JSON guardado en {path_str}")

    # ---------------------------------------------------- helpers
    def _set_cell(self, row: int, col: int, text: str) -> None:
        item = self.table.item(row, col)
        if item is None:
            self.table.setItem(row, col, QTableWidgetItem(text))
        else:
            item.setText(text)

    def _paint_row(self, row: int, status: str) -> None:
        color = STATUS_COLORS.get(status, STATUS_COLORS["PENDING"])
        for col in range(self.table.columnCount()):
            it = self.table.item(row, col)
            if it is not None:
                it.setBackground(color)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("HIL Framework")
        self.resize(1360, 820)

        self.editor = ProcedureEditor(ROOT, DICTIONARY_PATH)
        self.runner = RunnerView(ROOT)

        tabs = QTabWidget()
        tabs.addTab(self.editor, "Editor")
        tabs.addTab(self.runner, "Runner")
        self.tabs = tabs
        self.setCentralWidget(tabs)

        status = QStatusBar()
        self.setStatusBar(status)
        self.status_label = QLabel("Listo.")
        status.addWidget(self.status_label)

        self.editor.tps_generated.connect(self._on_tps_generated)
        self.editor.status_message.connect(self.status_label.setText)
        self.runner.status_message.connect(self.status_label.setText)

    @Slot(Path)
    def _on_tps_generated(self, path: Path) -> None:
        self.runner.load_tps(path)
        self.tabs.setCurrentWidget(self.runner)


def main() -> None:
    from PySide6.QtCore import Qt
    QApplication.setAttribute(Qt.AA_UseSoftwareOpenGL, True)
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts, False)
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
