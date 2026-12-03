# Fase de pruebas funcionales, unitarias y de integración

**Proyecto:** Gimnasio — PoC de gestión
**Rama:** `qa/testing-evidencias`
**Fecha de ejecución:** 2026-12-03
**Entorno:** Windows, `uv`, Python 3.15.2, Django 5.2.19, coverage.py 7.18.0
**Base de datos de pruebas:** SQLite aislada creada por Django TestRunner (`db.sqlite3` no se modificó).
**Servicio externo:** DeepSeek simulado con `unittest.mock.patch`; **no se realizó ninguna llamada HTTP a `api.deepseek.com` ni se consumió saldo real**.

---

## 1. Resumen ejecutivo

| Métrica | Línea base | Fase final |
| --- | --- | --- |
| Tests ejecutados | 156 | **252** |
| Nuevos tests QA | — | **96** |
| Aprobados | 155 | **251** |
| Fallidos | 0 | **0** |
| Errores | 0 | **0** |
| Omitidos | 1 | **1** (CA-52, concurrencia en SQLite) |
| Cobertura código de aplicación | 97,52 % (983/1008) | **99,90 % (1007/1008)** |
| Cobertura total medida (incluye tests/config) | 97,63 % (2390/2448) | **98,88 % (3358/3396)** |

Resultado: **8/8 requerimientos funcionales aprobados**, **60/61 criterios CA aprobados** (CA-61 con respuesta simulada) y **CA-52 N/A por motor SQLite**, más **7/7 controles transversales CT aprobados**. No se detectaron fallos funcionales.

---

## 2. Línea base

### 2.1 Comandos ejecutados

```powershell
uv run coverage run manage.py test
uv run coverage report -m
```

### 2.2 Log de consola — suite original

> Salida de resumen. Se omite el warning repetido de `staticfiles/` (directorio ausente durante los tests) y se ordenan las líneas de resumen para lectura; los archivos `_baseline_test_output.txt` y `_final_test_output.txt` conservan la captura completa.

```text
Found 156 test(s).
System check identified no issues (0 silenced).
Creating test database for alias 'default'...
.......................................................................................................................
....................................s
----------------------------------------------------------------------
Ran 156 tests in 61.484s

OK (skipped=1)
Destroying test database for alias 'default'...
```

### 2.3 Log crudo — cobertura inicial

