# HIL Framework

[![Tests](https://github.com/AndresFSanchezB/automated-test-app/actions/workflows/tests.yml/badge.svg)](https://github.com/AndresFSanchezB/automated-test-app/actions/workflows/tests.yml)

*Leer en [inglés](README.md).*

Framework HIL (Hardware-in-the-Loop) inspirado en los flujos de verificación HIL de la industria aeronáutica:

**Excel / Editor → Diccionario de comandos → Generador → `.tps` (texto plano con código inline) → Runner → Reporte**

El objetivo es que un ingeniero defina un procedimiento de prueba usando comandos **ya caracterizados**, sin escribir código ad-hoc en cada test, y que quede una trazabilidad completa (procedimiento → .tps versionado → reporte con requisitos cubiertos).

Por defecto todo el hardware es simulado (PSU, generador ECG, DUT), para desarrollar y validar el pipeline sin equipos reales. Con `HIL_BACKEND=arduino` (y `HIL_SERIAL_PORT`), los mismos procedimientos manejan un **Arduino UNO R4 WiFi** real por USB-serial con el firmware de `arduino/PID_DUT` (ver la sección 5 del [README en inglés](README.md#5-running-against-real-hardware-arduino-uno-r4-wifi)).

---

## 1. Requisitos

- Python 3.11 o superior
- Windows / Linux / macOS

Instalación de dependencias:

```bash
pip install -r requirements.txt
```

Esto instala `openpyxl` (Excel I/O) y `PySide6` (GUI).

---

## 2. Estructura del proyecto

```
HIL_Framework/
├─ command_library/     Implementaciones (simuladas) de PSU, ECG, DUT + ExecutionContext
├─ dictionary/          commands.json — metadata y plantillas de código por comando
├─ procedure/           Modelo canónico del procedimiento (ProcedureDoc) + I/O JSON y Excel
├─ generator/           Excel/ProcedureDoc → validación → .tps
├─ executor/            Parser y runner del DSL + reporte HTML
├─ gui/                 App PySide6 con pestañas Editor y Runner
├─ samples/             Script para construir el Excel de muestra
├─ tests/               Golden test end-to-end + fixtures
├─ excel/               Procedimientos .xlsx (entrada opcional)
├─ generated/           Archivos .tps generados
├─ procedures/          Procedimientos .hilproc.json (formato nativo del editor)
├─ reports/             Reportes JSON y HTML de ejecución
└─ requirements.txt
```

---

## 3. Camino rápido con la GUI (recomendado)

```bash
python -m gui.main
```

Se abre una ventana con dos pestañas:

### Pestaña **Editor**
Para construir el procedimiento de forma visual.

1. Pulsar `+ Fila` para agregar un paso.
2. En la columna **Comando** elegir el comando del dropdown — se puebla desde `dictionary/commands.json`.
3. En la columna **Parámetros** aparecen widgets ya tipados (spinbox con límites para números, checkbox para bools, line edit para strings). No hay forma de introducir valores fuera de rango.
4. Seleccionar varias filas y pulsar `Envolver en REPEAT` para crear un bloque que se ejecuta N veces.
5. `+ Comentario` agrega filas visuales no ejecutables para organizar el procedimiento.
6. El panel derecho muestra **el `.tps` que se generaría en vivo** y los **errores de validación**.
7. `Guardar JSON…` guarda en el formato nativo `.hilproc.json` (versionable en git).
8. `Exportar Excel…` produce `.xlsx` compatible con el flujo histórico.
9. `Generar TPS →` valida, escribe el `.tps` y **salta solo a la pestaña Runner** con el archivo cargado.

### Pestaña **Runner**
Para ejecutar el `.tps` y ver los resultados en vivo.

1. `Abrir TPS…` carga un archivo (o llega automáticamente desde el Editor).
2. `Ejecutar` lanza la ejecución en un hilo separado. Cada paso cambia de color:
   - **Celeste** = RUNNING
   - **Verde** = PASS
   - **Rojo** = FAIL
   - **Amarillo** = ERROR
3. Las pestañas de la derecha van llenando **Log**, **Mediciones**, **Verificaciones** y **Logs de instrumentos** a medida que avanza.
4. `Exportar HTML…` / `Exportar JSON…` guarda el reporte.

---

## 4. Camino por línea de comandos (sin GUI)

Útil para integración continua o automatización.

```bash
# 1. Generar el Excel de muestra
python samples/build_sample_excel.py

# 2. Generar el .tps desde el Excel + diccionario
python -m generator.tps_generator \
    --excel excel/ECG_001.xlsx \
    --dictionary dictionary/commands.json \
    --output generated/ECG_001.tps

# 3. Ejecutar el .tps (produce JSON y HTML)
python -m executor.tps_runner \
    --tps generated/ECG_001.tps \
    --report reports/ECG_001_report.json \
    --html reports/ECG_001_report.html
```

El runner devuelve exit code `0` si el test fue **PASS**, `1` si fue **FAIL** o **ERROR** — listo para pipelines CI.

---

## 5. Formato `.tps`

Es texto plano (abrible en Notepad) con un DSL propio: metadata en cabecera, pasos con `STEP N: … END_STEP`, cada paso lleva el código ya expandido con los parámetros sustituidos. Soporta bloques `REPEAT` con `CONTROL: BEGIN_REPEAT` / `END_REPEAT`.

Ver `tests/golden/expected.tps` para un ejemplo canónico.

---

## 6. Agregar un comando nuevo

1. **Declararlo en `dictionary/commands.json`**:

   ```json
   "SET_CURRENT_LIMIT": {
     "description": "Fija el límite de corriente de la PSU.",
     "parameters": [
       {"name": "amps", "type": "float", "required": true, "unit": "A", "min": 0.0, "max": 5.0}
     ],
     "template": "ctx.psu.set_current_limit(${amps})",
     "version": "1.0"
   }
   ```

2. **Implementar el método** en `command_library/simulated.py` (o en el driver real que lo reemplace):

   ```python
   def set_current_limit(self, amps: float) -> None:
       if not 0.0 <= amps <= 5.0:
           raise ValueError(...)
       self.current_limit = amps
       self.log.append(f"PSU current limit = {amps} A")
   ```

El Editor tomará el comando automáticamente (dropdown + widget tipado para `amps` con rango 0–5 A). No se requiere tocar GUI ni runner.

---

## 7. Reemplazar hardware simulado por hardware real

El `.tps` y el diccionario **no dependen** de los drivers. Basta con:

1. Reescribir las clases de `command_library/simulated.py` para hablar con los instrumentos reales (PySerial, PyVISA/SCPI, GPIB, Ethernet, lo que corresponda). Mantener la misma **interfaz** (mismos métodos, mismas firmas).
2. Opcionalmente, agregar un flag o variable de entorno para elegir entre backend simulado y real.

Todos los `.tps` y procedimientos existentes seguirán funcionando.

---

## 8. Golden test

El golden test verifica el pipeline de principio a fin de forma reproducible (semilla fija en el RNG del DUT). Se usa como:

- **Test de regresión**: cualquier cambio no intencional en el generador, el runner, el diccionario o las plantillas se detecta inmediatamente.
- **Documentación ejecutable**: lee las cuatro fases y sabés exactamente qué garantiza el framework.

```bash
# Verificar (debería pasar siempre)
python tests/golden_test.py

# Refrescar los fixtures a propósito, después de cambiar algo intencionalmente
python tests/golden_test.py --update
```

Nunca correr `--update` sin inspeccionar el diff en git — es la forma de que el humano apruebe el cambio.

Fixtures en `tests/golden/`:
- `input.hilproc.json` — procedimiento canónico que alimenta el test.
- `expected.tps` — `.tps` esperado (normalizado, sin timestamps).
- `expected_summary.json` — resumen de ejecución esperado (status, mediciones redondeadas, verificaciones).

---

## 9. Comandos útiles de desarrollo

```bash
# Smoke test del runner (headless, sin GUI)
python gui/_smoke_test.py

# Smoke test completo del editor (headless)
python -X utf8 gui/_editor_smoke_test.py

# Lanzar la GUI
python -m gui.main
```

---

## 10. Limitaciones conocidas (v1)

- `REPEAT` no admite anidamiento (`REPEAT` dentro de otro `REPEAT`). El generador lo valida y rechaza.
- Un único `TEST_ID` por archivo `.tps`.
- No hay `IF` ni `REPEAT_UNTIL` todavía.
- Política fail-fast fija: el runner se detiene en el primer FAIL/ERROR.
- El hardware real se limita al backend de Arduino; no hay integración con SCPI/PyVISA todavía.
- Los bugs conocidos están documentados con tests `xfail(strict=True)` en `tests/test_framework.py` (lista en la sección 10 del [README en inglés](README.md#10-known-issues-and-limitations)). Para correr las pruebas unitarias: `pip install pytest` y `python -m pytest`.
