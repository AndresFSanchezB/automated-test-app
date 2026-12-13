"""Lectura y escritura de procedimientos en el formato Excel histórico."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

from .model import ProcedureDoc

HEADERS = ["TEST_ID", "STEP", "COMMAND", "PARAMETERS", "REQUIREMENT", "NOTES"]


def write_excel(doc: ProcedureDoc, path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Procedure"

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="2F4F6F")
    for col, name in enumerate(HEADERS, start=1):
        cell = ws.cell(row=1, column=col, value=name)
        cell.font = header_font
        cell.fill = header_fill

    for row_idx, row in enumerate(doc.to_excel_rows(), start=2):
        for col_idx, value in enumerate(row, start=1):
            ws.cell(row=row_idx, column=col_idx, value=value)

    widths = {"A": 12, "B": 6, "C": 20, "D": 54, "E": 14, "F": 32}
    for col, width in widths.items():
        ws.column_dimensions[col].width = width

    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def read_excel(path: Path) -> ProcedureDoc:
    wb = load_workbook(filename=path, data_only=True)
    ws = wb.active
    rows: list[list[Any]] = []
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        if i == 0:
            if [str(h).strip() if h else "" for h in row[:len(HEADERS)]] != HEADERS:
                raise ValueError(f"Encabezados inesperados: {row}")
            continue
        rows.append(list(row))
    return ProcedureDoc.from_excel_rows(rows)
