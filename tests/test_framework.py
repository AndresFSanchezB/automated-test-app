"""Suite de pruebas del framework HIL: generador, parser/runner y simulados."""
from __future__ import annotations

import json
import random

import pytest
from conftest import NOMINAL, ROOT

from command_library.simulated import (
    SimulatedDUT,
    SimulatedECGGenerator,
    SimulatedPSU,
    sleep_seconds,
)
from executor import tps_runner as runner
from generator import tps_generator as gen
from generator.tps_generator import ValidationError, parse_parameters


def _generate(make_excel, dict_path, tmp_path, rows):
    out = tmp_path / "out.tps"
    gen.generate(make_excel(rows), dict_path, out)
    return out


def _gen_errors(make_excel, dict_path, tmp_path, rows, capsys):
    with pytest.raises(SystemExit) as exc:
        _generate(make_excel, dict_path, tmp_path, rows)
    assert exc.value.code == 2
    return capsys.readouterr().err


# ---------------------------------------------------------------- parámetros
class TestParseParameters:
    def test_empty(self):
        assert parse_parameters(None, 2) == {}
        assert parse_parameters("   ", 2) == {}

    def test_coercion(self):
        p = parse_parameters("a=1, b=2.5, c=True, d=false, e=null, f=hola", 2)
        assert p == {"a": 1, "b": 2.5, "c": True, "d": False, "e": None, "f": "hola"}
        assert isinstance(p["a"], int)

    def test_quoted_comma(self):
        assert parse_parameters('msg="a, b", n=3', 2) == {"msg": "a, b", "n": 3}

    def test_scientific(self):
        assert parse_parameters("x=1e3", 2) == {"x": 1000.0}

    def test_missing_equals(self):
        with pytest.raises(ValidationError, match="key=value"):
            parse_parameters("voltage 5", 7)

    @pytest.mark.xfail(strict=True, reason="Known bug: duplicate parameter keys are silently overwritten (the last one wins)")
    def test_duplicate_key_is_rejected(self):
        # BUG: claves duplicadas se sobrescriben en silencio (gana la última).
        with pytest.raises(ValidationError):
            parse_parameters("voltage=5, voltage=50", 2)


