# Mapa de requerimientos y criterios de aceptación (QA)

**Proyecto:** Gimnasio — PoC de gestión
**Rama:** `qa/testing-evidencias`
**Fecha de corte:** 2026-12-03
**Fuente funcional:** `README.md` (Historias cubiertas) + código de `accounts`, `catalog`, `routines`, `scheduling`.
**Alcance:** HU1, HU2, HU3, HU4, HU5, HU7, HU10 y el Asistente de Rutinas con IA (DeepSeek).
**Fuera de alcance:** pagos/mensualidades (solo marcador), mensajería, notificaciones push, correo transaccional, app móvil nativa.

> **Ejecución QA (2026-12-03):** resultados completos en `evidencias_qa/01_funcionales_unitarias_integracion.md`. Los 8 RF y los 7 controles transversales fueron evaluados; CA-52 queda `N/A` por SQLite y CA-61 se validó con respuesta simulada. La fase de rendimiento y estrés se documenta en `evidencias_qa/02_rendimiento_estres.md`.

> Este documento es la matriz base de QA. No modifica lógica de negocio: solo traza cada historia a requerimientos funcionales (`RF`) y criterios de aceptación (`CA`) verificables. La columna **Estado** refleja el resultado de la ejecución del 2026-12-03.

---

## 1. Verificación del entorno aislado

| Control | Resultado | Evidencia |
| --- | --- | --- |
| `DATABASE_URL` en `.env` | `sqlite:///db.sqlite3` (SQLite local) | Lectura directa de `.env`, línea 9 |
| Referencias a Supabase | No se encontraron en `.env`, `config/settings.py`, `build.sh` ni `compose.yaml` | Búsqueda insensible a mayúsculas |
| Referencias a Render | Solo `RENDER_EXTERNAL_HOSTNAME` opcional en `config/settings.py` (vacío si no se define); no hay URL de Render activa | `config/settings.py` líneas 19-27 |
| `.env` versionado | No: está en `.gitignore` | `.gitignore` |
| `DEBUG` | `True` (solo local) | `.env` |
| Base de datos local | `db.sqlite3` en la raíz, ignorada por Git | `.gitignore` |
| Herramientas de QA | `coverage`, `faker`, `locust` en `[dependency-groups].dev` | `pyproject.toml` |
| Lint | `uv run ruff check .` → `All checks passed!` | Ejecución local |

**Observación de seguridad:** `.env` contiene una `DEEPSEEK_API_KEY` con formato de clave real. No se versiona, pero se recomienda rotarla antes de publicar el repositorio y usar una clave exclusiva para QA.

---

## 2. Resumen de requerimientos funcionales

| RF | Historia | Módulo principal | Archivos de referencia |
| --- | --- | --- | --- |
| RF-01 | HU1 — Acceso por rol | `accounts` | `views.py`, `decorators.py`, `urls.py` |
| RF-02 | HU2 — Gestión de alumnos | `accounts` | `views.py`, `forms.py`, `services.py`, `models.py` |
| RF-03 | HU3 — Catálogo de ejercicios | `catalog` | `models.py`, `views.py`, `forms.py`; `routines/forms.py` |
| RF-04 | HU4 — Rutinas asignadas | `routines` | `models.py`, `services.py`, `accounts/views.py` |
| RF-05 | HU5 — Rutina propia | `routines` | `accounts/views.py`, `routines/forms.py`, `services.py` |
| RF-06 | HU7 — Horarios | `scheduling` | `models.py`, `views.py`, `forms.py` |
| RF-07 | HU10 — Reservas | `scheduling` | `services.py`, `models.py`, `accounts/views.py` |
| RF-08 | Asistente IA DeepSeek | `routines` | `services.py`, `views.py`, `accounts/urls.py` |

Convención de identificadores: `RF-XX` requerimiento funcional, `CA-YY` criterio de aceptación. Los CA son acumulativos y no se reutilizan entre RF.

---

## 3. RF-01 — Acceso por rol (HU1)

**Descripción:** inicio y cierre de sesión con redirección según rol. El administrador (entrenador) entra al panel `/panel/`; el alumno entra al área móvil `/mi/`.

**Referencias:** `RoleBasedLoginView`, `home_redirect`, `PanelHomeView`, `StudentHomeView`, `role_required` / `admin_required` / `student_required`.

