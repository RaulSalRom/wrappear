# Plan — wrappear (roadmap “ZIP eater” multi-fuente)

> Propuesta para evolucionar `wrappear` desde el MVP actual (Strava ZIP) hacia una herramienta que acepte un ZIP/carpeta “con todo dentro” (Strava, Garmin u otros archivos de actividad) y genere el Wrapped automáticamente.

## Objetivo

Hacer que `wrappear build --in <algo>` acepte **un ZIP, una carpeta o un archivo suelto** y lo procese solo:

```bash
wrappear build --in export.zip --year 2026 --out dist
wrappear build --in ~/Downloads/garmin-export.zip --year 2025 --out dist
wrappear build --in ~/Downloads/mis-actividades/ --out dist
```

Sin pedir al usuario que separe archivos: la herramienta detecta la fuente, extrae lo necesario, normaliza actividades y genera el wrapped (o un reporte honesto de lo que pudo/no pudo leer).

## Principios (no negociables)

- **Pipeline único**: `detectar → indexar/extraer → parsear → normalizar → dedupe → métricas → dataset → web`.
- **El core habla en `Activity`**, no en “Strava” ni en “Garmin”.
- **Nada inventado**: si falta HR/distancia/GPS/fecha, se refleja en `coverage`/`warnings`, nunca se estima.
- **Local y privacy-first**: extracción a temp/cache local, sin subir nada; `--private` por defecto neutro.
- **Stdlib primero**; dependencias nuevas solo si bloquean (sin plugins, sin DB, sin daemon).
- **Compatibilidad hacia atrás**: el MVP Strava actual debe seguir funcionando; cambios en `dataset.json` aditivos/versionados.
- **Cero datos personales** en repo/tests/demo (solo fixtures sintéticos).

## Paso 0 — Gobierno del repo (antes de features)

1. Crear `AGENTS.md` adaptado a `wrappear` (idioma español, modo Ponytail, auditoría cruzada, reglas de privacidad/“nada inventado”, flujo git con permiso explícito antes de push).
2. Añadir `AGENTS.md` y `agents.md` a `.gitignore` (instrucción local, no publicar).
3. Commit pequeño de este paso (con auditoría previa). **No push sin permiso explícito de Majestad**.

## Arquitectura propuesta (evolución del MVP)

### Contrato de adaptador

Refactor de `ingest/strava_zip.py` a una interfaz común:

```text
packages/core/wrappear_core/
  ingest/
    detect.py        # detect_source(manifest) -> {source, confidence, reasons}
    fs.py            # abrir zip/carpeta, indexar, extracción segura (anti zip-slip), temp cache
    base.py          # Adapter protocol + LoadResult
    strava.py        # adaptador Strava (lo que ya existe)
    garmin.py        # adaptador Garmin Connect export (fase 2)
    files.py         # adaptador genérico: carpeta/zip con FIT/GPX/TCX/CSV
  parse/
    csv_strava.py    # (ya)
    fit.py           # (ya)
    gpx.py           # nuevo
    tcx.py           # nuevo
    json_garmin.py   # nuevo (summarizedActivities.json) (fase 2)
  normalize/
    model.py         # (ya, se amplía)
    dedupe.py        # nuevo
    merge.py         # (ya)
```

`LoadResult`:
```json
{
  "activities": [],
  "source": "strava|garmin|files|unknown",
  "meta": {},
  "warnings": [],
  "stats": { "scanned": 0, "parsed": 0, "skipped": 0, "deduped": 0 }
}
```

### “ZIP eater” (núcleo)

- Acepta: `.zip`, directorio, o archivo suelto (`.fit/.gpx/.tcx/.csv`).
- Si es ZIP: listar entries, detectar zip-slip, extraer **solo lo útil** a cache local (`.cache/` limpiable), nunca fuera del destino.
- Indexar por: extensión, nombre base, tamaño, ruta relativa, hash rápido opcional.
- Devuelve manifiesto: `n_fit, n_gpx, n_tcx, n_csv, has_activities_csv, has_di_connect, has_export_xml...`