```text
Name                                                               Stmts   Miss  Cover   Missing
------------------------------------------------------------------------------------------------
accounts\__init__.py                                                   0      0   100%
accounts\admin.py                                                     13      0   100%
accounts\apps.py                                                       4      0   100%
accounts\decorators.py                                                16      0   100%
accounts\forms.py                                                     25      0   100%
accounts\management\__init__.py                                        0      0   100%
accounts\management\commands\__init__.py                               0      0   100%
accounts\management\commands\create_admin.py                          26      0   100%
accounts\management\commands\seed_demo.py                            128      1    99%   259
accounts\migrations\0001_initial.py                                   10      0   100%
accounts\migrations\0002_studentactivitylog.py                         6      0   100%
accounts\migrations\0003_alter_studentactivitylog_action_type.py       4      0   100%
accounts\migrations\__init__.py                                        0      0   100%
accounts\mixins.py                                                    13      0   100%
accounts\models.py                                                    53      0   100%
accounts\services.py                                                  28      2    93%   24-25
accounts\tests.py                                                    303      0   100%
accounts\urls.py                                                       5      0   100%
accounts\views.py                                                    170      8    95%   122, 390, 404-405, 415-419
catalog\__init__.py                                                    0      0   100%
catalog\admin.py                                                       7      0   100%
catalog\apps.py                                                        4      0   100%
catalog\forms.py                                                       9      0   100%
catalog\migrations\0001_initial.py                                     5      0   100%
catalog\migrations\__init__.py                                         0      0   100%
catalog\models.py                                                     21      0   100%
catalog\tests.py                                                     107      0   100%
catalog\urls.py                                                        4      0   100%
catalog\views.py                                                      51      2    96%   38, 61
config\__init__.py                                                     0      0   100%
config\settings.py                                                    45      6    87%   21, 25-27, 32-33
config\tests.py                                                       48      0   100%
config\urls.py                                                         4      0   100%
config\views.py                                                       10      0   100%
manage.py                                                             11      2    82%   13-14
routines\__init__.py                                                   0      0   100%
routines\admin.py                                                     28      0   100%
routines\apps.py                                                       4      0   100%
routines\forms.py                                                     62      1    98%   188
routines\migrations\0001_initial.py                                    7      0   100%
routines\migrations\0002_workoutlog_workoutlogentry.py                 7      0   100%
routines\migrations\__init__.py                                        0      0   100%
routines\models.py                                                    64      4    94%   48, 74, 100, 148
routines\services.py                                                  55      1    98%   24
routines\tests.py                                                    557      0   100%
routines\views.py                                                     58      1    98%   53
scheduling\__init__.py                                                 0      0   100%
scheduling\admin.py                                                   12      0   100%
scheduling\apps.py                                                     4      0   100%
scheduling\forms.py                                                   11      0   100%
scheduling\migrations\0001_initial.py                                  7      0   100%
scheduling\migrations\__init__.py                                      0      0   100%
scheduling\models.py                                                  41      2    95%   26, 79
scheduling\services.py                                                33      0   100%
scheduling\tests.py                                                  309     25    92%   638-650, 659-687
scheduling\urls.py                                                     4      0   100%
scheduling\views.py                                                   55      3    95%   50, 70-72
------------------------------------------------------------------------------------------------
TOTAL                                                               2448     58    98%
```

### 2.4 Cobertura inicial por app (código de aplicación)

Excluye tests, migraciones y `__init__.py`.

| App | Cubiertas / Sentencias | Cobertura |
| --- | --- | --- |
| `accounts` | 470 / 481 | 97,71 % |
| `catalog` | 94 / 96 | 97,92 % |
| `routines` | 264 / 271 | 97,42 % |
| `scheduling` | 155 / 160 | 96,88 % |
| **Total apps** | **983 / 1008** | **97,52 %** |

---

## 3. Brechas identificadas y pruebas añadidas

| Brecha (archivo:línea) | Qué no estaba cubierto | Prueba añadida | CA asociado |
| --- | --- | --- | --- |
| `accounts/services.py:24-25` | Bucle de sufijo ante colisión de `username`. | `test_generate_username_adds_a_suffix_on_collision` | CA-10, CA-12 |
| `accounts/views.py:122` | `GET` del formulario de creación de alumno. | `test_create_form_get_renders_the_empty_form` | CA-10 |
| `accounts/views.py:390` | Reserva sin HTMX con error (messages). | `test_non_htmx_booking_error_uses_messages_framework` | CA-45, CA-49 |
| `accounts/views.py:404-405,415-419` | Cancelación sin HTMX, éxito y error. | `test_non_htmx_cancel_success/error_uses_messages_framework` | CA-47, CA-48, CA-49 |
| `catalog/views.py:38,61` | `GET` de crear y editar ejercicio. | `test_create_form_get_renders`, `test_update_form_get_renders` | CA-16, CA-17 |
| `routines/models.py:48,74,100,148` | `__str__` de Routine, RoutineItem, WorkoutLog y WorkoutLogEntry. | `test_string_representations` | Soporte RF-04/RF-05 |
| `routines/services.py:24` | Perfil ausente o sin datos en el prompt. | `test_profile_formatter_handles_missing_data` | CA-56 |
| `routines/views.py:53` | Respuesta vacía de la IA (fallback). | `test_blank_ai_response_uses_the_spanish_fallback` | CA-57 |
| `routines/forms.py:188` | Ejercicio inactivo ya asociado a una bitácora. | `test_entry_form_keeps_its_current_inactive_exercise` | CA-18, CA-20 |
| `scheduling/models.py:26,79` | `__str__` de TimeBlock y Reservation. | `test_string_representations` | Soporte RF-06/RF-07 |
| `scheduling/views.py:50,70-72` | `GET` de crear y editar bloque. | `test_create_form_get_renders`, `test_update_form_get_renders` | CA-36, CA-38 |
| `scheduling/tests.py:638-687` | Prueba de concurrencia omitida en SQLite. | Documentada como CA-52 (N/A); sin cambios. | CA-52 |
| Plantillas / configuración | Sin pruebas de idioma, CDN, viewport, navegación, secretos. | 7 pruebas en `test_cross_cutting.py`. | CT-01..CT-07 |