| CA | Criterio de aceptación | Verificación | Evidencia esperada | Estado |
| --- | --- | --- | --- | --- |
| CA-01 | Un usuario `admin` que inicia sesión es redirigido a `/panel/` y ve el panel del entrenador. | Login manual con usuario `profesor`. | Captura de URL y panel. | OK |
| CA-02 | Un usuario `student` que inicia sesión es redirigido a `/mi/` y ve el área del alumno. | Login manual con un alumno de `seed_demo`. | Captura de URL y vista móvil. | OK |
| CA-03 | Un visitante anónimo que abre `/`, `/panel/` o `/mi/` es enviado a `/login/`. | Navegación en incógnito. | Captura de redirección. | OK |
| CA-04 | Un alumno autenticado que abre una URL `/panel/...` recibe `403 Forbidden` (no ve datos del panel). | Navegación directa a `/panel/alumnos/`. | Captura del 403. | OK |
| CA-05 | Un admin autenticado que abre una URL `/mi/...` recibe `403 Forbidden`. | Navegación directa a `/mi/reservas/`. | Captura del 403. | OK |
| CA-06 | El cierre de sesión invalida la sesión y redirige a `/login/`; luego `/panel/` vuelve a exigir credenciales. | Logout y reintento de acceso. | Captura del flujo. | OK |
| CA-07 | Credenciales inválidas muestran un error en español y no crean sesión. | Login con contraseña incorrecta. | Captura del mensaje. | OK |

---

## 4. RF-02 — Gestión de alumnos (HU2)

**Descripción:** el entrenador lista, busca, crea y consulta alumnos, incluyendo su perfil y pestañas de rutina, historial, pagos (marcador) y bitácora.

**Referencias:** `panel_student_list`, `panel_student_create`, `panel_student_detail`, `panel_student_routine`, `panel_student_history`, `panel_student_payments`, `AdminCreateStudentForm`, `create_student_account`.

| CA | Criterio de aceptación | Verificación | Evidencia esperada | Estado |
| --- | --- | --- | --- | --- |
| CA-08 | El listado `/panel/alumnos/` muestra únicamente usuarios con rol `student` y no incluye al admin. | Comparar con usuarios de `seed_demo`. | Captura del listado. | OK |
| CA-09 | La búsqueda `?q=` filtra por nombre o apellido, de forma parcial y sin distinguir mayúsculas; sin coincidencias muestra un estado vacío comprensible. | Buscar `ana`, `ANA`, `Pérez`, texto inexistente. | Capturas de cada caso. | OK |
| CA-10 | La creación exige usuario, nombre y apellido; la contraseña se valida con los validadores de Django (mínimo 8 caracteres); correo, teléfono, objetivo y lesiones son opcionales. | Enviar formulario vacío y con contraseña débil. | Captura de errores en español. | OK |
| CA-11 | Un nombre de usuario duplicado (sin distinguir mayúsculas) se rechaza con "Ya existe una cuenta con ese nombre de usuario." | Crear `profesor` o un alumno existente. | Captura del error. | OK |
| CA-12 | Al crear un alumno se genera `User(role=student)` + `StudentProfile`, se registra la actividad `account_created` y se redirige al detalle. | Crear alumno y revisar historial/actividad. | Captura del detalle y del registro. | OK |
| CA-13 | El detalle del alumno muestra sus datos y perfil, y permite navegar a las pestañas Rutina, Historial, Pagos y Bitácora. | Recorrer las pestañas. | Capturas por pestaña. | OK |
| CA-14 | Un alumno no puede abrir el detalle de otro alumno ni las pestañas del panel (recibe 403). | Autenticado como alumno, abrir `/panel/alumnos/<pk>/`. | Captura del 403. | OK |

---

## 5. RF-03 — Catálogo de ejercicios (HU3)

**Descripción:** el entrenador crea, edita, activa y desactiva ejercicios. Los ejercicios inactivos no se ofrecen en rutinas nuevas, pero permanecen en el historial.

**Referencias:** `Exercise` (`is_active`, `activate()`, `deactivate()`), `exercise_list`, `exercise_create`, `exercise_update`, `exercise_activate`, `exercise_deactivate`; filtro `Q(is_active=True)` en `RoutineItemForm`.

