from __future__ import annotations

import sys
from pathlib import Path

import pytest
from openpyxl import Workbook

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

HEADERS = ["TEST_ID", "STEP", "COMMAND", "PARAMETERS", "REQUIREMENT", "NOTES"]
DICT_PATH = ROOT / "dictionary" / "commands.json"


@pytest.fixture
def dict_path() -> Path:
    return DICT_PATH


@pytest.fixture
def make_excel(tmp_path):
    """Crea un Excel con las filas dadas y devuelve su ruta."""
    def _make(rows, headers=HEADERS, name="t.xlsx"):
        wb = Workbook()
        ws = wb.active
        ws.append(headers)
        for r in rows:
            ws.append(r)
        p = tmp_path / name
        wb.save(p)
        return p
    return _make


NOMINAL = [
    ["T1", 1, "POWER_ON", "voltage=5.0", "REQ-1", ""],
    ["T1", 2, "DUT_POWER_FLAG", "powered=True", "REQ-1", ""],
    ["T1", 3, "SET_ECG", "bpm=75", "REQ-2", ""],
    ["T1", 4, "ECG_START", "", "REQ-2", ""],
    ["T1", 5, "START_ACQUISITION", "", "REQ-2", ""],
    ["T1", 6, "READ_BPM", "store_as=bpm", "REQ-3", ""],
    ["T1", 7, "VERIFY_RANGE", "value_name=bpm, expected=75, tolerance=10", "REQ-3", ""],
    ["T1", 8, "POWER_OFF", "", "REQ-1", ""],
]