### 3.1 Nuevos archivos de prueba

| Archivo | Tests | Propósito |
| --- | --- | --- |
| `qa_tests/test_coverage_gaps.py` | 18 | Cubre las brechas unitarias de la tabla anterior. |
| `qa_tests/test_integration.py` | 10 | Transacciones, HTMX y frontera DeepSeek simulada. |
| `qa_tests/test_cross_cutting.py` | 7 | Controles CT-01 a CT-07 y aislamiento del entorno. |
| `qa_tests/test_uat_ca.py` | 61 | Flujos E2E con cliente Django, un test por CA. |
| `qa_tests/helpers.py` | — | Factorías y payloads compartidos. |
| **Total** | **96** | |

---

## 4. Cobertura final

### 4.1 Comandos ejecutados

```powershell
uv run coverage run manage.py test
uv run coverage report -m
uv run coverage json -o evidencias_qa/_coverage.json
```

### 4.2 Log de consola — suite final

> Salida de resumen con el mismo criterio de normalización que la línea base.

```text
Found 252 test(s).
System check identified no issues (0 silenced).
Creating test database for alias 'default'...
.......................................................................................................................
.......................................................................................................................
.............s
----------------------------------------------------------------------
Ran 252 tests in 94.560s

OK (skipped=1)
Destroying test database for alias 'default'...
```

### 4.3 Log crudo — cobertura final

```text
Name                                                               Stmts   Miss  Cover   Missing
------------------------------------------------------------------------------------------------
accounts\__init__.py                                                   0      0   100%
accounts\admin.py                                                     13      0   100%
accounts\apps.py                                                       4      0   100%
accounts\decorators.py                                                16      0   100%
accounts\forms.py                                                     25      0   100%
accounts\management\__init__.py                                        0      0   100%
accounts\management\commands\__init__.py                               0      0   100%
accounts\management\commands\create_admin.py                          26      0   100%
accounts\management\commands\seed_demo.py                            128      1    99%   259
accounts\migrations\0001_initial.py                                   10      0   100%
accounts\migrations\0002_studentactivitylog.py                         6      0   100%
accounts\migrations\0003_alter_studentactivitylog_action_type.py       4      0   100%
accounts\migrations\__init__.py                                        0      0   100%
accounts\mixins.py                                                    13      0   100%
accounts\models.py                                                    53      0   100%
accounts\services.py                                                  28      0   100%
accounts\tests.py                                                    303      0   100%
accounts\urls.py                                                       5      0   100%
accounts\views.py                                                    170      0   100%
catalog\__init__.py                                                    0      0   100%
catalog\admin.py                                                       7      0   100%
catalog\apps.py                                                        4      0   100%
catalog\forms.py                                                       9      0   100%
catalog\migrations\0001_initial.py                                     5      0   100%
catalog\migrations\__init__.py                                         0      0   100%
catalog\models.py                                                     21      0   100%
catalog\tests.py                                                     107      0   100%
catalog\urls.py                                                        4      0   100%
catalog\views.py                                                      51      0   100%
config\__init__.py                                                     0      0   100%
config\settings.py                                                    45      6    87%   21, 25-27, 32-33
config\tests.py                                                       48      0   100%
config\urls.py                                                         4      0   100%
config\views.py                                                       10      0   100%
manage.py                                                             11      2    82%   13-14
qa_tests\__init__.py                                                   0      0   100%
qa_tests\helpers.py                                                   31      0   100%
qa_tests\test_coverage_gaps.py                                       160      0   100%
qa_tests\test_cross_cutting.py                                        97      2    98%   80, 95
qa_tests\test_integration.py                                         133      1    99%   273
qa_tests\test_uat_ca.py                                              527      1    99%   995
routines\__init__.py                                                   0      0   100%
routines\admin.py                                                     28      0   100%
routines\apps.py                                                       4      0   100%
routines\forms.py                                                     62      0   100%
routines\migrations\0001_initial.py                                    7      0   100%
routines\migrations\0002_workoutlog_workoutlogentry.py                 7      0   100%
routines\migrations\__init__.py                                        0      0   100%
routines\models.py                                                    64      0   100%
routines\services.py                                                  55      0   100%
routines\tests.py                                                    557      0   100%
routines\views.py                                                     58      0   100%
scheduling\__init__.py                                                 0      0   100%
scheduling\admin.py                                                   12      0   100%
scheduling\apps.py                                                     4      0   100%
scheduling\forms.py                                                   11      0   100%
scheduling\migrations\0001_initial.py                                  7      0   100%
scheduling\migrations\__init__.py                                      0      0   100%
scheduling\models.py                                                  41      0   100%
scheduling\services.py                                                33      0   100%
scheduling\tests.py                                                  309     25    92%   638-650, 659-687
scheduling\urls.py                                                     4      0   100%
scheduling\views.py                                                   55      0   100%
------------------------------------------------------------------------------------------------
TOTAL                                                               3396     38    99%
```