### Detección (por firmas, no por confianza ciega en rutas)

- **Strava** (alta): `activities.csv` + (`activities/*.fit.gz` o estructura Strava).
- **Garmin Connect export** (alta): `DI_CONNECT/` o `*summarizedActivities*.json`.
- **Apple Health** (futura): `export.xml` + `workout-routes/`.
- **Generic files** (media): hay `.fit/.gpx/.tcx` aunque no haya CSV conocido.
- **Unknown**: no se reconoce nada → error accionable con lo que sí se encontró.

Flag: `--source auto|strava|garmin|files` (default `auto`).

### Normalización / dedupe

Cuando el ZIP trae resumen + ficheros (o duplicados):
- Clave fuerte: `source_id` + `source`.
- Clave débil (fuzzy): `start(±5min) + sport + duration(±2%) + distance(±2%)`.
- Prioridad de campos: resumen oficial (CSV/JSON) para totales; FIT/GPX para track/HR/muestras; nunca pisar un valor real con vacío.
- Marcar `activity.source` (ej. `strava_csv+fit`, `garmin_json+fit`, `gpx`) para trazabilidad.

## Fases

### Fase 1 — “Eat anything” (MVP real de come-zip) — PRIORIDAD

**Meta:** cualquier ZIP/carpeta con actividades funciona, sin ser específico de Garmin.

- [x] `ingest/fs.py`: indexar + extracción segura (anti zip-slip) + cache local.
- [x] `ingest/detect.py`: detección por firmas + `--source`.
- [x] `ingest/base.py`: contrato `Adapter` + `LoadResult`.
- [x] Refactor `strava_zip.py` -> `ingest/strava.py` (misma lógica/salida, sin regresión).
- [x] `parse/gpx.py` (stdlib `xml.etree`): `<trkpt lat/lon>`, `<time>`, `<ele>`, distancia haversine, desnivel, tipo.
- [x] `parse/tcx.py` (stdlib): trackpoints/laps básicos.
- [x] `ingest/files.py`: adaptador genérico para `.fit/.fit.gz/.gpx/.tcx` sueltos/mezclados.
- [x] `normalize/dedupe.py` + ampliar `model.py` (`source`, `source_id`, `parse_confidence`, `raw_refs`).
- [x] `report.json`: añadir `source_detected`, `manifest`, `parsed_by_type`, `deduped`, `unparsed_samples`.
- [x] CLI: `--source auto|strava|files|garmin`, `--list` (inspección sin generar), errores accionables.
- [x] Web: nota de fuente genérica (no hardcodear “Strava”).

**Resultado:** “pásale un zip con todo” funciona para exports Strava y para carpetas/ZIPs de FIT/GPX/TCX.

### Fase 2 — Adaptador Garmin

**Meta:** ZIP de “Export your data” de Garmin Connect entra directo.

- [ ] `ingest/garmin.py`: detectar `DI_CONNECT/`, `summarizedActivities*.json`, variantes.
- [ ] `parse/json_garmin.py`: parser tolerante (campos cambian por export). Streaming (`ijson`) solo si hace falta; fallback stdlib.
- [ ] Vincular resumen JSON ↔ archivos `FIT/GPX` por id/nombre/fecha.
- [ ] Mapeo tipos Garmin (`running`, `cycling`, `lap_swimming`, `strength_training`…) → enum normalizado.
- [ ] Warnings específicos (ej. “1200 en JSON, 800 FIT enlazados, 400 solo resumen”).
- [ ] Fixtures sintéticos con estructura tipo Garmin (sin datos reales).

### Fase 3 — Robustez y más fuentes

- [ ] Apple Health (`export.xml` + workout routes GPX) como adaptador.
- [ ] TCX completo, comprimidos sueltos, Wahoo/Suunto/Polar (según muestras).
- [ ] Mejor geo (países/ciudades opcional), rendimiento en exports grandes.
- [ ] Cache por hash para no recalcular exports grandes.
- [ ] `--video` opcional (ffmpeg+playwright) y share-card JPG.
- [ ] `preview` y `doctor` más completo.

