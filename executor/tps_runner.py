"""TPS Runner — parsea un archivo .tps (DSL propio) y lo ejecuta.

Soporta bloques de control REPEAT N / END_REPEAT y expone callbacks
(on_step_start / on_step_end / on_block) para integrar con una GUI en vivo.

Uso CLI:
    python -m executor.tps_runner \\
        --tps generated/ECG_001.tps \\
        --report reports/ECG_001_report.json \\
        [--html reports/ECG_001_report.html]
"""
from __future__ import annotations

import argparse
import contextlib
import json
import sys
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from command_library import ExecutionContext


@dataclass
class ParsedStep:
    number: int
    command: str
    command_version: str
    kind: str                       # "action" | "control"
    parameters: str
    requirement: str
    notes: str
    control: str                    # "", "BEGIN_REPEAT", "END_REPEAT"
    repeat_count: int               # >0 solo si control == BEGIN_REPEAT
    code: str


@dataclass
class ParsedTPS:
    header: dict[str, str] = field(default_factory=dict)
    steps: list[ParsedStep] = field(default_factory=list)


Callback = Callable[[dict[str, Any]], None]


@dataclass
class RunnerCallbacks:
    on_step_start: Callback | None = None
    on_step_end: Callback | None = None
    on_block: Callback | None = None   # emisiones de "BEGIN_REPEAT iter 2/3", etc.
    on_context_ready: Any = None       # recibe el ExecutionContext apenas se crea


def parse_tps(path: Path) -> ParsedTPS:
    lines = path.read_text(encoding="utf-8").splitlines()
    parsed = ParsedTPS()

    i = 0
    n = len(lines)

    while i < n:
        line = lines[i].strip()
        i += 1
        if not line or line.startswith("#"):
            continue
        if line == "BEGIN_TEST":
            break
        if ":" in line:
            key, _, value = line.partition(":")
            parsed.header[key.strip()] = value.strip()

    while i < n:
        line = lines[i]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue
        if stripped == "END_TEST":
            break
        if stripped.startswith("STEP"):
            step, i = _parse_step(lines, i)
            parsed.steps.append(step)
            continue
        i += 1

    return parsed


def _parse_step(lines: list[str], i: int) -> tuple[ParsedStep, int]:
    header = lines[i].strip()
    try:
        number = int(header[4:].rstrip(":").strip())
    except ValueError as exc:
        raise RuntimeError(f"Línea {i+1}: cabecera STEP mal formada: {header!r}") from exc
    i += 1

    meta: dict[str, str] = {}
    code_lines: list[str] = []
    in_code = False
    code_base_indent: int | None = None

    while i < len(lines):
        raw = lines[i]
        stripped = raw.strip()

        if stripped == "END_STEP":
            i += 1
            break

        if in_code:
            if code_base_indent is None and stripped:
                code_base_indent = len(raw) - len(raw.lstrip())
            if stripped:
                content = raw[code_base_indent:] if code_base_indent else raw
                code_lines.append(content)
            else:
                code_lines.append("")
            i += 1
            continue

        if stripped == "CODE:":
            in_code = True
            i += 1
            continue

        if ":" in stripped:
            key, _, value = stripped.partition(":")
            meta[key.strip()] = value.strip()
        i += 1

    try:
        repeat_count = int(meta.get("REPEAT_COUNT", "0"))
    except ValueError:
        repeat_count = 0

    return ParsedStep(
        number=number,
        command=meta.get("COMMAND", ""),
        command_version=meta.get("COMMAND_VERSION", ""),
        kind=meta.get("KIND", "action"),
        parameters=meta.get("PARAMETERS", ""),
        requirement=meta.get("REQUIREMENT", ""),
        notes=meta.get("NOTES", ""),
        control=meta.get("CONTROL", ""),
        repeat_count=repeat_count,
        code="\n".join(code_lines).rstrip() + "\n",
    ), i


def run(parsed: ParsedTPS, callbacks: RunnerCallbacks | None = None) -> dict[str, Any]:
    cb = callbacks or RunnerCallbacks()
    ctx = ExecutionContext()
    if cb.on_context_ready is not None:
        with contextlib.suppress(Exception):
            cb.on_context_ready(ctx)
    report: dict[str, Any] = {
        "test_id": parsed.header.get("TEST_ID", "unknown"),
        "header": parsed.header,
        "started_at": _utc_now(),
        "steps": [],
        "status": "PASS",
    }

    flat = _expand_repeats(parsed.steps, cb)

    aborted = False
    for logical in flat:
        if aborted:
            break
        entry = _execute_step(logical, ctx, cb)
        report["steps"].append(entry)
        if entry["status"] in {"FAIL", "ERROR"}:
            report["status"] = entry["status"]
            aborted = True

    report["finished_at"] = _utc_now()
    report["verifications"] = ctx.results
    report["measurements"] = ctx.values
    report["instrument_logs"] = {
        "psu": ctx.psu.log,
        "ecg": ctx.ecg.log,
        "dut": ctx.dut.log,
    }
    if ctx.arduino is not None:
        report["instrument_logs"]["arduino"] = list(ctx.arduino.log)
    ctx.close()
    return report