### 4.4 Cobertura final por app (código de aplicación)

| App | Línea base | Final | Cubiertas / Sentencias | Variación |
| --- | --- | --- | --- | --- |
| `accounts` | 97,71 % | **99,79 %** | 480 / 481 | +2,08 pp |
| `catalog` | 97,92 % | **100,00 %** | 96 / 96 | +2,08 pp |
| `routines` | 97,42 % | **100,00 %** | 271 / 271 | +2,58 pp |
| `scheduling` | 96,88 % | **100,00 %** | 160 / 160 | +3,12 pp |
| **Total apps** | **97,52 %** | **99,90 %** | **1007 / 1008** | **+2,38 pp** |

**Interpretación de los totales:**

- **Total código de aplicación: 99,90 % (1007/1008).** Es el indicador relevante. La única línea sin cubrir es `accounts/management/commands/seed_demo.py:259`, una guarda defensiva (`if routine is None: continue`) que no se alcanza con el dataset de demostración.
- **Total medido: 98,88 % (3358/3396).** Incluye archivos de test, migraciones, `config/settings.py` y `manage.py`.
- `config/settings.py` queda en 86,67 % porque las ramas de Render (`RENDER_EXTERNAL_HOSTNAME`, `CSRF_TRUSTED_ORIGINS`) y las cookies seguras solo se activan en producción. `manage.py` queda en 81,82 % por su bloque de arranque/errores.

### 4.5 Desglose de pruebas

| Grupo | Tests | Resultado |
| --- | --- | --- |
| Suite original | 156 | 155 OK + 1 omitido |
| Brechas de cobertura | 18 | 18 OK |
| Integración | 10 | 10 OK |
| Controles transversales | 7 | 7 OK |
| UAT por criterio | 61 | 60 OK + 1 N/A (CA-52) |
| **Total** | **252** | **251 OK + 1 omitido, 0 fallos** |

---

## 5. Pruebas de integración

### 5.1 Transacciones en base de datos local

