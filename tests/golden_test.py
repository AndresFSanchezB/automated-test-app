"""
GOLDEN TEST del framework HIL — verificación end-to-end reproducible.

====================================================================
PROPÓSITO
====================================================================
Este test corre el pipeline completo (procedimiento JSON -> generador TPS
-> ejecución -> reporte) contra fixtures congelados. Si alguna etapa cambia
de forma no intencional, el diff queda visible y el test falla.

El DUT simulado tiene ruido gaussiano. Para que el test sea reproducible,
sembramos el RNG global de Python con una semilla fija ANTES de ejecutar.

====================================================================
QUÉ VERIFICA (por fases)
====================================================================
  FASE 1 · PARSEO JSON
      Carga tests/golden/input.hilproc.json y comprueba que el ProcedureDoc
      tiene el número de pasos esperado y respeta los tipos.

  FASE 2 · GENERACIÓN TPS
      Valida el procedimiento contra el diccionario y produce el .tps.
      Compara el texto NORMALIZADO (sin timestamps ni rutas absolutas)
      contra tests/golden/expected.tps.

  FASE 3 · EJECUCIÓN REPRODUCIBLE
      Siembra random.seed(42) y ejecuta el .tps con el runner real.
      Compara un RESUMEN del reporte (status, nº de pasos lógicos, nombres
      de mediciones, valores redondeados, verificaciones PASS/FAIL)
      contra tests/golden/expected_summary.json.

  FASE 4 · REPORTE HTML
      Renderiza el HTML y comprueba que contiene las secciones clave.
      No se compara byte a byte porque el HTML es verboso; se buscan
      marcadores canónicos.

====================================================================
USO
====================================================================
Correr el test (falla con diff si algo cambió):
    python tests/golden_test.py

Refrescar los fixtures a propósito (después de cambiar el diccionario,
las plantillas, la lógica del runner, etc.):
    python tests/golden_test.py --update

El `--update` regenera expected.tps y expected_summary.json. Revisa el
diff en git antes de hacer commit — NUNCA actualices los golden sin
mirarlos.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from executor import tps_runner
from executor.html_report import render_html
from generator import tps_generator
from procedure import ProcedureDoc, StepKind

SEED = 42
GOLDEN_DIR = Path(__file__).resolve().parent / "golden"
INPUT_JSON = GOLDEN_DIR / "input.hilproc.json"
EXPECTED_TPS = GOLDEN_DIR / "expected.tps"
EXPECTED_SUMMARY = GOLDEN_DIR / "expected_summary.json"

DICTIONARY_PATH = ROOT / "dictionary" / "commands.json"


# ============================================================================
# Normalización para comparar artefactos sin falsos positivos de timestamp.
# ============================================================================
def normalize_tps(text: str) -> str:
    """Quita todo lo que varía por corrida (fecha, versión mayor) del .tps.

    Lo que SI queda en la comparación: metadata estructural, pasos, códigos
    expandidos. Lo que NO: GENERATION_DATE y versiones semánticas que
    pueden tocarse sin cambiar el comportamiento.
    """
    out = []
    for line in text.splitlines():
        if line.startswith("GENERATION_DATE:"):
            out.append("GENERATION_DATE: <normalized>")
        elif line.startswith("GENERATOR_VERSION:"):
            out.append("GENERATOR_VERSION: <normalized>")
        elif line.startswith("DICTIONARY_VERSION:"):
            out.append("DICTIONARY_VERSION: <normalized>")
        else:
            out.append(line)
    return "\n".join(out)


def summarize_report(report: dict) -> dict:
    """Extrae un resumen del reporte que es estable bajo la misma semilla.

    Redondea mediciones a 2 decimales porque, aun con semilla fija, cambios
    de versión de Python en random podrían mover cifras muy bajas; 2 decimales
    detecta errores reales sin flapear.
    """
    steps = report.get("steps", [])
    verifs = report.get("verifications", [])
    measurements = report.get("measurements", {})

    return {
        "status": report.get("status"),
        "step_count": len(steps),
        "step_commands": [s["command"] for s in steps],
        "step_statuses": [s["status"] for s in steps],
        "iterations_present": [list(t) for t in sorted({
            (s["step"], s["iteration"]) for s in steps if s.get("iteration")
        })],
        "measurement_keys": sorted(measurements.keys()),
        "measurement_values_rounded": {
            k: round(float(v), 2) for k, v in measurements.items()
        },
        "verification_results": [
            {
                "value_name": v["value_name"],
                "expected": v["expected"],
                "tolerance": v["tolerance"],
                "pass": v["pass"],
                "actual_rounded": round(float(v["actual"]), 2),
            }
            for v in verifs
        ],
        "requirements_touched": sorted({
            s.get("requirement", "") for s in steps if s.get("requirement")
        }),
    }


# ============================================================================
# Fases del test.
# ============================================================================
def phase_1_parse_input() -> ProcedureDoc:
    print("\n--- FASE 1 · Parseo del procedimiento JSON ---")
    doc = ProcedureDoc.load_json(INPUT_JSON)
    assert doc.test_id == "GOLDEN_ECG", f"test_id inesperado: {doc.test_id}"
    assert len(doc.steps) == 17, f"se esperaban 17 pasos, hay {len(doc.steps)}"
    comments = sum(1 for s in doc.steps if s.kind == StepKind.COMMENT)
    actions = sum(1 for s in doc.steps if s.kind == StepKind.ACTION)
    assert comments == 4, f"se esperaban 4 comentarios, hay {comments}"
    assert actions == 13, f"se esperaban 13 acciones, hay {actions}"
    print(f"  [ok] test_id={doc.test_id}, acciones={actions}, comentarios={comments}")
    return doc


def phase_2_generate_tps(doc: ProcedureDoc, update: bool) -> str:
    print("\n--- FASE 2 · Generación del .tps ---")
    dictionary = tps_generator.load_dictionary(DICTIONARY_PATH)
    steprows = doc.to_steprows()
    errors = tps_generator.validate_steps(steprows, dictionary)
    assert not errors, "validación falló:\n  " + "\n  ".join(errors)
    print(f"  [ok] {len(steprows)} pasos válidos")

    tps_text = tps_generator.generate_from_steprows(
        steprows, dictionary,
        source_excel_name=INPUT_JSON.name,
        dictionary_name=DICTIONARY_PATH.name,
    )
    normalized = normalize_tps(tps_text)

    if update:
        EXPECTED_TPS.write_text(normalized, encoding="utf-8")
        print(f"  [UPDATE] golden refrescado: {EXPECTED_TPS}")
    else:
        assert EXPECTED_TPS.exists(), (
            f"no hay golden en {EXPECTED_TPS}; corré con --update para crearlo"
        )
        expected = EXPECTED_TPS.read_text(encoding="utf-8")
        _assert_text_equal(expected, normalized, label=".tps")
        print(f"  [ok] .tps idéntico al golden ({len(normalized.splitlines())} líneas)")

    return tps_text


def phase_3_execute(tps_text: str, update: bool) -> dict:
    print("\n--- FASE 3 · Ejecución reproducible (seed=42) ---")
    import tempfile
    with tempfile.NamedTemporaryFile(mode="w", suffix=".tps", encoding="utf-8",
                                     delete=False) as fh:
        fh.write(tps_text)
        tmp_path = Path(fh.name)
    try:
        parsed = tps_runner.parse_tps(tmp_path)
    finally:
        tmp_path.unlink(missing_ok=True)

    random.seed(SEED)
    report = tps_runner.run(parsed)
    summary = summarize_report(report)

    print(f"  [info] status={summary['status']} · pasos lógicos={summary['step_count']}")
    for k, v in summary["measurement_values_rounded"].items():
        print(f"  [info] medición {k} = {v}")

    if update:
        EXPECTED_SUMMARY.write_text(
            json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(f"  [UPDATE] golden refrescado: {EXPECTED_SUMMARY}")
    else:
        assert EXPECTED_SUMMARY.exists(), (
            f"no hay golden en {EXPECTED_SUMMARY}; corré con --update"
        )
        expected = json.loads(EXPECTED_SUMMARY.read_text(encoding="utf-8"))
        _assert_summary_equal(expected, summary)
        print("  [ok] resumen de ejecución idéntico al golden")

    return report


def phase_4_html(report: dict) -> None:
    print("\n--- FASE 4 · Reporte HTML ---")
    html_text = render_html(report)
    required_markers = [
        "<title>Reporte TPS GOLDEN_ECG",
        "Trazabilidad a requisitos",
        "REQ-GOLDEN-020",
        "Detalle por paso",
        "Mediciones",
        "Verificaciones",
        "Logs de instrumentos",
        "bpm_nominal",
    ]
    missing = [m for m in required_markers if m not in html_text]
    assert not missing, f"faltan secciones en el HTML: {missing}"
    print(f"  [ok] HTML contiene las {len(required_markers)} secciones clave")


# ============================================================================
# Helpers de aserción con diffs legibles.
# ============================================================================
def _assert_text_equal(expected: str, actual: str, label: str) -> None:
    if expected == actual:
        return
    import difflib
    diff = "\n".join(difflib.unified_diff(
        expected.splitlines(), actual.splitlines(),
        fromfile=f"golden/{label}", tofile=f"generated/{label}", lineterm="",
    ))
    raise AssertionError(
        f"\n{label} difiere del golden. Diff:\n{diff}\n\n"
        f"Si el cambio es intencional, correr: python tests/golden_test.py --update"
    )


def _assert_summary_equal(expected: dict, actual: dict) -> None:
    if expected == actual:
        return
    # Diff legible campo a campo.
    diffs = []
    for key in sorted(set(expected) | set(actual)):
        e = expected.get(key, "<MISSING>")
        a = actual.get(key, "<MISSING>")
        if e != a:
            diffs.append(f"  {key}:\n    expected: {e}\n    actual:   {a}")
    raise AssertionError(
        "\nResumen de ejecución difiere del golden:\n"
        + "\n".join(diffs)
        + "\n\nSi el cambio es intencional, correr: python tests/golden_test.py --update"
    )


# ============================================================================
# Entry point.
# ============================================================================
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--update", action="store_true",
                    help="Regenera los fixtures golden en vez de comparar.")
    args = ap.parse_args()

    print("=" * 68)
    print(" GOLDEN TEST · HIL Framework")
    print(" modo:", "UPDATE (reescribiendo golden)" if args.update else "VERIFY")
    print("=" * 68)

    try:
        doc = phase_1_parse_input()
        tps_text = phase_2_generate_tps(doc, update=args.update)
        report = phase_3_execute(tps_text, update=args.update)
        phase_4_html(report)
    except AssertionError as exc:
        print(f"\n[FAIL] {exc}")
        return 1

    print("\n" + "=" * 68)
    print(" [PASS] Todas las fases pasaron.")
    print("=" * 68)
    return 0


if __name__ == "__main__":
    sys.exit(main())