def _expand_repeats(steps: list[ParsedStep], cb: RunnerCallbacks) -> list[dict[str, Any]]:
    """Convierte la lista cruda en una lista plana de ejecuciones lógicas.

    Cada ejecución lógica lleva el ParsedStep original + metadata de iteración
    (`iteration`, `iter_total`) cuando pertenece a un REPEAT.
    """
    flat: list[dict[str, Any]] = []
    i = 0
    while i < len(steps):
        s = steps[i]
        if s.control == "BEGIN_REPEAT":
            end_idx = _find_end_repeat(steps, i + 1)
            inner = steps[i + 1:end_idx]
            total = s.repeat_count
            if cb.on_block:
                cb.on_block({"event": "REPEAT_START", "count": total, "step": s.number})
            for k in range(total):
                for inner_step in inner:
                    flat.append({
                        "step": inner_step,
                        "iteration": k + 1,
                        "iter_total": total,
                        "block_step": s.number,
                    })
            if cb.on_block:
                cb.on_block({"event": "REPEAT_END", "step": steps[end_idx].number})
            i = end_idx + 1
        elif s.control == "END_REPEAT":
            i += 1  # ya consumido por el matching BEGIN
        else:
            flat.append({"step": s, "iteration": None, "iter_total": None,
                         "block_step": None})
            i += 1
    return flat


def _find_end_repeat(steps: list[ParsedStep], start: int) -> int:
    for j in range(start, len(steps)):
        if steps[j].control == "END_REPEAT":
            return j
    raise RuntimeError("REPEAT sin END_REPEAT en el .tps")


def _execute_step(logical: dict[str, Any], ctx: ExecutionContext,
                  cb: RunnerCallbacks) -> dict[str, Any]:
    step: ParsedStep = logical["step"]
    entry: dict[str, Any] = {
        "step": step.number,
        "command": step.command,
        "command_version": step.command_version,
        "parameters": step.parameters,
        "requirement": step.requirement,
        "notes": step.notes,
        "iteration": logical["iteration"],
        "iter_total": logical["iter_total"],
        "block_step": logical["block_step"],
        "started_at": _utc_now(),
    }
    if cb.on_step_start:
        cb.on_step_start(dict(entry))

    t0 = time.perf_counter()
    try:
        # Ejecutar el bloque CODE del .tps es el propósito del runner.
        exec(compile(step.code, f"<step {step.number}:{step.command}>", "exec"),  # noqa: S102
             {"ctx": ctx})
        entry["status"] = "PASS"
    except AssertionError as exc:
        entry["status"] = "FAIL"
        entry["error"] = str(exc)
    except Exception as exc:  # noqa: BLE001
        entry["status"] = "ERROR"
        entry["error"] = f"{type(exc).__name__}: {exc}"
        entry["traceback"] = traceback.format_exc()

    entry["duration_s"] = round(time.perf_counter() - t0, 4)
    entry["finished_at"] = _utc_now()
    ctx.record_step(step.number, step.command, entry["status"])

    if cb.on_step_end:
        cb.on_step_end(dict(entry))
    return entry


def _utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def main() -> None:
    ap = argparse.ArgumentParser(description="Ejecuta un .tps y escribe reporte JSON (+ HTML opcional)")
    ap.add_argument("--tps", type=Path, required=True)
    ap.add_argument("--report", type=Path, required=True)
    ap.add_argument("--html", type=Path, default=None)
    args = ap.parse_args()

    parsed = parse_tps(args.tps)
    report = run(parsed)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")

    if args.html:
        from executor.html_report import render_html
        args.html.parent.mkdir(parents=True, exist_ok=True)
        args.html.write_text(render_html(report), encoding="utf-8")

    overall = report["status"]
    msg = f"[{overall}] Test {report['test_id']} — pasos: {len(report['steps'])} — JSON: {args.report}"
    if args.html:
        msg += f" — HTML: {args.html}"
    print(msg)
    sys.exit(0 if overall == "PASS" else 1)


if __name__ == "__main__":
    main()
