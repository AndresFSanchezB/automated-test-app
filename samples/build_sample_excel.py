"""Construye un Excel de ejemplo (ECG_001.xlsx) para alimentar el generador TPS.

Columnas obligatorias:
  TEST_ID | STEP | COMMAND | PARAMETERS | REQUIREMENT | NOTES

- PARAMETERS usa sintaxis `key=value, key2=value2`. Valores numéricos se parsean
  automáticamente; strings pueden ir entre comillas o sin ellas.
- Celdas vacías en PARAMETERS se permiten solo si el comando no exige argumentos.

Ejecutar desde la raíz del framework:
    python samples/build_sample_excel.py
"""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

HEADERS = ["TEST_ID", "STEP", "COMMAND", "PARAMETERS", "REQUIREMENT", "NOTES"]

ROWS = [
    ["ECG_001", 1,  "POWER_ON",         "voltage=5.0",                          "REQ-025", "Energizar DUT"],
    ["ECG_001", 2,  "DUT_POWER_FLAG",   "powered=True",                         "REQ-025", "Marca DUT alimentado"],
    ["ECG_001", 3,  "SET_ECG",          "bpm=75",                               "REQ-101", "Ritmo nominal"],
    ["ECG_001", 4,  "ECG_START",        "",                                     "REQ-101", ""],
    ["ECG_001", 5,  "START_ACQUISITION","",                                     "REQ-102", ""],
    ["ECG_001", 6,  "WAIT",             "seconds=0.2",                          "REQ-102", "Estabilización"],
    ["ECG_001", 7,  "READ_BPM",         "store_as=bpm_nominal",                 "REQ-103", ""],
    ["ECG_001", 8,  "VERIFY_RANGE",     "value_name=bpm_nominal, expected=75, tolerance=5", "REQ-103", "Tolerancia ±5 BPM"],
    ["ECG_001", 9,  "REPEAT",           "count=3",                              "REQ-105", "Lecturas repetidas"],
    ["ECG_001", 10, "WAIT",             "seconds=0.1",                          "REQ-105", ""],
    ["ECG_001", 11, "READ_BPM",         "store_as=bpm_sample",                  "REQ-105", "Sobrescribe en cada iter"],
    ["ECG_001", 12, "VERIFY_RANGE",     "value_name=bpm_sample, expected=75, tolerance=5",  "REQ-105", ""],
    ["ECG_001", 13, "END_REPEAT",       "",                                     "REQ-105", ""],
    ["ECG_001", 14, "SET_ECG",          "bpm=120",                              "REQ-104", "Taquicardia"],
    ["ECG_001", 15, "WAIT",             "seconds=0.2",                          "REQ-104", ""],
    ["ECG_001", 16, "READ_BPM",         "store_as=bpm_tachy",                   "REQ-104", ""],
    ["ECG_001", 17, "VERIFY_RANGE",     "value_name=bpm_tachy, expected=120, tolerance=5",  "REQ-104", ""],
    ["ECG_001", 18, "ECG_STOP",         "",                                     "REQ-025", ""],
    ["ECG_001", 19, "POWER_OFF",        "",                                     "REQ-025", "Fin de prueba"],
]


def build(out_path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Procedure"

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="2F4F6F")
    for col, name in enumerate(HEADERS, start=1):
        cell = ws.cell(row=1, column=col, value=name)
        cell.font = header_font
        cell.fill = header_fill

    for row_idx, row in enumerate(ROWS, start=2):
        for col_idx, value in enumerate(row, start=1):
            ws.cell(row=row_idx, column=col_idx, value=value)

    widths = {"A": 12, "B": 6, "C": 20, "D": 54, "E": 14, "F": 32}
    for col, width in widths.items():
        ws.column_dimensions[col].width = width

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    print(f"[ok] Excel escrito en {out_path}")


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    build(root / "excel" / "ECG_001.xlsx")
