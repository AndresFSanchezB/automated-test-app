"""Smoke test offscreen: construye la MainWindow, carga el .tps generado,
ejecuta el TPS a través del worker real y comprueba el estado final.

No requiere servidor gráfico (usa el plugin 'offscreen' de Qt).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from executor import tps_runner
from gui.main import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    win = MainWindow()
    tps_path = ROOT / "generated" / "ECG_001.tps"
    win.parsed = tps_runner.parse_tps(tps_path)
    win.tps_path = tps_path
    win._populate_table()
    row_count = win.table.rowCount()
    print(f"[smoke] rows after populate: {row_count}")

    done = {"status": None}
    orig = win._on_finished

    def on_finished(report):
        orig(report)
        done["status"] = report["status"]
        app.quit()

    win._on_finished = on_finished  # type: ignore[assignment]
    win._run_tps()

    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(app.quit)
    timer.start(15000)

    app.exec()

    print(f"[smoke] final status: {done['status']}")
    if done["status"] is None:
        print("[smoke] TIMEOUT - worker no terminó")
        return 1
    # Imprime medición para verificar que ctx funcionó en el thread
    if win.last_report:
        meas = win.last_report.get("measurements", {})
        print(f"[smoke] measurements keys: {list(meas.keys())}")
    return 0 if done["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