| Caso | Prueba | Resultado |
| --- | --- | --- |
| Fallo al registrar actividad durante una reserva | `test_booking_rolls_back_when_activity_logging_fails` | La `Reservation` se revierte por completo. |
| Fallo al registrar actividad durante una cancelación | `test_cancel_rolls_back_when_activity_logging_fails` | `cancelled_at` sigue en `NULL`. |
| Fallo al crear un ítem de rutina | `test_routine_version_rolls_back_on_item_failure` | La rutina anterior recupera `is_current=True` y no se crea la nueva. |

Estas pruebas verifican que `transaction.atomic()` protege las operaciones compuestas de `scheduling/services.py` y `routines/services.py`.

### 5.2 Endpoints con respuestas parciales HTMX

| Flujo | Prueba | Resultado |
| --- | --- | --- |
| Reservar y cancelar | `test_booking_and_cancelling_swap_only_the_card` | Devuelve `student/_time_block_card.html`, sin `<html>`, y actualiza cupos y bitácora. |
| Búsqueda de catálogo | `test_catalog_search_returns_only_the_list_partial` | Devuelve `catalog/_exercise_list.html`, sin `base.html`. |
| Chat IA | `test_ai_chat_returns_a_markdown_fragment_over_htmx` | Devuelve `chat_bubble.html` con Markdown convertido a HTML. |
| Sin HTMX | Pruebas de `accounts` y `scheduling` | Redirección 302 con mensajes del framework. |

### 5.3 Servicio externo DeepSeek

Todas las pruebas usan `unittest.mock.patch` y `@override_settings`:

| Escenario | Prueba | Garantía |
| --- | --- | --- |
| Respuesta Markdown válida | `test_view_service_and_client_render_markdown_without_network` | `patch("routines.services.OpenAI")` reemplaza el cliente; se inspeccionan `api_key`, `base_url`, `model`, prompt y respuesta. |
| Sin `DEEPSEEK_API_KEY` | `test_missing_key_never_instantiates_the_client` | `OpenAI` no se instancia y se muestra el aviso en español. |
| Error de API | `test_api_error_is_handled_without_a_server_error` | `OpenAIError` se traduce a mensaje genérico sin 500. |
| Sin efectos secundarios | `test_ca_60_chat_does_not_create_or_save_routines` | El conteo de `Routine` no cambia. |

**No se ejecutó ninguna petición real:** el constructor `OpenAI` está mockeado en todos los casos; no existe tráfico hacia `api.deepseek.com` ni consumo de la clave.

### 5.4 Caso CA-52 — `transaction.atomic()` y `select_for_update()` en SQLite vs PostgreSQL

- En **PostgreSQL**, `book_block()` ejecuta `SELECT ... FOR UPDATE` sobre `TimeBlock`. La transacción retiene el bloqueo de fila hasta el `commit`, por lo que dos reservas concurrentes se serializan y se respeta `capacity`; además, la restricción única parcial `unique_active_reservation_per_student_block` impide duplicados del mismo alumno.
- En **SQLite**, `select_for_update()` no genera bloqueo de fila: Django lo omite porque el motor no lo soporta (`connection.features.has_select_for_update == False`). `transaction.atomic()` sigue garantizando atomicidad y rollback, pero **no** evita que dos conexiones concurrentes lean el mismo cupo y sobrevendan.
- La prueba `BookingConcurrencyTests` está decorada con `@skipUnlessDBFeature("has_select_for_update")`; por eso la corrida en SQLite reporta **exactamente 1 test omitido**. La prueba `test_sqlite_select_for_update_semantics_are_explicit` deja constancia del comportamiento y de que la validación de concurrencia requiere PostgreSQL.

---

## 6. Plan de pruebas por requerimientos

