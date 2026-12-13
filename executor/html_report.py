"""Reporte HTML autocontenido para un resultado de ejecución del runner.

Sin dependencias: produce un único archivo .html con CSS inline que puede
abrirse en cualquier navegador y adjuntarse a un informe de verificación.
"""
from __future__ import annotations

import html
from typing import Any

CSS = """
:root { color-scheme: light; }
body { font-family: Segoe UI, Roboto, Arial, sans-serif; margin: 0; padding: 24px;
       background: #f3f4f7; color: #1f2937; }
h1 { margin: 0 0 4px; font-size: 22px; }
h2 { margin: 24px 0 8px; font-size: 16px; color: #374151; }
.subtle { color: #6b7280; font-size: 13px; }
.badge { display: inline-block; padding: 4px 10px; border-radius: 999px;
         font-weight: 600; font-size: 13px; letter-spacing: 0.3px; }
.badge.pass  { background: #dcfce7; color: #166534; }
.badge.fail  { background: #fee2e2; color: #991b1b; }
.badge.error { background: #fef3c7; color: #92400e; }
.card { background: #ffffff; border: 1px solid #e5e7eb; border-radius: 10px;
        padding: 16px; margin-top: 12px; box-shadow: 0 1px 2px rgba(0,0,0,.04); }
.summary-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; }
.summary-grid .cell { background: #f9fafb; border: 1px solid #e5e7eb; padding: 10px 12px;
                     border-radius: 8px; }
.summary-grid .cell .k { font-size: 12px; color: #6b7280; }
.summary-grid .cell .v { font-size: 15px; font-weight: 600; margin-top: 2px; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { padding: 8px 10px; text-align: left; border-bottom: 1px solid #e5e7eb; vertical-align: top; }
th { background: #f9fafb; color: #374151; font-weight: 600; }
tr.pass  td { background: #f8fdf9; }
tr.fail  td { background: #fef5f5; }
tr.error td { background: #fffaf0; }
code { font-family: Consolas, Monaco, monospace; font-size: 12px; background: #f3f4f6;
       padding: 2px 5px; border-radius: 4px; }
pre { background: #0f172a; color: #e2e8f0; padding: 12px; border-radius: 8px;
      overflow-x: auto; font-size: 12px; line-height: 1.5; }
.footer { text-align: center; color: #9ca3af; font-size: 12px; margin-top: 24px; }
"""


def render_html(report: dict[str, Any]) -> str:
    status = report.get("status", "UNKNOWN")
    badge = f'<span class="badge {status.lower()}">{status}</span>'
    header = report.get("header", {})
    steps = report.get("steps", [])

    passed = sum(1 for s in steps if s.get("status") == "PASS")
    failed = sum(1 for s in steps if s.get("status") == "FAIL")
    errored = sum(1 for s in steps if s.get("status") == "ERROR")
    total = len(steps)
    total_duration = sum(s.get("duration_s", 0) for s in steps)

    reqs = [r.strip() for r in header.get("REQUIREMENTS", "").split(",") if r.strip()]

    parts: list[str] = [
        "<!doctype html><html lang='es'><head><meta charset='utf-8'>",
        f"<title>Reporte TPS {esc(report.get('test_id','?'))}</title>",
        f"<style>{CSS}</style></head><body>",
        f"<h1>Reporte de ejecución · {esc(report.get('test_id','?'))} {badge}</h1>",
        f"<div class='subtle'>Inicio: {esc(report.get('started_at',''))} · Fin: {esc(report.get('finished_at',''))}</div>",

        "<div class='card'><h2>Resumen</h2><div class='summary-grid'>",
        _cell("Pasos totales", total),
        _cell("PASS", passed),
        _cell("FAIL", failed),
        _cell("ERROR", errored),
        _cell("Duración total (s)", f"{total_duration:.3f}"),
        _cell("Generador", header.get("GENERATOR_VERSION", "-")),
        _cell("Diccionario", header.get("DICTIONARY_VERSION", "-")),
        _cell("Fuente Excel", header.get("SOURCE_EXCEL", "-")),
        "</div></div>",

        "<div class='card'><h2>Trazabilidad a requisitos</h2>",
        _traceability(reqs, steps),
        "</div>",

        "<div class='card'><h2>Detalle por paso</h2>",
        _steps_table(steps),
        "</div>",

        "<div class='card'><h2>Mediciones</h2>",
        _kv_table(report.get("measurements", {})),
        "</div>",

        "<div class='card'><h2>Verificaciones</h2>",
        _verifications_table(report.get("verifications", [])),
        "</div>",

        "<div class='card'><h2>Logs de instrumentos</h2>",
        _logs_block(report.get("instrument_logs", {})),
        "</div>",

        "<div class='footer'>HIL Framework · reporte autocontenido</div>",
        "</body></html>",
    ]
    return "".join(parts)


