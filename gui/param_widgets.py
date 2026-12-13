"""Factory de widgets de parámetros tipados desde el diccionario.

A partir de una definición `{"name": "voltage", "type": "float", "min": 0,
"max": 30, "unit": "V"}` devuelve un `ParamWidget` que:

  * Expone un valor del tipo correcto (float/int/bool/str) vía `value()`.
  * Impone los límites a nivel de widget (no se puede ingresar fuera de rango).
  * Dispara `changed` cuando el usuario edita.
"""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QWidget,
)


class ParamWidget(QWidget):
    """Base común: label `name=` + widget de entrada."""

    changed = Signal()

    def __init__(self, param_def: dict[str, Any], parent: QWidget | None = None):
        super().__init__(parent)
        self.param_def = param_def
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(2)

        label_text = f"{param_def['name']}"
        unit = param_def.get("unit")
        if unit:
            label_text += f" [{unit}]"
        label_text += "="
        layout.addWidget(QLabel(label_text))

        self._input = self._make_input(param_def)
        layout.addWidget(self._input)

    def _make_input(self, p: dict[str, Any]) -> QWidget:
        raise NotImplementedError

    def value(self) -> Any:
        raise NotImplementedError

    def set_value(self, v: Any) -> None:
        raise NotImplementedError


class FloatParamWidget(ParamWidget):
    def _make_input(self, p):
        box = QDoubleSpinBox()
        box.setDecimals(3)
        box.setRange(p.get("min", -1e9), p.get("max", 1e9))
        box.setSingleStep(0.1)
        box.setMaximumWidth(120)
        box.valueChanged.connect(lambda _=None: self.changed.emit())
        return box

    def value(self):
        return float(self._input.value())

    def set_value(self, v):
        try:
            self._input.setValue(float(v))
        except (TypeError, ValueError):
            pass


class IntParamWidget(ParamWidget):
    def _make_input(self, p):
        box = QSpinBox()
        box.setRange(int(p.get("min", -2**31)), int(p.get("max", 2**31 - 1)))
        box.setMaximumWidth(100)
        box.valueChanged.connect(lambda _=None: self.changed.emit())
        return box

    def value(self):
        return int(self._input.value())

    def set_value(self, v):
        try:
            self._input.setValue(int(v))
        except (TypeError, ValueError):
            pass


class BoolParamWidget(ParamWidget):
    def _make_input(self, p):
        box = QCheckBox()
        box.toggled.connect(lambda _=None: self.changed.emit())
        return box

    def value(self):
        return bool(self._input.isChecked())

    def set_value(self, v):
        self._input.setChecked(bool(v))


class StrParamWidget(ParamWidget):
    def _make_input(self, p):
        box = QLineEdit()
        box.setMaximumWidth(160)
        box.textEdited.connect(lambda _=None: self.changed.emit())
        return box

    def value(self):
        return self._input.text()

    def set_value(self, v):
        self._input.setText(str(v) if v is not None else "")


def make_param_widget(param_def: dict[str, Any]) -> ParamWidget:
    t = param_def.get("type", "str")
    if t == "float":
        return FloatParamWidget(param_def)
    if t == "int":
        return IntParamWidget(param_def)
    if t == "bool":
        return BoolParamWidget(param_def)
    return StrParamWidget(param_def)
