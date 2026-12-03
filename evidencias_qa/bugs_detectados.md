# Registro de bugs y observaciones de QA

**Fecha:** 2026-12-03
**Rama:** `qa/testing-evidencias`
**Fase:** pruebas funcionales, unitarias y de integración (ver `01_funcionales_unitarias_integracion.md`)

## Resumen

**No se detectaron fallos funcionales ni errores 500** durante la ejecución de los 252 tests (251 aprobados, 1 omitido por SQLite). No se modificó lógica de negocio.

Los siguientes puntos no son defectos, sino límites del entorno o bordes que no pueden validarse sin PostgreSQL o sin una clave real de DeepSeek. Se registran para que no se pierdan en la siguiente fase.

| ID | Severidad | Área | Tipo | Descripción | Evidencia | Recomendación |
| --- | --- | --- | --- | --- | --- | --- |
| OBS-01 | Media | `scheduling` — reservas | Cobertura no aplicable | En SQLite, `select_for_update()` no bloquea filas y `connection.features.has_select_for_update` es `False`. La prueba de concurrencia `BookingConcurrencyTests` se omite automáticamente, por lo que no se puede demostrar que `capacity` se respete con N+1 reservas simultáneas en este motor. | `scheduling/tests.py:633-693`; `qa_tests/test_integration.py::test_sqlite_select_for_update_semantics_are_explicit`; salida `OK (skipped=1)`. | Ejecutar la suite contra PostgreSQL 17 aislado (Docker) antes de dar por válido CA-52. No requiere cambio de código. |
| OBS-02 | Baja | `routines` — asistente IA | Validación simulada | CA-61 (calidad y apego al catálogo) se validó con respuestas mockeadas. No se comprobó el comportamiento real del modelo DeepSeek ni el consumo de tokens, porque se evitó usar la clave real. | `qa_tests/test_uat_ca.py::test_ca_61_...`; `test_integration.py::test_view_service_and_client_render_markdown_without_network`. | Repetir CA-61 con una clave de QA y presupuesto acotado, registrando 3 transcripciones reales. |
| OBS-03 | Informativa | `accounts` — `seed_demo` | Cobertura | `accounts/management/commands/seed_demo.py:259` (`if routine is None: continue`) no se ejecuta con el dataset de demostración, que siempre asigna rutina a los primeros alumnos. Es una guarda defensiva correcta. | Reporte de cobertura final: `128 stmts, 1 miss, 99%, line 259`. | Ninguna. Si se desea 100 %, agregar un caso de seed sin rutina o excluir la línea con justificación. |
| OBS-04 | Informativa | `config/settings.py` | Cobertura | Las ramas de Render (`RENDER_EXTERNAL_HOSTNAME`, `CSRF_TRUSTED_ORIGINS`) y cookies seguras solo se activan fuera del entorno local; quedan sin cubrir (6 líneas). | Cobertura final `config/settings.py: 86,67 %`; líneas 21, 25-27, 32-33. | Validar en el despliegue de staging si se requiere cobertura de configuración. |
| OBS-05 | Baja | Seguridad / repositorio | Observación previa | `.env` local contiene una `DEEPSEEK_API_KEY` con formato de clave real. Está correctamente ignorado por Git y no se subió, pero la clave existió en texto plano en el entorno de desarrollo. | `.gitignore` línea 2; `git ls-files` no incluye `.env`. | Rotar la clave antes de publicar el repositorio y usar una clave exclusiva de QA con límite de gasto. |

## Detalle de los bordes validados sin fallo

Estos casos se probaron explícitamente y **pasaron**; se listan para dejar constancia de que no quedaron sin revisar:

- Reserva duplicada del mismo alumno/bloque → rechazada por servicio y por restricción única parcial.
- Reserva en bloque cerrado, lleno o pasado → rechazada con mensaje en español.
- Cancelación sin reserva activa → mensaje "No tienes una reserva activa en este bloque.".
- Reserva/cancelación sin HTMX → redirección 302 con `messages`; con HTMX → solo la tarjeta.
- `GET` a endpoints de reserva/cancelación → 405; `POST` sin CSRF → 403.
- Ejercicio inactivo ya usado en una rutina/bitácora → sigue visible al editar ese registro histórico.
- Rutina propia y rutina asignada → versionado independiente; una no altera la otra.
- Alumno accediendo a datos de otro alumno → 403.
- Chat IA sin clave o con error de API → mensaje controlado, sin 500.
- Chat IA → no crea ni guarda rutinas.
- Plantillas → sin nombre "Diego", sin CDN, con viewport móvil y navegación server-side.

## Conclusión

No hay bugs funcionales abiertos. Las observaciones OBS-01 y OBS-02 son límites de validación del entorno aislado, no defectos del código; OBS-03 y OBS-04 son brechas menores de cobertura; OBS-05 es una recomendación de seguridad.

---

## Actualización — fase de rendimiento y estrés (2026-12-03)

Resultados completos en `02_rendimiento_estres.md`. La fase no modificó lógica de negocio ni plantillas; agregó datos sintéticos, tooling de medición y una configuración local aislada (`config/settings_perf.py`).

| ID | Severidad | Área | Tipo | Descripción | Evidencia | Recomendación |
| --- | --- | --- | --- | --- | --- | --- |
| OBS-06 | Alta (solo SQLite) | `scheduling` — escrituras concurrentes | Límite de motor | Bajo carga, las escrituras fallan con `database is locked`: 268 de 5.677 peticiones (4,72 %) en las etapas de estrés, todas por lock (263 HTTP 500 + 5 HTTP 400 de login por `SessionInterrupted`). Con 2 usuarios ya se observó 1 fallo aislado (0,27 %); con 10 usuarios la tasa sube a 1,43 % y con 25 a 7,15 %. Las lecturas nunca fallaron. | `02_rendimiento_estres.md` §7; `_locust_summary.json`; `_server_stdout.log`. | Usar PostgreSQL en producción. Como mitigación local: WAL, `busy_timeout` y reintento acotado de `OperationalError`; no sustituye el bloqueo por fila. |
| OBS-07 | Media | `accounts` / `catalog` — listados | Escalabilidad | Listados sin paginación: `/panel/alumnos/` tarda 1.181 ms y pesa 4,85 MB con 11.997 alumnos; `/panel/catalogo/` 213 ms y 1,78 MB con 2.014 ejercicios; `/mi/reservas/` 126 ms y 486 KB con 521 bloques. No hay N+1: las 3 consultas son constantes; el costo es renderizado y peso del HTML. | `02_rendimiento_estres.md` §5–§6; `_perf_100k.json`. | Paginar alumnos y catálogo (25–50 por página) y acotar `/mi/reservas/` a una ventana de fechas. |

**OBS-01 (actualización):** la prueba de concurrencia sobre SQLite (12 alumnos, 1 bloque, capacidad 6) confirmó que `select_for_update()` no serializa: 1 reserva creada, 11 errores de lock y **0 sobreventa**. El motor evita la sobreventa rechazando escrituras, no esperando; CA-52 sigue siendo `N/A` en SQLite y debe validarse en PostgreSQL.