### Fase 4 — `wrap-everything` (repo aparte)

- [ ] Extraer spec de `dataset.json`.
- [ ] `wrappear` = motor deportivo (Strava/Garmin/FIT/GPX); repo nuevo para fuentes no deportivas (GitHub/Spotify/calendar…) reutilizando la plantilla/contrato.

## Cambios concretos por pieza

- **`model.py`**: añadir `source`, `source_id`, `tz`, `parse_confidence`, `raw_refs`.
- **`parse/gpx.py`**: stdlib `xml.etree`; leer `<trkpt lat lon><ele><time>`; haversine para distancia; elev gain; tiempo por timestamps; sport desde `<type>` o heurística.
- **`parse/tcx.py`**: similar (laps/trackpoints).
- **`metrics/core.py`**: ya consume `Activity`; asegurar manejo de distancia/HR nulos y fuentes mixtas.
- **`report.json`**: añadir `source_detected`, `manifest`, `parsed_by_type`, `deduped`, `unparsed_samples`.
- **CLI**: `--source`, `--list`, `--strict` (falla si nada parseable), mejor `doctor`.
- **Web**: sin cambios de contrato (lee dataset); nota “fuente detectada” genérica.

## Casos borde / calidad (obligatorio)

- ZIP enorme / zip-slip / rutas raras / nombres duplicados.
- Actividades sin fecha o sin tipo (se saltan con warning, no rompen).
- GPX sin tiempo o sin elevación.
- FIT corrupto + GPX válido del mismo workout → merge/dedupe.
- Unidades mixtas (m/km, m/s), timezones/local time.
- Exports parciales y multi-año (`--year all`).
- Privacidad: no exponer rutas/nombres en demo; `--private` oculta nombres de actividad.

## Verificación (definición de hecho)

1. `build --in strava_export.zip` (Strava) = igual o mejor que ahora (sin regresión).
2. `build --in carpeta_con_gpx_y_fit/` genera wrapped válido.
3. `build --in zip_mixto.zip` (basura + gpx válido) genera salida + warnings.
4. `build --in zip_random.zip` falla con mensaje útil: “no encontré actividades soportadas; vi X archivos (… )”.
5. Zip-slip rechazado.
6. Tests/smoke de snapshot sobre `dataset.json` + test de dedupe.
7. `report.json` siempre explica qué se leyó/ignoró.

## Riesgos / decisiones abiertas

1. **Garmin real**: los exports varían; ideal 1-2 muestras anonimizadas (estructura/JSON) para fijar el adaptador. Sin muestra, Fase 2 se hace tolerante y con fixtures sintéticos.
2. **Dependencias**: stdlib para GPX/TCX; `fitdecode` ya está; `ijson` solo opcional para JSONs Garmin muy grandes.
3. **Rendimiento**: exports de años con miles de FIT → parseo en streaming + cache de resumen por hash.
4. **Apple Health**: fuera de Fase 1/2 (XML enorme/formato distinto) pero la arquitectura lo soporta.

## Orden de ejecución recomendado

1. Paso 0 (`AGENTS.md` + `.gitignore`) → commit (sin push).
2. Fase 1 en commits pequeños: `fs+detect` → refactor `strava` → `gpx/tcx parser` → `files adapter+dedupe` → `cli/report` → tests/fixtures.
3. Verificación real con fixtures sintéticos (+ prueba local con export real fuera del repo).
4. Auditoría cruzada por bloque. **Push solo con permiso explícito de Majestad**.
5. Fase 2 (Garmin) cuando haya muestra/estructura confirmada; si no, tras Fase 1 con parser tolerante.

## Decisión de alcance

- **Recomendado:** cerrar **Fase 1 primero** (“cualquier zip/carpeta con FIT/GPX/TCX + Strava”). Cumple “pásale un zip con todo y se lo come” y no depende de un export Garmin real.
- **Fase 1 + Garmin en la misma tanda** solo si se dispone de muestra Garmin anonimizada/estructura real; si no, se arriesga a adivinar (contradice “nada inventado”/precisión).