def _cell(k: str, v: Any) -> str:
    return f"<div class='cell'><div class='k'>{esc(k)}</div><div class='v'>{esc(str(v))}</div></div>"


def _traceability(reqs: list[str], steps: list[dict[str, Any]]) -> str:
    if not reqs:
        return "<div class='subtle'>Sin requisitos declarados.</div>"
    rows = ["<table><thead><tr><th>Requisito</th><th>Pasos asociados</th><th>Estado</th></tr></thead><tbody>"]
    for req in reqs:
        related = [s for s in steps if s.get("requirement") == req]
        statuses = {s["status"] for s in related}
        if "ERROR" in statuses:
            overall = "ERROR"
        elif "FAIL" in statuses:
            overall = "FAIL"
        elif statuses == {"PASS"}:
            overall = "PASS"
        else:
            overall = "N/E"
        step_numbers = ", ".join(str(s["step"]) for s in related) or "-"
        rows.append(
            f"<tr class='{overall.lower()}'><td>{esc(req)}</td><td>{esc(step_numbers)}</td>"
            f"<td><span class='badge {overall.lower()}'>{overall}</span></td></tr>"
        )
    rows.append("</tbody></table>")
    return "".join(rows)


def _steps_table(steps: list[dict[str, Any]]) -> str:
    if not steps:
        return "<div class='subtle'>Sin pasos ejecutados.</div>"
    rows = ["<table><thead><tr>",
            "<th>#</th><th>Comando</th><th>Parámetros</th><th>Requisito</th>",
            "<th>Iter</th><th>Duración (s)</th><th>Estado</th><th>Detalle</th>",
            "</tr></thead><tbody>"]
    for s in steps:
        status = s.get("status", "UNKNOWN")
        iter_cell = ""
        if s.get("iteration") is not None:
            iter_cell = f"{s['iteration']}/{s['iter_total']}"
        duration = f"{s.get('duration_s', 0):.4f}"
        detail = s.get("error", "") or s.get("notes", "")
        rows.append(
            f"<tr class='{status.lower()}'>"
            f"<td>{esc(s.get('step'))}</td>"
            f"<td><code>{esc(s.get('command',''))}</code></td>"
            f"<td>{esc(s.get('parameters',''))}</td>"
            f"<td>{esc(s.get('requirement',''))}</td>"
            f"<td>{esc(iter_cell)}</td>"
            f"<td>{esc(duration)}</td>"
            f"<td><span class='badge {status.lower()}'>{status}</span></td>"
            f"<td>{esc(detail)}</td>"
            f"</tr>"
        )
    rows.append("</tbody></table>")
    return "".join(rows)


def _kv_table(d: dict[str, Any]) -> str:
    if not d:
        return "<div class='subtle'>Sin mediciones registradas.</div>"
    rows = ["<table><thead><tr><th>Nombre</th><th>Valor</th></tr></thead><tbody>"]
    for k, v in d.items():
        rows.append(f"<tr><td><code>{esc(k)}</code></td><td>{esc(_fmt_value(v))}</td></tr>")
    rows.append("</tbody></table>")
    return "".join(rows)


def _verifications_table(verifs: list[dict[str, Any]]) -> str:
    if not verifs:
        return "<div class='subtle'>Sin verificaciones.</div>"
    rows = ["<table><thead><tr>",
            "<th>Nombre</th><th>Esperado</th><th>Tolerancia</th><th>Actual</th><th>Δ</th><th>Resultado</th>",
            "</tr></thead><tbody>"]
    for v in verifs:
        ok = v.get("pass", False)
        cls = "pass" if ok else "fail"
        rows.append(
            f"<tr class='{cls}'>"
            f"<td><code>{esc(v.get('value_name',''))}</code></td>"
            f"<td>{esc(_fmt_value(v.get('expected')))}</td>"
            f"<td>±{esc(_fmt_value(v.get('tolerance')))}</td>"
            f"<td>{esc(_fmt_value(v.get('actual')))}</td>"
            f"<td>{esc(_fmt_value(v.get('delta')))}</td>"
            f"<td><span class='badge {cls}'>{'PASS' if ok else 'FAIL'}</span></td>"
            f"</tr>"
        )
    rows.append("</tbody></table>")
    return "".join(rows)


def _logs_block(logs: dict[str, list[str]]) -> str:
    if not logs:
        return "<div class='subtle'>Sin logs.</div>"
    parts: list[str] = []
    for name, entries in logs.items():
        text = "\n".join(entries) if entries else "(vacío)"
        parts.append(f"<h3 style='margin:12px 0 4px;font-size:14px'>{esc(name.upper())}</h3>"
                     f"<pre>{esc(text)}</pre>")
    return "".join(parts)


def _fmt_value(v: Any) -> str:
    if isinstance(v, float):
        return f"{v:.4f}"
    return str(v)


def esc(s: Any) -> str:
    if s is None:
        return ""
    return html.escape(str(s), quote=True)