| CA | Criterio de aceptación | Verificación | Evidencia esperada | Estado |
| --- | --- | --- | --- | --- |
| CA-15 | El listado `/panel/catalogo/` muestra ejercicios activos e inactivos, con búsqueda por nombre. | Buscar un ejercicio existente y uno inexistente. | Capturas del listado filtrado. | OK |
| CA-16 | La creación exige nombre (mensaje "El nombre del ejercicio es obligatorio." si falta), acepta descripción opcional y crea el ejercicio activo por defecto. | Enviar formulario sin nombre y luego con datos válidos. | Capturas de error y de éxito. | OK |
| CA-17 | La edición permite cambiar nombre y descripción, exige nombre y no altera el estado activo/inactivo. | Editar un ejercicio activo e inactivo. | Capturas de antes/después. | OK |
| CA-18 | Un ejercicio desactivado deja de aparecer en el selector de rutinas nuevas, pero sigue visible en el catálogo y en rutinas/bitácoras históricas. | Desactivar un ejercicio y abrir el formulario de rutina. | Captura del selector sin el ejercicio y del historial con él. | OK |
| CA-19 | Un ejercicio reactivado vuelve a estar disponible en el selector de rutinas nuevas. | Reactivar y abrir el formulario. | Captura del selector. | OK |
| CA-20 | Al editar una rutina que ya contiene un ejercicio ahora inactivo, dicho ejercicio sigue mostrándose seleccionado (el queryset incluye el ejercicio actual). | Desactivar un ejercicio usado y editar esa rutina. | Captura del formulario. | OK |
| CA-21 | Un alumno no puede acceder a `/panel/catalogo/` (403). | Navegación directa como alumno. | Captura del 403. | OK |
| CA-22 | Las acciones de activar/desactivar solo aceptan `POST` (un `GET` responde 405). | Invocar la URL por GET. | Captura del 405. | OK |

---

## 6. RF-04 — Rutinas asignadas (HU4)

**Descripción:** el entrenador asigna y versiona la rutina de un alumno. El alumno ve su rutina vigente en tarjetas. Editar crea una nueva versión y depreca la anterior.

**Referencias:** `Routine` (`kind=assigned`, `is_current`, `replaces`), `RoutineItem`, `create_routine_version`, `panel_student_routine`, `student_routine`, `RoutineItemFormSet`.

| CA | Criterio de aceptación | Verificación | Evidencia esperada | Estado |
| --- | --- | --- | --- | --- |
| CA-23 | El entrenador puede asignar una rutina desde el detalle del alumno con notas opcionales, al menos un ejercicio, `sets >= 1` y carga obligatoria. | Guardar formulario vacío y luego completo. | Capturas de errores y de éxito. | OK |
| CA-24 | Guardar crea `Routine(kind=assigned, is_current=True, replaces=<anterior>)`, marca la anterior como no vigente y lo hace dentro de `transaction.atomic()`. | Revisar BD/ORM tras dos guardados. | Captura de versión 1 y 2 con `replaces`. | OK |
| CA-25 | El alumno ve su rutina asignada vigente en `/mi/routine/` con tarjetas por ejercicio (nombre, series, carga y notas). | Login como alumno con rutina asignada. | Captura de la vista. | OK |
| CA-26 | Si el alumno no tiene rutina vigente, la vista muestra un estado vacío sin error 500. | Alumno recién creado sin rutina. | Captura del estado vacío. | OK |
| CA-27 | Las versiones anteriores se conservan en el historial y el alumno solo ve la vigente. | Asignar dos versiones y revisar historial del panel. | Captura del historial. | OK |
| CA-28 | Un alumno no puede asignar ni editar rutinas de otros (403); solo el admin accede a `/panel/alumnos/<pk>/rutina/`. | Navegación directa como alumno. | Captura del 403. | OK |

---

## 7. RF-05 — Rutina propia (HU5)

**Descripción:** el alumno arma su propia rutina con ejercicios activos y conserva el historial de versiones, sin afectar la rutina asignada por el entrenador.

**Referencias:** `student_routine_build`, `create_routine_version(kind=Routine.Kind.SELF)`, `RoutineItemForm`, `BaseRoutineItemFormSet`.