| ID Req | Descripción | Tipo de Prueba | Criterio de aceptación | Resultado |
| --- | --- | --- | --- | --- |
| RF-01 | Acceso por rol (HU1) | UAT / E2E | CA-01: login admin redirige a `/panel/`. | Aprobado |
| RF-01 | Acceso por rol (HU1) | UAT / E2E | CA-02: login alumno redirige a `/mi/`. | Aprobado |
| RF-01 | Acceso por rol (HU1) | UAT / E2E | CA-03: anónimo redirigido a login. | Aprobado |
| RF-01 | Acceso por rol (HU1) | UAT / E2E | CA-04: alumno recibe 403 en panel. | Aprobado |
| RF-01 | Acceso por rol (HU1) | UAT / E2E | CA-05: admin recibe 403 en `/mi/`. | Aprobado |
| RF-01 | Acceso por rol (HU1) | UAT / E2E | CA-06: logout invalida la sesión. | Aprobado |
| RF-01 | Acceso por rol (HU1) | UAT / E2E | CA-07: credenciales inválidas muestran error en español. | Aprobado |
| RF-02 | Gestión de alumnos (HU2) | UAT / E2E | CA-08: listado solo con alumnos. | Aprobado |
| RF-02 | Gestión de alumnos (HU2) | UAT / E2E | CA-09: búsqueda parcial por nombre y estado vacío. | Aprobado |
| RF-02 | Gestión de alumnos (HU2) | Unitaria + UAT | CA-10: validación de usuario, nombre, apellido y contraseña. | Aprobado |
| RF-02 | Gestión de alumnos (HU2) | UAT / E2E | CA-11: usuario duplicado rechazado sin distinguir mayúsculas. | Aprobado |
| RF-02 | Gestión de alumnos (HU2) | UAT / E2E | CA-12: crea usuario, perfil y actividad. | Aprobado |
| RF-02 | Gestión de alumnos (HU2) | UAT / E2E | CA-13: detalle y pestañas renderizan. | Aprobado |
| RF-02 | Gestión de alumnos (HU2) | UAT / E2E | CA-14: alumno no accede a otro alumno. | Aprobado |
| RF-03 | Catálogo de ejercicios (HU3) | UAT + Integración | CA-15: listado y búsqueda; HTMX devuelve parcial. | Aprobado |
| RF-03 | Catálogo de ejercicios (HU3) | UAT / E2E | CA-16: nombre obligatorio y activo por defecto. | Aprobado |
| RF-03 | Catálogo de ejercicios (HU3) | UAT / E2E | CA-17: edición conserva estado activo/inactivo. | Aprobado |
| RF-03 | Catálogo de ejercicios (HU3) | UAT / E2E | CA-18: inactivo sale de rutinas nuevas y queda en historial. | Aprobado |
| RF-03 | Catálogo de ejercicios (HU3) | UAT / E2E | CA-19: reactivado vuelve al selector. | Aprobado |
| RF-03 | Catálogo de ejercicios (HU3) | Unitaria + UAT | CA-20: inactivo actual sigue en su rutina. | Aprobado |
| RF-03 | Catálogo de ejercicios (HU3) | UAT / E2E | CA-21: alumno recibe 403 en catálogo. | Aprobado |
| RF-03 | Catálogo de ejercicios (HU3) | UAT / E2E | CA-22: activar/desactivar solo aceptan POST. | Aprobado |
| RF-04 | Rutinas asignadas (HU4) | UAT / E2E | CA-23: validación de ítems y asignación. | Aprobado |
| RF-04 | Rutinas asignadas (HU4) | Integración + UAT | CA-24: nueva versión reemplaza y depreca la anterior. | Aprobado |
| RF-04 | Rutinas asignadas (HU4) | UAT / E2E | CA-25: alumno ve su rutina vigente en tarjetas. | Aprobado |
| RF-04 | Rutinas asignadas (HU4) | UAT / E2E | CA-26: estado vacío sin rutina. | Aprobado |
| RF-04 | Rutinas asignadas (HU4) | UAT / E2E | CA-27: historial conservado; alumno solo ve vigente. | Aprobado |
| RF-04 | Rutinas asignadas (HU4) | UAT / E2E | CA-28: alumno no asigna rutinas. | Aprobado |
| RF-05 | Rutina propia (HU5) | UAT / E2E | CA-29: alumno abre `/mi/armar-rutina/`. | Aprobado |
| RF-05 | Rutina propia (HU5) | Unitaria + UAT | CA-30: guardar versiona y registra actividad. | Aprobado |
| RF-05 | Rutina propia (HU5) | UAT / E2E | CA-31: solo activos, series/carga y al menos un ejercicio. | Aprobado |
| RF-05 | Rutina propia (HU5) | UAT / E2E | CA-32: historial visible para el entrenador. | Aprobado |
| RF-05 | Rutina propia (HU5) | UAT / E2E | CA-33: rutina propia no altera la asignada. | Aprobado |
| RF-05 | Rutina propia (HU5) | UAT / E2E | CA-34: rutina propia de otro alumno no es visible. | Aprobado |
| RF-06 | Horarios (HU7) | UAT / E2E | CA-35: próximos bloques agrupados por fecha. | Aprobado |
| RF-06 | Horarios (HU7) | Unitaria + UAT | CA-36: campos obligatorios, capacidad 6 y mínimo 1. | Aprobado |
| RF-06 | Horarios (HU7) | UAT / E2E | CA-37: hora de término posterior al inicio. | Aprobado |
| RF-06 | Horarios (HU7) | UAT / E2E | CA-38: editar conserva reservas. | Aprobado |
| RF-06 | Horarios (HU7) | UAT / E2E | CA-39: cierre advierte afectados y cierra. | Aprobado |
| RF-06 | Horarios (HU7) | UAT / E2E | CA-40: reapertura vuelve a habilitar reservas. | Aprobado |
| RF-06 | Horarios (HU7) | UAT / E2E | CA-41: alumno no gestiona horarios. | Aprobado |
| RF-07 | Reservas (HU10) | UAT / E2E | CA-42: bloques abiertos, cupos y estado. | Aprobado |
| RF-07 | Reservas (HU10) | UAT / E2E | CA-43: reservar crea registro y descuenta cupo. | Aprobado |
| RF-07 | Reservas (HU10) | UAT / E2E | CA-44: doble reserva rechazada. | Aprobado |
| RF-07 | Reservas (HU10) | UAT / E2E | CA-45: bloque lleno rechazado. | Aprobado |
| RF-07 | Reservas (HU10) | UAT / E2E | CA-46: bloque cerrado rechazado. | Aprobado |
| RF-07 | Reservas (HU10) | UAT / E2E | CA-47: cancelar libera cupo y permite reservar de nuevo. | Aprobado |
| RF-07 | Reservas (HU10) | UAT / E2E | CA-48: cancelar sin reserva muestra error. | Aprobado |
| RF-07 | Reservas (HU10) | Integración + UAT | CA-49: HTMX devuelve parcial; sin HTMX redirige. | Aprobado |
| RF-07 | Reservas (HU10) | UAT / E2E | CA-50: solo POST y CSRF obligatorio. | Aprobado |
| RF-07 | Reservas (HU10) | UAT / E2E | CA-51: reserva de otro alumno protegida. | Aprobado |
| RF-07 | Reservas (HU10) | Integración / Config | CA-52: concurrencia sin sobreventa. | N/A (SQLite) |
| RF-08 | Asistente IA DeepSeek | UAT / E2E | CA-53: botón flotante y offcanvas HTMX. | Aprobado |
| RF-08 | Asistente IA DeepSeek | UAT / E2E | CA-54: solo alumnos autenticados. | Aprobado |
| RF-08 | Asistente IA DeepSeek | UAT / E2E | CA-55: consulta vacía no llama a la IA. | Aprobado |
| RF-08 | Asistente IA DeepSeek | Integración | CA-56: prompt con perfil y solo activos. | Aprobado |
| RF-08 | Asistente IA DeepSeek | Integración | CA-57: Markdown convertido a HTML. | Aprobado |
| RF-08 | Asistente IA DeepSeek | Integración | CA-58: sin clave muestra aviso y no llama. | Aprobado |
| RF-08 | Asistente IA DeepSeek | Integración | CA-59: error de API controlado. | Aprobado |
| RF-08 | Asistente IA DeepSeek | Integración | CA-60: no crea ni guarda rutinas. | Aprobado |
| RF-08 | Asistente IA DeepSeek | UAT con mock | CA-61: respuesta en español y dentro del catálogo activo. | Aprobado (simulado) |
| CT-01 | Privacidad de datos | UAT / E2E | Cada alumno solo ve sus datos; el admin ve todo. | Aprobado |
| CT-02 | Idioma | UAT / Estática | Interfaz y mensajes en español de Chile. | Aprobado |
| CT-03 | Sin nombre hardcodeado | Estática | Sin "Diego" en plantillas; se usa "tu profesor". | Aprobado |
| CT-04 | Sin CDN | Estática | Assets vendorizados; sin `cdn/unpkg/jsdelivr`. | Aprobado |
| CT-05 | Navegación sin JS | UAT / Estática | Enlaces y logout en HTML del servidor. | Aprobado |
| CT-06 | Responsive | Estática / UAT | Viewport, `student-container` y `mobile-nav`. | Aprobado |
| CT-07 | Sin secretos en Git | Configuración | `.env` y `db.sqlite3` ignorados; sin Supabase. | Aprobado |