# ---------------------------------------------------------------- validación
class TestGeneratorValidation:
    def test_nominal_generates(self, make_excel, dict_path, tmp_path):
        out = _generate(make_excel, dict_path, tmp_path, NOMINAL)
        text = out.read_text(encoding="utf-8")
        assert "TEST_ID: T1" in text
        assert "STEP_COUNT: 8" in text
        assert "REQUIREMENTS: REQ-1, REQ-2, REQ-3" in text
        assert text.count("END_STEP") == 8

    def test_bad_headers(self, make_excel, dict_path, tmp_path):
        p = make_excel(NOMINAL, headers=["ID", "STEP", "CMD", "P", "R", "N"])
        with pytest.raises(ValidationError, match="Encabezados"):
            gen.generate(p, dict_path, tmp_path / "x.tps")

    @pytest.mark.parametrize("row,msg", [
        (["T1", 1, "FOO", "", "", ""], "comando desconocido 'FOO'"),
        (["T1", 1, "POWER_ON", "", "", ""], "falta parámetro requerido 'voltage'"),
        (["T1", 1, "POWER_ON", "voltage=5, amps=2", "", ""], "parámetro desconocido 'amps'"),
        (["T1", 1, "POWER_ON", "voltage=31", "", ""], "> max=30.0"),
        (["T1", 1, "POWER_ON", "voltage=-1", "", ""], "< min=0.0"),
        (["T1", 1, "POWER_ON", "voltage=cinco", "", ""], "no es float"),
        (["T1", 1, "DUT_POWER_FLAG", "powered=1", "", ""], "no es bool"),
        (["T1", 1, "REPEAT", "count=2.5", "", ""], "no es int"),
        (["T1", "x", "POWER_OFF", "", "", ""], "no es entero"),
        (["", 1, "POWER_OFF", "", "", ""], "TEST_ID vacío"),
        (["T1", 1, "", "", "", ""], "COMMAND vacío"),
    ])
    def test_rejections(self, make_excel, dict_path, tmp_path, capsys, row, msg):
        err = _gen_errors(make_excel, dict_path, tmp_path, [row], capsys)
        assert msg in err

    def test_errors_are_accumulated(self, make_excel, dict_path, tmp_path, capsys):
        rows = [["T1", 1, "FOO", "", "", ""], ["T1", 2, "POWER_ON", "voltage=99", "", ""]]
        err = _gen_errors(make_excel, dict_path, tmp_path, rows, capsys)
        assert "FOO" in err and "max" in err

    @pytest.mark.parametrize("cmds,msg", [
        (["REPEAT", "REPEAT", "END_REPEAT", "END_REPEAT"], "anidado"),
        (["END_REPEAT"], "sin REPEAT previo"),
        (["REPEAT"], "sin END_REPEAT"),
    ])
    def test_repeat_pairing(self, make_excel, dict_path, tmp_path, capsys, cmds, msg):
        rows = [["T1", i, c, "count=2" if c == "REPEAT" else "", "", ""]
                for i, c in enumerate(cmds, 1)]
        assert msg in _gen_errors(make_excel, dict_path, tmp_path, rows, capsys)

    @pytest.mark.xfail(strict=True, reason="Known bug: rows with different TEST_IDs are not rejected with a clear error")
    def test_multiple_test_ids(self, make_excel, dict_path, tmp_path, capsys):
        rows = [["T1", 1, "POWER_OFF", "", "", ""], ["T2", 2, "POWER_OFF", "", "", ""]]
        assert "Un único TEST_ID" in _gen_errors(make_excel, dict_path, tmp_path, rows, capsys)

    def test_empty_excel(self, make_excel, dict_path, tmp_path, capsys):
        assert "no contiene pasos" in _gen_errors(make_excel, dict_path, tmp_path, [], capsys)

    def test_code_injection_via_str_param_is_neutralized(self, make_excel, dict_path, tmp_path):
        rows = [["T1", 1, "READ_BPM", "store_as=x]; import os; os.system('echo pwn'); y=[0", "", ""]]
        text = _generate(make_excel, dict_path, tmp_path, rows).read_text(encoding="utf-8")
        assert """ctx.values["x]; import os""" in text  # queda como literal str, no código
        report = runner.run(runner.parse_tps(_generate(make_excel, dict_path, tmp_path, rows)))
        assert report["steps"][0]["status"] == "ERROR"  # falla por DUT, no ejecuta os.system

    # ---- casos que (según el diseño del contexto) deberían rechazarse
    @pytest.mark.xfail(strict=True, reason="Known bug: an empty STEP is silently converted to -1")
    def test_empty_step_is_rejected(self, make_excel, dict_path, tmp_path, capsys):
        # BUG: STEP vacío se convierte en -1 en silencio.
        rows = [["T1", None, "POWER_OFF", "", "", ""]]
        _gen_errors(make_excel, dict_path, tmp_path, rows, capsys)

    @pytest.mark.xfail(strict=True, reason="Known bug: two rows with the same STEP number are accepted")
    def test_duplicate_step_numbers_rejected(self, make_excel, dict_path, tmp_path, capsys):
        # BUG: dos filas con STEP 1 se aceptan.
        rows = [["T1", 1, "POWER_OFF", "", "", ""], ["T1", 1, "POWER_OFF", "", "", ""]]
        _gen_errors(make_excel, dict_path, tmp_path, rows, capsys)

    @pytest.mark.xfail(strict=True, reason="Known bug: REPEAT pairing is validated in row order, but the .tps is sorted by STEP")
    def test_out_of_order_rows_keep_repeat_valid(self, make_excel, dict_path, tmp_path, capsys):
        # BUG: el emparejamiento REPEAT se valida en orden de filas, pero el TPS se
        # ordena por STEP. Aquí las filas pasan la validación pero, tras ordenar,
        # END_REPEAT queda antes que REPEAT -> TPS inválido.
        rows = [
            ["T1", 3, "REPEAT", "count=2", "", ""],
            ["T1", 4, "POWER_OFF", "", "", ""],
            ["T1", 1, "END_REPEAT", "", "", ""],
        ]
        try:
            out = _generate(make_excel, dict_path, tmp_path, rows)
        except SystemExit:
            return  # rechazado: comportamiento correcto
        runner.run(runner.parse_tps(out))  # si se generó, debe poder ejecutarse

    @pytest.mark.xfail(strict=True, reason="Known bug: line breaks in NOTES/REQUIREMENT are written to the .tps as-is and can inject lines")
    def test_multiline_notes_do_not_corrupt_tps(self, make_excel, dict_path, tmp_path):
        # BUG: saltos de línea en NOTES/REQUIREMENT se escriben tal cual en el .tps
        # y permiten inyectar líneas (p.ej. un bloque CODE propio).
        rows = [["T1", 1, "POWER_OFF", "", "REQ-1",
                 "nota\n  CODE:\n    ctx.values['inyectado'] = 1\n  END_STEP"]]
        out = _generate(make_excel, dict_path, tmp_path, rows)
        report = runner.run(runner.parse_tps(out))
        assert "inyectado" not in report["measurements"]
        assert report["status"] == "PASS"


