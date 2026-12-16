# HIL Framework

[![Tests](https://github.com/AndresFSanchezB/automated-test-app/actions/workflows/tests.yml/badge.svg)](https://github.com/AndresFSanchezB/automated-test-app/actions/workflows/tests.yml)

*Read this in [Spanish](README.es.md).*

A Hardware-in-the-Loop (HIL) test framework in Python, inspired by the HIL verification workflows used in the aerospace industry:

**Excel / GUI editor → command dictionary → generator → `.tps` (plain text with inline code) → runner → report**

An engineer writes a test procedure from **already characterized commands** instead of ad-hoc code in every test, and every run leaves full traceability: procedure → versioned `.tps` → report listing the requirements covered.

Highlights:

- **30 commands** declared in one JSON dictionary (instrument control, waits, loops and verifications). The GUI builds its typed, range-checked parameter widgets from it.
- **Two hardware backends.** Everything runs against simulated instruments (power supply, ECG generator, DUT) by default; with `HIL_BACKEND=arduino` the same procedures drive a real **Arduino UNO R4 WiFi** over USB serial.
- **A real DUT with its own behavior.** `arduino/PID_DUT` runs a PID controller around a simulated thermal plant and pushes events (`SETTLED`, `OVERSHOOT`, `FAULT`) that the tests wait for and check from the outside.
- **Regression safety net:** an end-to-end golden test plus 45 unit tests, run by GitHub Actions on every push.

---

## 1. Requirements

- Python 3.11 or newer
- Windows, Linux or macOS

```bash
pip install -r requirements.txt
```

This installs `openpyxl` (Excel I/O), `PySide6` and `pyqtgraph` (GUI and live plots) and `pyserial` (only needed for the Arduino backend).

---

## 2. Project layout

```
├─ command_library/   Simulated instruments (PSU, ECG generator, DUT), Arduino driver, ExecutionContext
├─ dictionary/        commands.json: metadata and code template for each command
├─ procedure/         Canonical procedure model (ProcedureDoc) + JSON and Excel I/O
├─ generator/         Excel/JSON → validation → .tps
├─ executor/          .tps parser and runner + HTML report
├─ gui/               PySide6 app with Editor and Runner tabs
├─ arduino/           DUT firmware for the Arduino UNO R4 WiFi (HIL_DUT, PID_DUT)
├─ samples/           Script that builds the sample Excel procedure
├─ tests/             Golden end-to-end test, unit tests and fixtures
├─ excel/             .xlsx procedures (optional input)
├─ procedures/        .hilproc.json procedures (the editor's native format)
├─ generated/         Generated .tps files
├─ reports/           JSON and HTML run reports
└─ requirements.txt
```

---

## 3. Quick start with the GUI (recommended)

```bash
python -m gui.main
```

The window has two tabs.

### Editor tab

Builds a procedure visually.

1. `+ Fila` adds a step.
2. The **Comando** column offers a dropdown filled from `dictionary/commands.json`.
3. The **Parámetros** column shows typed widgets (a spin box with limits for numbers, a checkbox for booleans, a line edit for strings), so out-of-range values cannot be entered.
4. Select several rows and press `Envolver en REPEAT` to wrap them in a block that runs N times.
5. `+ Comentario` adds non-executable rows to organize the procedure.
6. The right panel shows **the `.tps` that would be generated, live**, and the **validation errors**.
7. `Guardar JSON…` saves the native `.hilproc.json` format (easy to version in git).
8. `Exportar Excel…` produces an `.xlsx` compatible with the Excel flow.
9. `Generar TPS →` validates, writes the `.tps` and **switches to the Runner tab** with the file loaded.

### Runner tab

Runs a `.tps` and shows the results live.

1. `Abrir TPS…` loads a file (or it arrives from the Editor).
2. `Ejecutar` runs it in a separate thread. Each step changes color:
   - **Light blue** = RUNNING
   - **Green** = PASS
   - **Red** = FAIL
   - **Yellow** = ERROR
3. The tabs on the right fill in **Log**, **Mediciones** (measurements), **Verificaciones** (checks) and **Logs de instrumentos** (instrument logs) as the run progresses.
4. `Exportar HTML…` / `Exportar JSON…` save the report.

*The user interface is in Spanish.*

---

## 4. Command line (no GUI)

Useful for continuous integration and automation.

```bash
# 1. Build the sample Excel procedure
python samples/build_sample_excel.py

# 2. Generate the .tps from the Excel file (or --json for a .hilproc.json) and the dictionary
python -m generator.tps_generator \
    --excel excel/ECG_001.xlsx \
    --dictionary dictionary/commands.json \
    --output generated/ECG_001.tps

# 3. Run the .tps (writes JSON and HTML reports)
python -m executor.tps_runner \
    --tps generated/ECG_001.tps \
    --report reports/ECG_001_report.json \
    --html reports/ECG_001_report.html
```

The runner exits with code `0` when the test **PASSES** and `1` on **FAIL** or **ERROR**, so it drops straight into a CI pipeline.

---

## 5. Running against real hardware (Arduino UNO R4 WiFi)

1. Flash `arduino/PID_DUT/PID_DUT.ino` to the board (Arduino IDE or `arduino-cli`; the CLI binary is not included in the repository).
2. Select the backend and the serial port:

   ```bash
   # Windows (PowerShell)
   $env:HIL_BACKEND = "arduino"; $env:HIL_SERIAL_PORT = "COM3"
   # Linux / macOS
   export HIL_BACKEND=arduino HIL_SERIAL_PORT=/dev/ttyACM0
   ```

3. Generate and run a hardware procedure, for example `procedures/PID_HIL_001.hilproc.json`: handshake, convergence to the setpoint, the pushed `SETTLED` event, an ambient-temperature disturbance, recovery and `STOP → IDLE`.

The protocol is ASCII over USB serial at 115200 baud: the DUT answers `OK`, `OK: <data>` or `ERR: <reason>`, and pushes `EVENT:<kind>[:<data>]` lines on its own. A background reader thread in `command_library/arduino_dut.py` routes replies to a queue and timestamps events so tests can wait for them. `arduino/HIL_DUT` is a simpler firmware that exposes GPIO, ADC, PWM and the internal temperature sensor as commands.

---

## 6. The `.tps` format

Plain text (it opens in Notepad) with its own DSL: metadata in a header, steps as `STEP N: … END_STEP`, and each step carrying its code already expanded with the parameters substituted. `REPEAT` blocks use `CONTROL: BEGIN_REPEAT` / `END_REPEAT`.

See `tests/golden/expected.tps` for a canonical example.

---

## 7. Adding a command

1. **Declare it in `dictionary/commands.json`:**

   ```json
   "SET_CURRENT_LIMIT": {
     "description": "Sets the PSU current limit.",
     "parameters": [
       {"name": "amps", "type": "float", "required": true, "unit": "A", "min": 0.0, "max": 5.0}
     ],
     "template": "ctx.psu.set_current_limit(${amps})",
     "version": "1.0"
   }
   ```

2. **Implement the method** in `command_library/simulated.py` (or in the real driver):

   ```python
   def set_current_limit(self, amps: float) -> None:
       if not 0.0 <= amps <= 5.0:
           raise ValueError(...)
       self.current_limit = amps
       self.log.append(f"PSU current limit = {amps} A")
   ```

The editor picks the command up automatically (a dropdown entry plus a typed widget for `amps` limited to 0–5 A). The GUI and the runner need no changes.

---

## 8. Tests

### Golden test

Runs the whole pipeline end to end and reproducibly (fixed seed for the DUT's random noise), in four phases:

1. **JSON parsing:** loads `tests/golden/input.hilproc.json` and checks the step count and types.
2. **.tps generation:** validates against the dictionary and compares the normalized `.tps` (no timestamps or absolute paths) with `tests/golden/expected.tps`.
3. **Reproducible run:** runs the `.tps` with the real runner and compares a summary of the report (status, steps, measurements, rounded values, checks) with `tests/golden/expected_summary.json`.
4. **HTML report:** renders the report and checks that its key sections are present.

```bash
python tests/golden_test.py            # verify (should always pass)
python tests/golden_test.py --update   # refresh the fixtures after an intentional change
```

Never run `--update` without reviewing the diff in git: that review is how a human approves the change.

### Unit tests

```bash
pip install pytest
python -m pytest
```

45 tests cover parameter parsing, generator validation (including code injection through string parameters), the runner and the simulated instruments. Nine of them document known bugs and are marked `xfail(strict=True)`: they show up as expected failures, and once a bug is fixed its test passes and pytest asks for the marker to be removed. See [Known issues](#10-known-issues-and-limitations).

GitHub Actions runs the golden test and the unit tests on Python 3.11 and 3.13 on every push.

### GUI smoke tests (headless)

```bash
python gui/_smoke_test.py
python -X utf8 gui/_editor_smoke_test.py
```

---

## 9. Adding a hardware backend

The `.tps` files and the dictionary **do not depend** on the drivers. To support other instruments (PyVISA/SCPI, GPIB, Ethernet):

1. Write a driver with the same **interface** (same methods and signatures) as the simulated classes.
2. Attach it in `ExecutionContext`, selected through an environment variable, as the Arduino backend does.

Existing `.tps` files and procedures keep working.

---

## 10. Known issues and limitations

Known bugs, each one pinned by an `xfail` test in `tests/test_framework.py`:

- Duplicate parameter keys are silently overwritten (the last one wins).
- Rows with different `TEST_ID`s are not rejected with a clear error.
- An empty `STEP` is silently converted to `-1`, and two rows with the same `STEP` number are accepted.
- `REPEAT` pairing is validated in row order, but the `.tps` is sorted by `STEP`, so out-of-order rows can produce an invalid file.
- Line breaks in `NOTES`/`REQUIREMENT` are written to the `.tps` as-is and can inject lines.
- A failing step aborts the run and `POWER_OFF` never runs: there is no guaranteed teardown yet.
- `POWER_ON` does not power the simulated DUT; `DUT_POWER_FLAG` is still needed.
- The `.tps` has no checksum, so manual edits are not detected.

Limitations of v1:

- `REPEAT` cannot be nested; the generator rejects it.
- One `TEST_ID` per `.tps` file.
- No `IF` or `REPEAT_UNTIL` yet.
- Fixed fail-fast policy: the runner stops at the first FAIL or ERROR.
- Real hardware support is limited to the Arduino backend; there is no SCPI/PyVISA driver yet.