---

## 7. Pruebas de aceptación (UAT)

- **Requerimientos aprobados:** 8/8 (RF-01 a RF-08).
- **Criterios CA:** 61 evaluados → **60 aprobados** (CA-01 a CA-51 y CA-53 a CA-61) y **1 N/A** (CA-52).
- **Controles CT:** 7/7 aprobados (CT-01 a CT-07).
- **Sesiones reales simuladas:** `profesor` en `/panel/`, alumnos en `/mi/`, `/mi/reservas/` y `/mi/armar-rutina/`.
- **DeepSeek:** todas las respuestas fueron simuladas con `patch`; no hubo llamada real. CA-61 queda como aprobado simulado, no como validación cualitativa del modelo real.

### Observaciones

1. **CA-52 (N/A):** la concurrencia real no es verificable en SQLite. Requiere una corrida contra PostgreSQL aislado para ejecutar `BookingConcurrencyTests`.
2. **CA-61 (simulado):** se validó el contrato del prompt y el filtrado del catálogo, pero no la calidad de la recomendación del modelo real. No se consumió saldo de DeepSeek.
3. **`seed_demo.py:259`:** única línea de aplicación sin cubrir; es una guarda defensiva para alumnos sin rutina asignada. No es un defecto.
4. **`config/settings.py`:** las ramas de Render y cookies seguras solo se activan en producción; se documentan como no aplicables al entorno local.
5. **Sin fallos funcionales:** no se registraron bugs. El detalle de observaciones y límites está en `evidencias_qa/bugs_detectados.md`.

---

## 8. Artefactos de evidencia

| Archivo | Contenido |
| --- | --- |
| `evidencias_qa/00_mapa_requerimientos.md` | Matriz base con estados actualizados. |
| `evidencias_qa/01_funcionales_unitarias_integracion.md` | Este informe. |
| `evidencias_qa/bugs_detectados.md` | Registro de bugs/observaciones. |
| `evidencias_qa/_baseline_test_output.txt` | Log crudo de la suite inicial (UTF-8). |
| `evidencias_qa/_baseline_coverage.txt` | Reporte de cobertura inicial. |
| `evidencias_qa/_final_test_output.txt` | Log crudo de la suite final. |
| `evidencias_qa/_final_coverage.txt` | Reporte de cobertura final. |
| `qa_tests/` | 96 pruebas automatizadas de esta fase. |

> Los archivos que empiezan con `_` son logs de soporte y están ignorados por Git; el contenido relevante quedó embebido en este informe.