# ---------------------------------------------------------------- runner
class TestRunner:
    def test_sample_end_to_end(self, dict_path, tmp_path):
        out = tmp_path / "ecg.tps"
        gen.generate(ROOT / "excel" / "ECG_001.xlsx", dict_path, out)
        random.seed(1)
        report = runner.run(runner.parse_tps(out))
        assert report["status"] == "PASS"
        assert len(report["steps"]) == 23            # 19 - 2 control + 2*3 extra
        assert len(report["verifications"]) == 5
        iters = [s["iteration"] for s in report["steps"] if s["block_step"] == 9]
        assert iters == [1, 1, 1, 2, 2, 2, 3, 3, 3]
        json.dumps(report, default=str)

    def test_callbacks(self, make_excel, dict_path, tmp_path):
        out = _generate(make_excel, dict_path, tmp_path, NOMINAL)
        events = []
        cb = runner.RunnerCallbacks(on_step_start=lambda e: events.append(("s", e["step"])),
                                    on_step_end=lambda e: events.append(("e", e["status"])))
        runner.run(runner.parse_tps(out), cb)
        assert events[0] == ("s", 1) and len(events) == 16

    def test_verify_fail_aborts(self, make_excel, dict_path, tmp_path):
        rows = [r[:] for r in NOMINAL]
        rows[6][3] = "value_name=bpm, expected=200, tolerance=1"
        report = runner.run(runner.parse_tps(_generate(make_excel, dict_path, tmp_path, rows)))
        assert report["status"] == "FAIL"
        assert report["steps"][-1]["command"] == "VERIFY_RANGE"
        assert report["verifications"][0]["pass"] is False

    @pytest.mark.xfail(strict=True, reason="Known bug: a failing step aborts the run and POWER_OFF never runs (no guaranteed teardown)")
    def test_power_off_runs_after_failure(self, make_excel, dict_path, tmp_path):
        # BUG / seguridad HIL: al fallar un paso se aborta y POWER_OFF nunca corre,
        # dejando la PSU encendida. Debería existir un teardown garantizado.
        rows = [r[:] for r in NOMINAL]
        rows[6][3] = "value_name=bpm, expected=200, tolerance=1"
        parsed = runner.parse_tps(_generate(make_excel, dict_path, tmp_path, rows))
        report = runner.run(parsed)
        assert report["instrument_logs"]["psu"][-1] == "PSU OFF"

    def test_runtime_error_is_error_status(self, make_excel, dict_path, tmp_path):
        rows = [["T1", 1, "START_ACQUISITION", "", "", ""]]  # DUT sin energía
        report = runner.run(runner.parse_tps(_generate(make_excel, dict_path, tmp_path, rows)))
        assert report["status"] == "ERROR"
        assert "DUT not powered" in report["steps"][0]["error"]

    def test_verify_missing_value_is_error(self, make_excel, dict_path, tmp_path):
        rows = [["T1", 1, "VERIFY_RANGE", "value_name=nada, expected=1, tolerance=1", "", ""]]
        report = runner.run(runner.parse_tps(_generate(make_excel, dict_path, tmp_path, rows)))
        assert report["status"] == "ERROR" and "KeyError" in report["steps"][0]["error"]

    def test_malformed_step_header(self, tmp_path):
        p = tmp_path / "bad.tps"
        p.write_text("TEST_ID: X\nBEGIN_TEST\nSTEP uno:\n  END_STEP\nEND_TEST\n", encoding="utf-8")
        with pytest.raises(RuntimeError, match="mal formada"):
            runner.parse_tps(p)

    def test_repeat_without_end_in_tps(self, tmp_path):
        p = tmp_path / "bad.tps"
        p.write_text("BEGIN_TEST\nSTEP 1:\n  CONTROL: BEGIN_REPEAT\n  REPEAT_COUNT: 2\n"
                     "  CODE:\n    pass\n  END_STEP\nEND_TEST\n", encoding="utf-8")
        with pytest.raises(RuntimeError, match="sin END_REPEAT"):
            runner.run(runner.parse_tps(p))

    def test_html_report_module_exists(self):
        # BUG: el CLI acepta --html pero executor/html_report.py no existe.
        import importlib
        importlib.import_module("executor.html_report")

    @pytest.mark.xfail(strict=True, reason="Planned improvement: the .tps has no checksum, so manual edits are not detected")
    def test_tampered_tps_detected(self, make_excel, dict_path, tmp_path):
        # Mejora: el .tps no lleva checksum; una edición manual del CODE se ejecuta
        # sin aviso aunque el header diga "NO editar a mano".
        out = _generate(make_excel, dict_path, tmp_path, NOMINAL)
        out.write_text(out.read_text(encoding="utf-8").replace(
            "ctx.psu.power_on(voltage=5.0)", "ctx.psu.power_on(voltage=29.0)"), encoding="utf-8")
        parsed = runner.parse_tps(out)
        assert any(k in parsed.header for k in ("CHECKSUM", "SHA256")), "TPS sin checksum"