| CA | Criterio de aceptación | Verificación | Evidencia esperada | Estado |
| --- | --- | --- | --- | --- |
| CA-29 | Un alumno autenticado accede a `/mi/armar-rutina/` y ve el formulario de rutina propia. | Login como alumno. | Captura de la vista. | OK |
| CA-30 | Guardar crea o versiona `Routine(kind=self, is_current=True)`, deja la versión anterior como no vigente y registra la actividad `routine_self_created`. | Guardar dos veces y revisar BD/actividad. | Captura de versiones y del registro. | OK |
| CA-31 | Solo se ofrecen ejercicios activos; se exige al menos un ejercicio, `sets >= 1` y carga obligatoria. | Formulario vacío y con ejercicio inactivo. | Capturas de errores y del selector. | OK |
| CA-32 | El historial de rutinas propias se conserva y es visible para el entrenador en la pestaña Historial del alumno. | Crear dos versiones y abrir el historial. | Captura del historial. | OK |
| CA-33 | Crear o versionar la rutina propia no modifica ni reemplaza la rutina asignada por el entrenador. | Comparar ambas rutinas antes/después. | Captura de `/mi/routine/` y de la rutina propia. | OK |
| CA-34 | Un alumno no puede ver ni modificar la rutina propia de otro alumno (no existe endpoint con `pk`; se valida por sesión). | Intentar manipular parámetros/URL. | Captura del comportamiento. | OK |

---

## 8. RF-06 — Horarios (HU7)

**Descripción:** el admin ve los próximos bloques agrupados por fecha, crea y edita bloques, y los cierra o reabre con advertencia de alumnos afectados.

**Referencias:** `TimeBlock` (`capacity` por defecto 6, `is_open`, `clean()`), `time_block_list`, `time_block_create`, `time_block_update`, `time_block_close`, `time_block_reopen`, `TimeBlockForm`.

| CA | Criterio de aceptación | Verificación | Evidencia esperada | Estado |
| --- | --- | --- | --- | --- |
| CA-35 | El admin ve solo bloques con fecha mayor o igual a hoy, agrupados por fecha y ordenados por hora de inicio. | Revisar listado con bloques pasados y futuros. | Captura del listado. | OK |
| CA-36 | Crear un bloque exige fecha, hora de inicio y hora de término; la capacidad por defecto es 6 y el mínimo es 1. | Enviar formulario vacío y con capacidad 0. | Capturas de errores. | OK |
| CA-37 | Si la hora de término es menor o igual a la de inicio, se rechaza con "La hora de término debe ser posterior a la hora de inicio." | Crear bloque 10:00–09:00. | Captura del error. | OK |
| CA-38 | Editar un bloque actualiza sus datos y conserva las reservas existentes. | Editar hora/capacidad de un bloque con reservas. | Captura del bloque y sus reservas. | OK |
| CA-39 | Cerrar un bloque muestra primero la advertencia con los alumnos afectados; al confirmar, `is_open=False` y el bloque deja de aceptar reservas. | Cerrar bloque con y sin reservas. | Capturas de la advertencia y del estado cerrado. | OK |
| CA-40 | Reabrir un bloque lo deja `is_open=True` y vuelve a aparecer para reservas del alumno. | Reabrir y revisar `/mi/reservas/`. | Capturas de ambos estados. | OK |
| CA-41 | Un alumno no accede a `/panel/horarios/` ni a crear/editar/cerrar/reabrir bloques (403). | Navegación directa como alumno. | Captura del 403. | OK |

---

## 9. RF-07 — Reservas (HU10)

**Descripción:** el alumno ve bloques abiertos, cupos restantes y su estado; reserva o cancela con actualización HTMX de la tarjeta. Los cupos se calculan siempre como `capacity - reservas activas` y nunca se almacenan contadores.

**Referencias:** `Reservation` (constraint único activo por alumno/bloque), `book_block`, `cancel_reservation`, `student_reservations`, `student_book_block`, `student_cancel_reservation`, `TimeBlock.spots_left`.

