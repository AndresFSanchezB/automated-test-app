"""Modelo canónico de un procedimiento HIL.

Un procedimiento es independiente del medio en que se guarda:
- Formato nativo: `.hilproc.json` — versionable en git, 100% canónico.
- Exportable a `.xlsx` para seguir compatible con el flujo histórico.
- Traducible a `StepRow` del generador para producir el `.tps`.

Soporta un tipo adicional de "step": comentarios/separadores no ejecutables,
útiles para dividir visualmente un procedimiento largo.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

FORMAT_VERSION = "1.0"


class StepKind(str, Enum):
    ACTION = "action"      # cualquier comando del diccionario (incluye REPEAT/END_REPEAT)
    COMMENT = "comment"    # fila no ejecutable


@dataclass
class ProcedureStep:
    kind: StepKind = StepKind.ACTION
    command: str = ""
    parameters: dict[str, Any] = field(default_factory=dict)
    requirement: str = ""
    notes: str = ""
    comment_text: str = ""     # solo si kind == COMMENT

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["kind"] = self.kind.value
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ProcedureStep:
        return cls(
            kind=StepKind(d.get("kind", StepKind.ACTION.value)),
            command=d.get("command", ""),
            parameters=dict(d.get("parameters", {})),
            requirement=d.get("requirement", ""),
            notes=d.get("notes", ""),
            comment_text=d.get("comment_text", ""),
        )


@dataclass
class ProcedureDoc:
    test_id: str = "NEW_TEST"
    description: str = ""
    steps: list[ProcedureStep] = field(default_factory=list)

    # ---------------------------------------------------- JSON nativo
    def to_json(self) -> str:
        return json.dumps({
            "format": "hilproc",
            "format_version": FORMAT_VERSION,
            "test_id": self.test_id,
            "description": self.description,
            "steps": [s.to_dict() for s in self.steps],
        }, indent=2, ensure_ascii=False)

    def save_json(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.to_json(), encoding="utf-8")

    @classmethod
    def from_json(cls, text: str) -> ProcedureDoc:
        data = json.loads(text)
        if data.get("format") != "hilproc":
            raise ValueError("Archivo no es un procedimiento hilproc")
        return cls(
            test_id=data.get("test_id", "NEW_TEST"),
            description=data.get("description", ""),
            steps=[ProcedureStep.from_dict(s) for s in data.get("steps", [])],
        )

    @classmethod
    def load_json(cls, path: Path) -> ProcedureDoc:
        return cls.from_json(path.read_text(encoding="utf-8"))

    # ---------------------------------------------------- Generator bridge
    def to_steprows(self) -> list:
        """Convierte el procedimiento en StepRow listos para el generador.

        Las filas-comentario se descartan (no son ejecutables).
        """
        from generator.tps_generator import StepRow

        rows = []
        step_counter = 0
        for idx, s in enumerate(self.steps, start=2):
            if s.kind == StepKind.COMMENT:
                continue
            step_counter += 1
            rows.append(StepRow(
                test_id=self.test_id,
                step=step_counter,
                command=s.command,
                parameters=dict(s.parameters),
                requirement=s.requirement,
                notes=s.notes,
                row_number=idx,
            ))
        return rows

    # ---------------------------------------------------- Excel bridge
    def to_excel_rows(self) -> list[list[Any]]:
        """Genera filas listas para escribir en la plantilla estándar.

        Filas-comentario se escriben con comando = `# COMMENT` y texto en Notes
        para que el generador las ignore (son un no-op si se lee de Excel).
        """
        rows: list[list[Any]] = []
        step_counter = 0
        for s in self.steps:
            if s.kind == StepKind.COMMENT:
                # No se genera STEP ejecutable; se conserva como fila visual.
                rows.append([
                    self.test_id, "", "# COMMENT", "",
                    "", s.comment_text,
                ])
                continue
            step_counter += 1
            params_text = ", ".join(f"{k}={_fmt_param_for_excel(v)}"
                                    for k, v in s.parameters.items())
            rows.append([
                self.test_id, step_counter, s.command, params_text,
                s.requirement, s.notes,
            ])
        return rows

    @classmethod
    def from_excel_rows(cls, rows: list[list[Any]]) -> ProcedureDoc:
        """Lee filas ya normalizadas (sin la cabecera) y arma el procedimiento."""
        from generator.tps_generator import (
            parse_parameters,  # evita ciclo a nivel módulo
        )

        test_ids = {str(r[0]).strip() for r in rows if r and r[0]}
        test_id = next(iter(test_ids)) if len(test_ids) == 1 else "IMPORTED"

        doc = cls(test_id=test_id)
        for i, row in enumerate(rows, start=2):
            if not row or all(cell is None or cell == "" for cell in row):
                continue
            command = str(row[2]).strip() if row[2] is not None else ""
            notes = str(row[5]).strip() if len(row) > 5 and row[5] is not None else ""

            if command == "# COMMENT":
                doc.steps.append(ProcedureStep(
                    kind=StepKind.COMMENT,
                    comment_text=notes,
                ))
                continue

            params = parse_parameters(row[3], i) if row[3] is not None else {}
            requirement = str(row[4]).strip() if row[4] is not None else ""
            doc.steps.append(ProcedureStep(
                kind=StepKind.ACTION,
                command=command,
                parameters=params,
                requirement=requirement,
                notes=notes,
            ))
        return doc


def _fmt_param_for_excel(v: Any) -> str:
    if isinstance(v, bool):
        return "True" if v else "False"
    return str(v)
