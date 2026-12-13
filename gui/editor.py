"""ProcedureEditor: editor visual de procedimientos HIL.

Columnas de la tabla:
  #  |  Comando  |  Parámetros (widgets inline)  |  Requisito  |  Notas

Soporta:
  * Dropdown de comandos poblado desde el diccionario (incluye comentarios).
  * Widgets tipados por parámetro usando la metadata del diccionario.
  * Bloques REPEAT visualmente indentados (fondo gris + sangría).
  * Comentarios/separadores (filas no ejecutables en gris claro).
  * Preview del .tps en vivo a la derecha.
  * Validación en vivo contra el diccionario.
  * Guardar/abrir `.hilproc.json`; exportar/importar `.xlsx`.
  * "Generar TPS": produce un .tps y lo entrega al Runner.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, ClassVar

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QColor, QFont, QPalette
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from generator import tps_generator
from procedure import ProcedureDoc, ProcedureStep, StepKind
from procedure.excel_io import read_excel, write_excel

from .param_widgets import ParamWidget, make_param_widget

COMMENT_SENTINEL = "— COMENTARIO —"

ROW_COLORS = {
    "normal":  QColor(255, 255, 255),
    "comment": QColor(240, 240, 240),
    "repeat":  QColor(236, 244, 255),   # celeste suave para marcar REPEAT/END_REPEAT
    "inside":  QColor(249, 251, 255),   # más suave aún para filas dentro del REPEAT
    "error":   QColor(254, 226, 226),
}


class ParametersCellWidget(QWidget):
    """Cell widget con un ParamWidget por parámetro, horizontal."""

    changed = Signal()

    def __init__(self, command_def: dict[str, Any] | None):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 2, 4, 2)
        layout.setSpacing(6)
        self._param_widgets: dict[str, ParamWidget] = {}

        params = (command_def or {}).get("parameters", [])
        for p in params:
            w = make_param_widget(p)
            w.changed.connect(self.changed.emit)
            layout.addWidget(w)
            self._param_widgets[p["name"]] = w
        layout.addStretch()

    def values(self) -> dict[str, Any]:
        return {name: w.value() for name, w in self._param_widgets.items()}

    def set_values(self, values: dict[str, Any]) -> None:
        for name, v in values.items():
            if name in self._param_widgets:
                self._param_widgets[name].set_value(v)


class ProcedureEditor(QWidget):
    """Widget principal del editor.

    Señales:
      * `tps_generated(Path)`: emitida cuando el usuario pulsa "Generar TPS"
        con la ruta del archivo .tps producido.
    """

    COLUMNS: ClassVar[list[str]] = ["#", "Comando", "Parámetros", "Requisito", "Notas"]
    tps_generated = Signal(Path)
    status_message = Signal(str)

    def __init__(self, root_dir: Path, dictionary_path: Path,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.root_dir = root_dir
        self.dictionary_path = dictionary_path
        self.dictionary = tps_generator.load_dictionary(dictionary_path)
        self.command_names = sorted(self.dictionary["commands"].keys())

        self.doc = ProcedureDoc(test_id="NEW_TEST")
        self.current_file: Path | None = None
        self._suspend_signals = False

        self._build_ui()
        self._add_empty_row()
        self._refresh_preview()

    # ---------------------------------------------------- UI
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)

        # Barra superior: metadata del test
        meta_bar = QHBoxLayout()
        meta_bar.addWidget(QLabel("Test ID:"))
        self.test_id_edit = QLineEdit(self.doc.test_id)
        self.test_id_edit.setMaximumWidth(220)
        self.test_id_edit.textEdited.connect(self._on_test_id_changed)
        meta_bar.addWidget(self.test_id_edit)

        meta_bar.addWidget(QLabel("Descripción:"))
        self.description_edit = QLineEdit(self.doc.description)
        self.description_edit.textEdited.connect(self._on_description_changed)
        meta_bar.addWidget(self.description_edit, stretch=1)

        self.status_label = QLabel("")
        self.status_label.setStyleSheet("color:#6b7280; padding-left:12px;")
        meta_bar.addWidget(self.status_label)
        root.addLayout(meta_bar)

        # Toolbar
        toolbar = QToolBar()
        self._add_action(toolbar, "Nuevo",        self._new_doc)
        self._add_action(toolbar, "Abrir JSON…",  self._open_json)
        self._add_action(toolbar, "Guardar JSON…", self._save_json)
        toolbar.addSeparator()
        self._add_action(toolbar, "Importar Excel…", self._import_excel)
        self._add_action(toolbar, "Exportar Excel…", self._export_excel)
        toolbar.addSeparator()
        self._add_action(toolbar, "+ Fila",        self._add_empty_row)
        self._add_action(toolbar, "- Fila",        self._remove_selected_row)
        self._add_action(toolbar, "↑",             lambda: self._move_selected_row(-1))
        self._add_action(toolbar, "↓",             lambda: self._move_selected_row(+1))
        toolbar.addSeparator()
        self._add_action(toolbar, "Envolver en REPEAT", self._wrap_in_repeat)
        self._add_action(toolbar, "Desenvolver REPEAT",  self._unwrap_repeat)
        self._add_action(toolbar, "+ Comentario",        self._add_comment_row)
        toolbar.addSeparator()
        self._add_action(toolbar, "Generar TPS →", self._generate_tps)
        root.addWidget(toolbar)

        # Split: tabla + preview
        split = QSplitter(Qt.Horizontal)

        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.AllEditTriggers)
        self.table.itemChanged.connect(self._on_item_changed)
        hh = self.table.horizontalHeader()
        hh.setStretchLastSection(True)
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        hh.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        split.addWidget(self.table)

        preview_panel = QWidget()
        pv = QVBoxLayout(preview_panel)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.addWidget(QLabel("<b>Preview .tps</b> (actualizado en vivo)"))
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        mono = QFont("Consolas")
        mono.setStyleHint(QFont.Monospace)
        self.preview.setFont(mono)
        pv.addWidget(self.preview)

        pv.addWidget(QLabel("<b>Validación</b>"))
        self.errors_view = QPlainTextEdit()
        self.errors_view.setReadOnly(True)
        self.errors_view.setMaximumHeight(140)
        self.errors_view.setFont(mono)
        pv.addWidget(self.errors_view)

        split.addWidget(preview_panel)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        root.addWidget(split, stretch=1)

    def _add_action(self, bar: QToolBar, label: str, handler: Callable[[], None]) -> QAction:
        act = QAction(label, self)
        act.triggered.connect(handler)
        bar.addAction(act)
        return act

    # ---------------------------------------------------- Doc operations
    def _on_test_id_changed(self, text: str) -> None:
        self.doc.test_id = text or "NEW_TEST"
        self._refresh_preview()

    def _on_description_changed(self, text: str) -> None:
        self.doc.description = text

    def _new_doc(self) -> None:
        self.doc = ProcedureDoc(test_id="NEW_TEST")
        self.current_file = None
        self.test_id_edit.setText(self.doc.test_id)
        self.description_edit.setText("")
        self._reload_table()
        self._add_empty_row()
        self._refresh_preview()
        self.status_message.emit("Nuevo procedimiento en memoria.")

    def _open_json(self) -> None:
        default = str(self.root_dir / "procedures")
        path_str, _ = QFileDialog.getOpenFileName(
            self, "Abrir procedimiento JSON", default,
            "Procedure (*.hilproc.json *.json);;Todos (*.*)",
        )
        if not path_str:
            return
        try:
            self.doc = ProcedureDoc.load_json(Path(path_str))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Error", str(exc))
            return
        self.current_file = Path(path_str)
        self.test_id_edit.setText(self.doc.test_id)
        self.description_edit.setText(self.doc.description)
        self._reload_table()
        self._refresh_preview()
        self.status_message.emit(f"Cargado {path_str}")

    def _save_json(self) -> None:
        default = str(self.current_file or (self.root_dir / "procedures" / f"{self.doc.test_id}.hilproc.json"))
        path_str, _ = QFileDialog.getSaveFileName(
            self, "Guardar procedimiento JSON", default,
            "Procedure (*.hilproc.json);;JSON (*.json)",
        )
        if not path_str:
            return
        path = Path(path_str)
        self.doc.save_json(path)
        self.current_file = path
        self.status_message.emit(f"Guardado en {path}")

    def _import_excel(self) -> None:
        default = str(self.root_dir / "excel")
        path_str, _ = QFileDialog.getOpenFileName(
            self, "Importar Excel", default, "Excel (*.xlsx)",
        )
        if not path_str:
            return
        try:
            self.doc = read_excel(Path(path_str))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Error al importar", str(exc))
            return
        self.current_file = None
        self.test_id_edit.setText(self.doc.test_id)
        self.description_edit.setText(self.doc.description)
        self._reload_table()
        self._refresh_preview()
        self.status_message.emit(f"Importado desde {path_str}")

    def _export_excel(self) -> None:
        default = str(self.root_dir / "excel" / f"{self.doc.test_id}.xlsx")
        path_str, _ = QFileDialog.getSaveFileName(
            self, "Exportar a Excel", default, "Excel (*.xlsx)",
        )
        if not path_str:
            return
        write_excel(self.doc, Path(path_str))
        self.status_message.emit(f"Exportado a {path_str}")

    def _generate_tps(self) -> None:
        errors = self._collect_errors()
        if errors:
            QMessageBox.warning(self, "No se puede generar",
                                "Corregí errores primero:\n\n" + "\n".join(errors))
            return
        steprows = self.doc.to_steprows()
        if not steprows:
            QMessageBox.warning(self, "Vacío", "El procedimiento no tiene pasos ejecutables.")
            return
        default = str(self.root_dir / "generated" / f"{self.doc.test_id}.tps")
        path_str, _ = QFileDialog.getSaveFileName(
            self, "Guardar TPS", default, "TPS (*.tps)",
        )
        if not path_str:
            return
        try:
            tps_text = tps_generator.generate_from_steprows(
                steprows, self.dictionary,
                source_excel_name=(self.current_file.name if self.current_file else f"{self.doc.test_id}.hilproc.json"),
                dictionary_name=self.dictionary_path.name,
            )
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Error al generar", str(exc))
            return
        out_path = Path(path_str)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(tps_text, encoding="utf-8")
        self.status_message.emit(f"TPS generado: {out_path}")
        self.tps_generated.emit(out_path)

    # ---------------------------------------------------- Table <-> Doc
    def _reload_table(self) -> None:
        self._suspend_signals = True
        try:
            self.table.setRowCount(0)
            for step in self.doc.steps:
                self._append_row_from_step(step)
        finally:
            self._suspend_signals = False
        self._reindex_and_recolor()

    def _append_row_from_step(self, step: ProcedureStep) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setRowHeight(row, 32)

        self.table.setItem(row, 0, self._center_item(""))

        combo = QComboBox()
        combo.addItem(COMMENT_SENTINEL)
        for name in self.command_names:
            combo.addItem(name)
        if step.kind == StepKind.COMMENT:
            combo.setCurrentIndex(0)
        else:
            idx = combo.findText(step.command)
            combo.setCurrentIndex(max(idx, 0))
        combo.currentTextChanged.connect(lambda _text, r=row: self._on_command_changed(r))
        self.table.setCellWidget(row, 1, combo)

        self._install_params_widget(row, step)
        self.table.setItem(row, 3, QTableWidgetItem(step.requirement))
        notes_text = step.comment_text if step.kind == StepKind.COMMENT else step.notes
        self.table.setItem(row, 4, QTableWidgetItem(notes_text))

    def _install_params_widget(self, row: int, step: ProcedureStep) -> None:
        if step.kind == StepKind.COMMENT:
            placeholder = QLabel("  (comentario — no ejecutable)")
            placeholder.setStyleSheet("color:#6b7280; font-style:italic;")
            self.table.setCellWidget(row, 2, placeholder)
            return
        cmd_def = self.dictionary["commands"].get(step.command)
        w = ParametersCellWidget(cmd_def)
        w.set_values(step.parameters)
        w.changed.connect(lambda r=row: self._on_params_changed(r))
        self.table.setCellWidget(row, 2, w)

    def _snapshot_doc_from_table(self) -> None:
        steps: list[ProcedureStep] = []
        for row in range(self.table.rowCount()):
            combo = self.table.cellWidget(row, 1)
            if not isinstance(combo, QComboBox):
                continue  # fila incompleta durante reconstrucción asíncrona
            command_name = combo.currentText()
            req_item = self.table.item(row, 3)
            note_item = self.table.item(row, 4)
            requirement = req_item.text() if req_item else ""
            notes_text = note_item.text() if note_item else ""

            if command_name == COMMENT_SENTINEL:
                steps.append(ProcedureStep(
                    kind=StepKind.COMMENT,
                    comment_text=notes_text,
                ))
                continue

            params_widget = self.table.cellWidget(row, 2)
            params = params_widget.values() if isinstance(params_widget, ParametersCellWidget) else {}
            steps.append(ProcedureStep(
                kind=StepKind.ACTION,
                command=command_name,
                parameters=params,
                requirement=requirement,
                notes=notes_text,
            ))
        self.doc.steps = steps

    def _add_empty_row(self) -> None:
        step = ProcedureStep(kind=StepKind.ACTION, command=self.command_names[0] if self.command_names else "")
        self._append_row_from_step(step)
        self._on_table_changed()

    def _add_comment_row(self) -> None:
        text, ok = QInputDialog.getText(self, "Comentario", "Texto del separador:")
        if not ok:
            return
        self._append_row_from_step(ProcedureStep(kind=StepKind.COMMENT, comment_text=text))
        self._on_table_changed()

    def _remove_selected_row(self) -> None:
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        for r in rows:
            self.table.removeRow(r)
        self._on_table_changed()

    def _move_selected_row(self, delta: int) -> None:
        selected = {i.row() for i in self.table.selectedIndexes()}
        if len(selected) != 1:
            return
        src = next(iter(selected))
        dst = src + delta
        if not 0 <= dst < self.table.rowCount():
            return
        self._snapshot_doc_from_table()
        self.doc.steps[src], self.doc.steps[dst] = self.doc.steps[dst], self.doc.steps[src]
        self._reload_table()
        self.table.selectRow(dst)

    def _wrap_in_repeat(self) -> None:
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        if not rows:
            return
        count, ok = QInputDialog.getInt(self, "REPEAT", "Repetir N veces:", 2, 1, 10000)
        if not ok:
            return
        self._snapshot_doc_from_table()
        start, end = rows[0], rows[-1]
        begin = ProcedureStep(kind=StepKind.ACTION, command="REPEAT",
                              parameters={"count": count})
        endr = ProcedureStep(kind=StepKind.ACTION, command="END_REPEAT")
        self.doc.steps = (self.doc.steps[:start] + [begin]
                          + self.doc.steps[start:end + 1]
                          + [endr] + self.doc.steps[end + 1:])
        self._reload_table()

    def _unwrap_repeat(self) -> None:
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        if not rows:
            return
        self._snapshot_doc_from_table()
        # Buscar REPEAT a la izquierda del primer seleccionado y END_REPEAT a la derecha.
        start = next((i for i in range(rows[0], -1, -1)
                      if self.doc.steps[i].command == "REPEAT"), None)
        end = next((i for i in range(rows[-1], len(self.doc.steps))
                    if self.doc.steps[i].command == "END_REPEAT"), None)
        if start is None or end is None:
            QMessageBox.information(self, "REPEAT", "No se encontró un bloque REPEAT que contenga la selección.")
            return
        del self.doc.steps[end]
        del self.doc.steps[start]
        self._reload_table()

    # ---------------------------------------------------- Change handlers
    def _on_item_changed(self, _item: QTableWidgetItem) -> None:
        if self._suspend_signals:
            return
        self._on_table_changed()

    def _on_command_changed(self, row: int) -> None:
        if self._suspend_signals:
            return
        combo: QComboBox = self.table.cellWidget(row, 1)
        if not isinstance(combo, QComboBox):
            return
        command_name = combo.currentText()
        if command_name == COMMENT_SENTINEL:
            step = ProcedureStep(kind=StepKind.COMMENT)
        else:
            step = ProcedureStep(kind=StepKind.ACTION, command=command_name)
            cmd_def = self.dictionary["commands"].get(command_name, {})
            for p in cmd_def.get("parameters", []):
                if p.get("type") in {"int", "float"}:
                    step.parameters[p["name"]] = p.get("min", 0)
                elif p["type"] == "bool":
                    step.parameters[p["name"]] = False
                else:
                    step.parameters[p["name"]] = ""
        self._install_params_widget(row, step)
        self._on_table_changed()

    def _on_params_changed(self, _row: int) -> None:
        self._on_table_changed()

    def _on_table_changed(self) -> None:
        self._snapshot_doc_from_table()
        self._reindex_and_recolor()
        self._refresh_preview()

    # ---------------------------------------------------- Rendering helpers
    def _reindex_and_recolor(self) -> None:
        depth = 0
        step_num = 0
        for row in range(self.table.rowCount()):
            combo: QComboBox = self.table.cellWidget(row, 1)
            command = combo.currentText() if combo else ""

            color_key = "normal"
            number_text = ""
            indent_prefix = ""

            if command == COMMENT_SENTINEL:
                color_key = "comment"
            elif command == "REPEAT":
                color_key = "repeat"
                step_num += 1
                number_text = str(step_num)
            elif command == "END_REPEAT":
                depth = max(depth - 1, 0)
                color_key = "repeat"
                step_num += 1
                number_text = str(step_num)
            else:
                if depth > 0:
                    color_key = "inside"
                    indent_prefix = "  " * depth + "↳ "
                step_num += 1
                number_text = str(step_num)

            if command == "REPEAT":
                depth += 1

            # columna #
            item = self.table.item(row, 0)
            if item is None:
                item = self._center_item(number_text)
                self.table.setItem(row, 0, item)
            else:
                item.setText(number_text)

            # indentación visual (prefijo en combo text o notes)
            combo_text = combo.currentText() if combo else ""
            display_hint = indent_prefix + combo_text if indent_prefix else combo_text
            # No cambiamos el currentText del combo (romperia la lista); solo pintamos fondo.
            _ = display_hint  # placeholder — la indentación se transmite via color

            color = ROW_COLORS[color_key]
            for col in range(self.table.columnCount()):
                it = self.table.item(row, col)
                if it is not None:
                    it.setBackground(color)
                w = self.table.cellWidget(row, col)
                if w is not None:
                    pal = w.palette()
                    pal.setColor(QPalette.Window, color)
                    w.setAutoFillBackground(True)
                    w.setPalette(pal)

    def _refresh_preview(self) -> None:
        errors = self._collect_errors()
        self.errors_view.setPlainText("\n".join(errors) if errors else "Sin errores.")
        if errors:
            self.preview.setPlainText("# TPS no disponible — hay errores de validación.\n")
            self.status_label.setText(f"{len(errors)} error(es)")
            self.status_label.setStyleSheet("color:#991b1b; padding-left:12px;")
            return
        try:
            steprows = self.doc.to_steprows()
            if not steprows:
                self.preview.setPlainText("# (procedimiento vacío)")
            else:
                tps_text = tps_generator.generate_from_steprows(
                    steprows, self.dictionary,
                    source_excel_name=f"{self.doc.test_id}.hilproc.json",
                    dictionary_name=self.dictionary_path.name,
                )
                self.preview.setPlainText(tps_text)
            self.status_label.setText(f"{len(steprows)} paso(s) ejecutables · OK")
            self.status_label.setStyleSheet("color:#166534; padding-left:12px;")
        except Exception as exc:  # noqa: BLE001
            self.preview.setPlainText(f"# Error al generar preview: {exc}")

    def _collect_errors(self) -> list[str]:
        try:
            steprows = self.doc.to_steprows()
        except Exception as exc:  # noqa: BLE001
            return [str(exc)]
        return tps_generator.validate_steps(steprows, self.dictionary)

    def _center_item(self, text: str) -> QTableWidgetItem:
        it = QTableWidgetItem(text)
        it.setTextAlignment(Qt.AlignCenter)
        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
        return it