| CA | Criterio de aceptación | Verificación | Evidencia esperada | Estado |
| --- | --- | --- | --- | --- |
| CA-42 | El alumno ve solo bloques abiertos con fecha mayor o igual a hoy, agrupados por día, con cupos restantes y su estado (disponible / reservado / lleno). | Revisar `/mi/reservas/` con distintos bloques. | Captura del listado. | OK |
| CA-43 | Reservar crea una `Reservation` activa y descuenta un cupo calculado como `capacity - activas`. | Reservar y recargar la tarjeta. | Captura antes/después del cupo. | OK |
| CA-44 | Una segunda reserva del mismo alumno en el mismo bloque se rechaza con "Ya tienes una reserva en este bloque." y no crea otro registro. | Reservar dos veces. | Captura del mensaje y conteo en BD. | OK |
| CA-45 | Un bloque lleno rechaza la reserva con "Sin disponibilidad para este horario." y no crea registro. | Llenar un bloque y reservar. | Captura del mensaje. | OK |
| CA-46 | Un bloque cerrado rechaza la reserva con "Este bloque ya está cerrado." | Reservar un bloque cerrado (petición directa). | Captura del mensaje. | OK |
| CA-47 | Cancelar marca `cancelled_at`, libera el cupo y permite volver a reservar. | Cancelar y volver a reservar. | Capturas del ciclo completo. | OK |
| CA-48 | Cancelar sin reserva activa devuelve "No tienes una reserva activa en este bloque." | Cancelar un bloque no reservado. | Captura del mensaje. | OK |
| CA-49 | Con HTMX, reservar/cancelar devuelve solo la tarjeta actualizada (200, sin layout completo); sin HTMX redirige con mensaje. | Repetir con y sin cabecera `HX-Request`. | Capturas y respuesta HTTP. | OK |
| CA-50 | Los endpoints de reservar/cancelar solo aceptan `POST` y exigen CSRF (GET → 405; POST sin token → 403). | Invocar por GET y sin token. | Capturas de ambos rechazos. | OK |
| CA-51 | Un alumno no puede ver ni cancelar reservas de otro alumno (403/404). | Manipular `pk` de bloque/reserva con otra sesión. | Captura del rechazo. | OK |
| CA-52 | Concurrencia: con capacidad `N`, `N+1` reservas simultáneas no sobrevenden. **Solo válido en PostgreSQL**; en SQLite `select_for_update()` no bloquea y la prueba se documenta como no aplicable. | Prueba de carga con Locust contra Postgres. | Reporte de Locust y conteo final; en SQLite, `02_rendimiento_estres.md` §7.6. | N/A (SQLite) |

> **Nota de entorno:** al usar `sqlite:///db.sqlite3`, CA-52 debe marcarse `N/A (SQLite)` o ejecutarse en un entorno PostgreSQL aislado. El resto de criterios sí es verificable en SQLite. En la prueba de estrés del 2026-12-03, 12 reservas simultáneas sobre un bloque de capacidad 6 dejaron 1 reserva y 11 errores `database is locked`: no hubo sobreventa, pero el motor rechaza escrituras concurrentes.

---

## 10. RF-08 — Asistente de Rutinas con IA (DeepSeek)

**Descripción:** en `/mi/armar-rutina/` el alumno abre un chat flotante y pide recomendaciones. El asistente recibe su perfil (objetivo, peso, altura, lesiones), solo puede recomendar ejercicios activos del catálogo y responde en español de Chile.

**Referencias:** `get_ai_routine_advice`, `ai_chat_view`, `DEEPSEEK_API_KEY`, `student_ai_chat`, plantilla `routines/partials/chat_bubble.html`.

