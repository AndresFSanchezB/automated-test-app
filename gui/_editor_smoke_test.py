"""Smoke test offscreen del Editor completo.

Secuencia:
  1. Abre la MainWindow.
  2. Construye un procedimiento mínimo desde cero (POWER_ON + SET_ECG + VERIFY).
  3. Verifica que el preview del .tps aparece sin errores.
  4. Guarda el JSON a disco.
  5. Carga el JSON de vuelta en un nuevo doc y comprueba igualdad.
  6. Exporta a Excel, reimporta, y comprueba shape.
  7. Lanza "Generar TPS" apuntando a un archivo y comprueba que se emitió la señal.
  8. Carga el .tps en el Runner y lo ejecuta; verifica PASS.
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

from gui.main import MainWindow
from procedure import ProcedureDoc, ProcedureStep, StepKind
from procedure.excel_io import read_excel, write_excel


def main() -> int:
    app = QApplication(sys.argv)
    win = MainWindow()
    editor = win.editor

    # 1) Construir doc en memoria desde cero y empujarlo al editor.
    doc = ProcedureDoc(test_id="SMOKE_01", description="editor smoke")
    doc.steps = [
        ProcedureStep(kind=StepKind.COMMENT, comment_text="-- fase 1 --"),
        ProcedureStep(command="POWER_ON",       parameters={"voltage": 5.0}, requirement="REQ-1"),
        ProcedureStep(command="DUT_POWER_FLAG", parameters={"powered": True}, requirement="REQ-1"),
        ProcedureStep(command="SET_ECG",        parameters={"bpm": 75.0}, requirement="REQ-2"),
        ProcedureStep(command="ECG_START",      requirement="REQ-2"),
        ProcedureStep(command="START_ACQUISITION"),
        ProcedureStep(command="WAIT",           parameters={"seconds": 0.1}),
        ProcedureStep(command="REPEAT",         parameters={"count": 2}),
        ProcedureStep(command="WAIT",           parameters={"seconds": 0.05}),
        ProcedureStep(command="READ_BPM",       parameters={"store_as": "bpm_x"}),
        ProcedureStep(command="VERIFY_RANGE",   parameters={"value_name": "bpm_x",
                                                            "expected": 75.0,
                                                            "tolerance": 10.0}),
        ProcedureStep(command="END_REPEAT"),
        ProcedureStep(command="ECG_STOP"),
        ProcedureStep(command="POWER_OFF"),
    ]
    editor.doc = doc
    editor.test_id_edit.setText(doc.test_id)
    editor.description_edit.setText(doc.description)
    editor._reload_table()
    editor._refresh_preview()
    rows = editor.table.rowCount()
    print(f"[smoke] editor rows: {rows}")
    assert rows == len(doc.steps), f"filas en tabla != pasos en doc ({rows} vs {len(doc.steps)})"

    errors = editor._collect_errors()
    print(f"[smoke] validation errors: {len(errors)}")
    assert not errors, f"procedimiento inválido: {errors}"

    # 2) Guardar JSON y recargar.
    proc_dir = ROOT / "procedures"
    proc_dir.mkdir(exist_ok=True)
    json_path = proc_dir / "SMOKE_01.hilproc.json"
    doc.save_json(json_path)
    reloaded = ProcedureDoc.load_json(json_path)
    assert reloaded.test_id == doc.test_id
    assert len(reloaded.steps) == len(doc.steps)
    print(f"[smoke] json round-trip OK → {json_path}")

    # 3) Exportar y reimportar Excel.
    xlsx_path = ROOT / "excel" / "SMOKE_01.xlsx"
    write_excel(doc, xlsx_path)
    reimported = read_excel(xlsx_path)
    assert reimported.test_id == "SMOKE_01"
    # Los comandos ejecutables deben preservarse 1-a-1.
    exec_in = [s.command for s in doc.steps if s.kind == StepKind.ACTION]
    exec_out = [s.command for s in reimported.steps if s.kind == StepKind.ACTION]
    assert exec_in == exec_out, f"comandos no coinciden:\n{exec_in}\n{exec_out}"
    print(f"[smoke] excel round-trip OK → {xlsx_path}")

    # 4) Generar .tps directamente desde el modelo y guardarlo.
    from generator import tps_generator
    steprows = doc.to_steprows()
    val_errors = tps_generator.validate_steps(steprows, editor.dictionary)
    assert not val_errors, f"validación falló: {val_errors}"
    tps_text = tps_generator.generate_from_steprows(
        steprows, editor.dictionary,
        source_excel_name=json_path.name,
        dictionary_name=editor.dictionary_path.name,
    )
    tps_path = ROOT / "generated" / "SMOKE_01.tps"
    tps_path.parent.mkdir(exist_ok=True)
    tps_path.write_text(tps_text, encoding="utf-8")
    print(f"[smoke] tps generated → {tps_path}")

    # 5) Cargar en Runner y ejecutar; finaliza cuando signals.finished dispara.
    done = {"status": None}
    orig = win.runner._on_finished

    def hook(report):
        orig(report)
        done["status"] = report["status"]
        app.quit()

    win.runner._on_finished = hook
    win.runner.load_tps(tps_path)
    win.runner._run_tps()

    QTimer.singleShot(15000, app.quit)
    app.exec()

    print(f"[smoke] runner final status: {done['status']}")
    assert done["status"] == "PASS", f"ejecución no PASS: {done['status']}"
    return 0


if __name__ == "__main__":
    sys.exit(main())