# ---------------------------------------------------------------- simulados
class TestSimulated:
    def test_psu_limits(self):
        psu = SimulatedPSU()
        with pytest.raises(ValueError):
            psu.power_on(30.1)
        psu.power_on(30.0)
        assert psu.output_on
        psu.power_off()
        assert not psu.output_on and psu.voltage == 0.0

    def test_ecg_requires_rate(self):
        g = SimulatedECGGenerator()
        with pytest.raises(RuntimeError):
            g.start()
        with pytest.raises(ValueError):
            g.set_rate(19.9)

    def test_dut_states(self):
        g = SimulatedECGGenerator()
        d = SimulatedDUT(ecg_source=g)
        with pytest.raises(RuntimeError, match="not acquiring"):
            d.read_bpm()
        d.powered = True
        with pytest.raises(RuntimeError, match="No ECG"):
            d.start_acquisition()
        g.set_rate(60); g.start(); d.start_acquisition()
        random.seed(0)
        vals = [d.read_bpm() for _ in range(2000)]
        mean = sum(vals) / len(vals)
        assert abs(mean - 60) < 0.2

    @pytest.mark.xfail(strict=True, reason="Known design issue: POWER_ON does not power the DUT; DUT_POWER_FLAG is still needed")
    def test_dut_power_follows_psu(self):
        # Observación de diseño: el DUT no se energiza con POWER_ON; hace falta
        # DUT_POWER_FLAG manual. POWER_OFF tampoco apaga el DUT.
        from command_library import ExecutionContext
        ctx = ExecutionContext()
        ctx.psu.power_on(5.0)
        assert ctx.dut.powered

    def test_sleep_negative(self):
        with pytest.raises(ValueError):
            sleep_seconds(-1)