| CA | Criterio de aceptación | Verificación | Evidencia esperada | Estado |
| --- | --- | --- | --- | --- |
| CA-53 | El botón flotante "Asistente" abre un panel lateral (offcanvas) y el formulario se envía por HTMX a `student_ai_chat` sin recargar la página. | Abrir el chat en `/mi/armar-rutina/`. | Captura del panel y de la petición HTMX. | OK |
| CA-54 | Solo un alumno autenticado puede usar el endpoint; admin o anónimo reciben 403/redirección. | Llamar el endpoint con distintas sesiones. | Capturas de rechazo. | OK |
| CA-55 | Una consulta vacía responde "Escribe una consulta para el asistente." sin llamar a la API externa. | Enviar mensaje vacío. | Captura del mensaje. | OK |
| CA-56 | El prompt del sistema incluye el perfil del alumno y **solo** la lista de ejercicios activos del catálogo. | Inspeccionar/loguear el prompt en un entorno controlado o test unitario del servicio. | Evidencia del prompt y test. | OK |
| CA-57 | La respuesta en Markdown se convierte a HTML y se agrega al historial del chat. | Enviar una consulta con respuesta real. | Captura de la respuesta renderizada. | OK |
| CA-58 | Sin `DEEPSEEK_API_KEY`, el chat responde "El asistente no está configurado. Avisa a tu profesor." y no realiza llamada externa. | Ejecutar con la variable vacía. | Captura del mensaje. | OK |
| CA-59 | Ante un error de la API, se muestra un mensaje genérico en español y la vista no falla con 500. | Simular error de red/clave inválida. | Captura del mensaje. | OK |
| CA-60 | El asistente no crea ni guarda rutinas: tras la consulta no aparecen nuevas `Routine` ni `RoutineItem`. | Contar registros antes/después. | Captura del conteo. | OK |
| CA-61 | La recomendación se entrega en español de Chile y no incluye ejercicios fuera del catálogo activo (validación cualitativa con casos de lesión/equipo). | 3 consultas con perfiles distintos. | Transcripciones y análisis. | OK (simulado) |

---

## 11. Requisitos transversales (verificación de soporte)

| ID | Control | Criterio | Estado |
| --- | --- | --- | --- |
| CT-01 | Privacidad de datos | Un alumno solo ve sus propios datos (rutina, reservas, perfil); el admin ve todo. | OK |
| CT-02 | Idioma | Todo texto de interfaz, error y etiqueta está en español (Chile). | OK |
| CT-03 | Sin nombre hardcodeado | Ninguna plantilla o vista menciona el nombre del entrenador; se usa "tu profesor"/"tu entrenador". | OK |
| CT-04 | Sin CDN | Bootstrap, HTMX y JS están vendorizados en `static/`; no hay URLs externas de CDN. | OK |
| CT-05 | Navegación sin JS | Login, panel, listados y reservas funcionan con JavaScript deshabilitado (HTMX solo mejora). | OK |
| CT-06 | Responsive | Las vistas del alumno son usables en viewport móvil (360–430 px). | OK |
| CT-07 | Sin secretos en Git | `.env` y `db.sqlite3` no están versionados. | OK |

---

## 12. Convención de evidencias

Guardar cada evidencia dentro de `evidencias_qa/` con esta estructura sugerida:

```
evidencias_qa/
  00_mapa_requerimientos.md
  RF-01/
    CA-01_login_admin.png
    CA-01_login_admin.txt
  RF-07/
    CA-52_locust_reporte.html
```

Reglas:

- Nombrar archivos como `CA-<número>_<descripcion_corta>.<ext>`.
- Para capturas, incluir fecha/hora visible y la URL en pantalla.
- Para respuestas HTTP, adjuntar `.txt` o `.har` con código de estado y cuerpo relevante.
- Las evidencias temporales (`*.png`, `*.html`, `*.csv`, `*.har`, reportes de Locust) quedan ignoradas por Git; solo se versiona este mapa.
- Registrar en la columna **Estado**: `OK`, `OK (simulado)`, `Falla`, `Bloqueado` o `N/A`, y abrir un issue por cada `Falla`.

---

## 13. Riesgos y supuestos

1. **SQLite vs PostgreSQL:** el motor local no aplica `select_for_update()`. La validación de concurrencia (CA-52) requiere PostgreSQL; en SQLite se documenta como no aplicable.
2. **Clave DeepSeek:** sin clave válida, RF-08 solo puede validarse en su rama de error (CA-58); las respuestas reales (CA-57, CA-61) requieren una clave de QA y consumo de API.
3. **Numeración de HU:** el README cubre HU1, HU2, HU3, HU4, HU5, HU7 y HU10; HU6, HU8 y HU9 no están definidas en el repositorio y quedan fuera de esta matriz.
4. **Pagos:** la pestaña de pagos es un marcador sin lógica; no se generan CA funcionales para ella.
5. **Bitácora:** aunque no es una HU listada, se incluye como soporte de RF-02/RF-04 (pestaña Historial); no se abre un RF propio para no ampliar el alcance.
