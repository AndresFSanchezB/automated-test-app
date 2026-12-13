"""TPS Generator — lee un Excel con la plantilla HIL, valida cada paso contra
el diccionario de comandos y produce un archivo .tps con el código inline
expandido.

Uso:
    python -m generator.tps_generator \\
        --excel excel/ECG_001.xlsx \\
        --dictionary dictionary/commands.json \\
        --output generated/ECG_001.tps
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

GENERATOR_VERSION = "1.0"

EXPECTED_HEADERS = ["TEST_ID", "STEP", "COMMAND", "PARAMETERS", "REQUIREMENT", "NOTES"]


class ValidationError(Exception):
    """Error recuperable que acumulamos; detiene la generación con contexto."""


@dataclass
class StepRow:
    test_id: str
    step: int
    command: str
    parameters: dict[str, Any]
    requirement: str
    notes: str
    row_number: int  # fila original en Excel (para mensajes de error)


def parse_parameters(raw: str | None, row_number: int) -> dict[str, Any]:
    """Convierte `k1=v1, k2=v2` en dict. Hace coerción numérica/booleana ligera."""
    if raw is None:
        return {}
    text = str(raw).strip()
    if not text:
        return {}

    out: dict[str, Any] = {}
    # Split por coma pero respetando comillas simples/dobles.
    parts = re.findall(r"""(?:[^,"']|"[^"]*"|'[^']*')+""", text)
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValidationError(
                f"Fila {row_number}: parámetro '{part}' no tiene formato key=value"
            )
        key, _, value = part.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        out[key] = _coerce(value)
    return out


def _coerce(value: str) -> Any:
    if value.lower() == "true":
        return True
    if value.lower() == "false":
        return False
    if value.lower() in {"none", "null"}:
        return None
    try:
        if "." in value or "e" in value.lower():
            return float(value)
        return int(value)
    except ValueError:
        return value


def load_dictionary(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as fh:
        data = json.load(fh)
    if "commands" not in data:
        raise ValidationError(f"Diccionario {path} no tiene clave 'commands'")
    return data


def load_excel(path: Path) -> tuple[list[StepRow], list[str]]:
    wb = load_workbook(filename=path, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise ValidationError(f"Excel {path} está vacío")

    headers = [str(h).strip() if h is not None else "" for h in rows[0]]
    if headers[: len(EXPECTED_HEADERS)] != EXPECTED_HEADERS:
        raise ValidationError(
            f"Encabezados inesperados en {path}.\n"
            f"  Esperado: {EXPECTED_HEADERS}\n"
            f"  Encontrado: {headers}"
        )

    errors: list[str] = []
    steps: list[StepRow] = []
    for i, row in enumerate(rows[1:], start=2):
        if row is None or all(cell is None for cell in row):
            continue
        test_id = str(row[0]).strip() if row[0] is not None else ""
        step_raw = row[1]
        command = str(row[2]).strip() if row[2] is not None else ""
        parameters_raw = row[3]
        requirement = str(row[4]).strip() if row[4] is not None else ""
        notes = str(row[5]).strip() if len(row) > 5 and row[5] is not None else ""

        if not test_id:
            errors.append(f"Fila {i}: TEST_ID vacío")
            continue
        try:
            step = int(step_raw) if step_raw is not None else -1
        except (TypeError, ValueError):
            errors.append(f"Fila {i}: STEP '{step_raw}' no es entero")
            continue
        if not command:
            errors.append(f"Fila {i}: COMMAND vacío")
            continue
        try:
            parameters = parse_parameters(parameters_raw, i)
        except ValidationError as exc:
            errors.append(str(exc))
            continue

        steps.append(StepRow(
            test_id=test_id,
            step=step,
            command=command,
            parameters=parameters,
            requirement=requirement,
            notes=notes,
            row_number=i,
        ))

    return steps, errors


def validate_step(step: StepRow, dictionary: dict[str, Any]) -> list[str]:
    cmd_def = dictionary["commands"].get(step.command)
    if cmd_def is None:
        return [f"Fila {step.row_number}: comando desconocido '{step.command}'"]

    errors: list[str] = []
    params_def = cmd_def.get("parameters", [])
    expected_names = {p["name"] for p in params_def}
    required = {p["name"] for p in params_def if p.get("required")}

    missing = required - set(step.parameters)
    for name in missing:
        errors.append(
            f"Fila {step.row_number}: falta parámetro requerido '{name}' para {step.command}"
        )

    extra = set(step.parameters) - expected_names
    for name in extra:
        errors.append(
            f"Fila {step.row_number}: parámetro desconocido '{name}' para {step.command}"
        )

    by_name = {p["name"]: p for p in params_def}
    for name, value in step.parameters.items():
        pdef = by_name.get(name)
        if pdef is None:
            continue  # ya reportado como desconocido
        err = _check_type_and_range(name, value, pdef, step)
        if err:
            errors.append(err)

    return errors


def _check_type_and_range(name: str, value: Any, pdef: dict[str, Any],
                          step: StepRow) -> str | None:
    want_type = pdef["type"]
    type_ok = True
    if want_type == "float":
        type_ok = isinstance(value, (int, float)) and not isinstance(value, bool)
    elif want_type == "int":
        type_ok = isinstance(value, int) and not isinstance(value, bool)
    elif want_type == "bool":
        type_ok = isinstance(value, bool)
    elif want_type == "str":
        type_ok = isinstance(value, str)

    if not type_ok:
        return (f"Fila {step.row_number}: parámetro '{name}'={value!r} no es {want_type}"
                f" (comando {step.command})")

    if want_type in {"float", "int"}:
        vmin = pdef.get("min")
        vmax = pdef.get("max")
        if vmin is not None and value < vmin:
            return (f"Fila {step.row_number}: '{name}'={value} < min={vmin}"
                    f" para {step.command}")
        if vmax is not None and value > vmax:
            return (f"Fila {step.row_number}: '{name}'={value} > max={vmax}"
                    f" para {step.command}")
    return None


def _validate_repeat_pairing(steps: list[StepRow]) -> list[str]:
    """Verifica anidamiento válido: v1 sólo permite UN nivel (sin nested)."""
    errors: list[str] = []
    depth = 0
    for s in steps:
        if s.command == "REPEAT":
            if depth > 0:
                errors.append(
                    f"Fila {s.row_number}: REPEAT anidado no soportado en v1"
                )
            depth += 1
        elif s.command == "END_REPEAT":
            if depth == 0:
                errors.append(
                    f"Fila {s.row_number}: END_REPEAT sin REPEAT previo"
                )
            else:
                depth -= 1
    if depth != 0:
        errors.append("REPEAT abierto sin END_REPEAT al final del Excel")
    return errors


def expand_template(template: str, parameters: dict[str, Any]) -> str:
    """Sustituye ${name} por su literal Python en la plantilla."""
    def repl(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in parameters:
            raise ValidationError(f"Plantilla referencia ${{{key}}} sin parámetro")
        return repr(parameters[key])

    return re.sub(r"\$\{(\w+)\}", repl, template)


def render_tps(test_id: str, steps: list[StepRow], dictionary: dict[str, Any],
               excel_path: Path, dict_path: Path) -> str:
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    requirements = sorted({s.requirement for s in steps if s.requirement})

    lines: list[str] = [
        "# ============================================================",
        "# Test Program Set (.tps) — autogenerado, NO editar a mano",
        "# ============================================================",
        f"TEST_ID: {test_id}",
        f"GENERATION_DATE: {now}",
        f"GENERATOR_VERSION: {GENERATOR_VERSION}",
        f"DICTIONARY_VERSION: {dictionary.get('dictionary_version', 'unknown')}",
        f"SOURCE_EXCEL: {excel_path.name}",
        f"SOURCE_DICTIONARY: {dict_path.name}",
        f"REQUIREMENTS: {', '.join(requirements) if requirements else '-'}",
        f"STEP_COUNT: {len(steps)}",
        "",
        "BEGIN_TEST",
        "",
    ]

    for s in steps:
        cmd_def = dictionary["commands"][s.command]
        template = cmd_def["template"]
        kind = cmd_def.get("kind", "action")
        try:
            code = expand_template(template, s.parameters)
        except ValidationError as exc:
            raise ValidationError(f"Fila {s.row_number}: {exc}") from exc

        params_str = ", ".join(f"{k}={v!r}" for k, v in s.parameters.items()) or "-"
        lines.append(f"STEP {s.step}:")
        lines.append(f"  COMMAND: {s.command}")
        lines.append(f"  COMMAND_VERSION: {cmd_def.get('version', 'unknown')}")
        lines.append(f"  KIND: {kind}")
        if s.command == "REPEAT":
            lines.append("  CONTROL: BEGIN_REPEAT")
            lines.append(f"  REPEAT_COUNT: {s.parameters['count']}")
        elif s.command == "END_REPEAT":
            lines.append("  CONTROL: END_REPEAT")
        lines.append(f"  PARAMETERS: {params_str}")
        if s.requirement:
            lines.append(f"  REQUIREMENT: {s.requirement}")
        if s.notes:
            lines.append(f"  NOTES: {s.notes}")
        lines.append("  CODE:")
        for code_line in code.splitlines():
            lines.append(f"    {code_line}")
        lines.append("  END_STEP")
        lines.append("")

    lines.append("END_TEST")
    lines.append("")
    return "\n".join(lines)


def validate_steps(steps: list[StepRow], dictionary: dict[str, Any]) -> list[str]:
    """Valida una lista en memoria (sin pasar por Excel). Devuelve errores."""
    errors: list[str] = []
    for s in steps:
        errors.extend(validate_step(s, dictionary))
    errors.extend(_validate_repeat_pairing(steps))
    return errors


def generate_from_steprows(steps: list[StepRow], dictionary: dict[str, Any],
                           source_excel_name: str, dictionary_name: str) -> str:
    """Produce el texto del .tps desde una lista de StepRow ya validada.

    El llamador (editor o CLI) debe invocar `validate_steps` antes y manejar
    los errores. Esta función asume entrada válida.
    """
    test_ids = {s.test_id for s in steps}
    if len(test_ids) != 1:
        raise ValidationError(f"Un único TEST_ID por archivo (encontrados: {sorted(test_ids)})")
    test_id = next(iter(test_ids))
    steps_sorted = sorted(steps, key=lambda s: s.step)
    return render_tps(test_id, steps_sorted, dictionary,
                      Path(source_excel_name), Path(dictionary_name))


def generate(excel: Path, dictionary_path: Path, output: Path) -> None:
    dictionary = load_dictionary(dictionary_path)
    steps, excel_errors = load_excel(excel)
    all_errors = list(excel_errors)

    all_errors.extend(validate_steps(steps, dictionary))

    if not steps and not all_errors:
        all_errors.append(f"Excel {excel} no contiene pasos ejecutables")

    if all_errors:
        print("Errores de validación:", file=sys.stderr)
        for e in all_errors:
            print(f"  - {e}", file=sys.stderr)
        sys.exit(2)

    tps_text = generate_from_steprows(steps, dictionary, excel.name, dictionary_path.name)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(tps_text, encoding="utf-8")
    print(f"[ok] TPS generado: {output}  ({len(steps)} pasos)")


def generate_from_json(json_path: Path, dictionary_path: Path, output: Path) -> None:
    """Genera un .tps desde un .hilproc.json (formato nativo del editor)."""
    from procedure import ProcedureDoc  # import tardío para no acoplar en mod load

    dictionary = load_dictionary(dictionary_path)
    doc = ProcedureDoc.load_json(json_path)
    steprows = doc.to_steprows()
    errors = validate_steps(steprows, dictionary)
    if errors:
        print("Errores de validación:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        sys.exit(2)
    tps_text = generate_from_steprows(
        steprows, dictionary, json_path.name, dictionary_path.name
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(tps_text, encoding="utf-8")
    print(f"[ok] TPS generado: {output}  ({len(steprows)} pasos)")


def main() -> None:
    ap = argparse.ArgumentParser(description="Genera un .tps desde Excel o JSON + diccionario")
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--excel", type=Path)
    group.add_argument("--json",  type=Path, dest="json_in")
    ap.add_argument("--dictionary", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    if args.excel:
        generate(args.excel, args.dictionary, args.output)
    else:
        generate_from_json(args.json_in, args.dictionary, args.output)


if __name__ == "__main__":
    main()
