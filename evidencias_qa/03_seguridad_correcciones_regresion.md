# Fase 4 — Auditoría de seguridad, correcciones y regresión final

**Proyecto:** Gimnasio — PoC de gestión (Django 5.2 LTS)
**Rama:** `qa/testing-evidencias`
**Commit base de la fase:** `5b6c508` (`qa: add performance and stress testing evidence`)
**Fecha de ejecución:** 2026-12-03
**Entorno de esta fase:** Linux, Python 3.14 (resuelto por `uv`), Django 5.2, SQLite local, PostgreSQL no utilizado
**Base de datos:** `sqlite:///db.sqlite3` (archivo local)

> **Declaración de aislamiento.** Toda la fase se ejecutó contra el archivo local
> `db.sqlite3`. No se abrió conexión a Supabase, Render ni `api.deepseek.com`.
> `DEEPSEEK_API_KEY` se mantuvo vacía en `.env` y, además, `config.settings`
> la fuerza a `""` cuando corre la suite de pruebas (`config/settings.py:37-39`),
> por lo que **no se consumió saldo real**. Al finalizar se restauró la base con
> `uv run python manage.py seed_demo`.

---

## 1. Resumen ejecutivo

| Resultado | Valor |
| --- | --- |
| Suite OWASP ejecutada | **25 pruebas**, 25 OK, 0 fallos (`qa_tests/test_security_owasp.py`) |
| Vulnerabilidad XSS real detectada | **Sí**: `python-markdown` permitía HTML crudo y el chat IA lo renderizaba con `|safe` |
| Vulnerabilidad XSS detectada | Mitigada con `render_ai_markdown()` (escape previo + bloqueo de esquemas peligrosos) |
| Hallazgos de inyección SQL | **0** (ORM parametrizado; no hay SQL crudo en el código de aplicación) |
| Hallazgos de control de acceso / IDOR | **0** en las rutas y flujos probados |
| Hallazgos de CSRF | **0**; POST/HTMX sin token devuelve 403 |
| Secretos hardcodeados | **0**; `SECRET_KEY` y `DEEPSEEK_API_KEY` se leen del entorno |
| OBS-07 (respuesta de 4,85 MB) | **Corregido**: `/panel/alumnos/` con 100k filas pasó de **4.853.939 B a 15.761 B** (−99,68 %) |
| OBS-06 (resiliencia SQLite) | **Corregido**: `OPTIONS["timeout"] = 20` solo para SQLite local |
| Suite completa de regresión | **286 pruebas**, 285 OK, **0 fallos**, 1 omitida (SELECT FOR UPDATE no soportado por SQLite) |
| Cobertura final | **98,93 %** (3.722 sentencias, 40 sin cubrir; `coverage` redondea a 99 %) |
| `ruff check` / `ruff format` | Sin errores / sin cambios pendientes |
| Base restaurada | `seed_demo`: 5 alumnos, 16 ejercicios, 4 rutinas, 5 bloques, 9 reservas |

**Conclusión:** el sistema queda estable y sin regresiones. La única brecha real
encontrada fue el paso de HTML crudo desde `python-markdown` hacia el chat de IA;
fue reportada y corregida en esta misma fase. La paginación elimina la respuesta
gigante de OBS-07 y el `timeout` de SQLite reduce los fallos por bloqueo en
desarrollo local, sin tocar PostgreSQL ni los servicios remotos.

---

## 2. Metodología y comandos de ejecución

```text
# Entorno aislado (DEEPSEEK_API_KEY="" en .env y DATABASE_URL=sqlite:///db.sqlite3)
uv run python manage.py migrate
uv run python manage.py seed_demo

# Suite OWASP
uv run python manage.py test qa_tests.test_security_owasp -v 2

# Calidad de código
uv run ruff check . --fix
uv run ruff format .

# Regresión completa + cobertura
uv run coverage run manage.py test
uv run coverage report -m

# Medición de rendimiento (settings_perf fuerza DEEPSEEK_API_KEY="")
uv run python evidencias_qa/seed_rendimiento.py --total 10000
uv run python evidencias_qa/measure_performance.py --label after_10k
uv run python evidencias_qa/seed_rendimiento.py --total 100000
uv run python evidencias_qa/measure_performance.py --label after_100k

# Restauración final
uv run python manage.py seed_demo
```

Los scripts de rendimiento incluyen guardas que abortan si el motor no es el
SQLite local o si `settings.DEEPSEEK_API_KEY` no está vacía
(`evidencias_qa/seed_rendimiento.py`, `evidencias_qa/measure_performance.py`).

---

## 3. Pruebas de seguridad automatizadas (OWASP Top 10)

Archivo: `qa_tests/test_security_owasp.py` (25 pruebas).
Resultado real: `Ran 25 tests ... OK` (0 fallos).

| Clase | Pruebas | Cobertura funcional |
| --- | ---: | --- |
| `InjectionTests` | 6 | SQLi y caracteres especiales en buscadores; IDs inyectados en rutina y reservas |
| `XSSMarkdownTests` | 3 | XSS almacenado en plantillas y XSS en el flujo Markdown → HTML del chat IA |
| `AccessControlTests` | 6 | Rol student contra rutas admin, IDOR entre alumnos, métodos/roles del chat IA, anónimos |
| `CsrfAndConfigurationTests` | 10 | CSRF en POST/HTMX, secretos por entorno, cookies, cabeceras, timeout SQLite, PBKDF2 |

### 3.1 A03 — Inyección SQL (SQLi)

**Payloads probados** (`InjectionTests`, `qa_tests/test_security_owasp.py:53-179`):

- `' OR 1=1 --`
- `" OR "1"="1`
- `'; DROP TABLE accounts_user; --`
- `1' UNION SELECT username, password FROM accounts_user --`
- Caracteres especiales: `%`, `_`, `\`, `\x00`, `';--`, `<script>alert(1)</script>`, `<img src=x onerror=alert(1)>`

**Vectores probados:**

| Vector | Ruta / flujo | Resultado |
| --- | --- | --- |
| Buscador de alumnos | `GET /panel/alumnos/?q=...` | 200, 0 filas, sin alterar el conteo de usuarios |
| Buscador de ejercicios | `GET /panel/catalogo/?q=...` | 200, 0 filas, sin alterar el catálogo |
| Formulario de rutina | `POST /mi/armar-rutina/` con `exercise=1 OR 1=1` y `sets=3; DROP TABLE...` | El formset rechaza ambos campos; no se crea rutina |
| Reservas | `POST /mi/reservas/<id>/reservar/` con ID malformado o inexistente | 404; no se crea reserva |

**Evidencia técnica:** no existe SQL crudo en el código de aplicación
(`.raw()`, `.extra()`, `RawSQL`, `cursor().execute()` no aparecen en
`accounts/`, `catalog/`, `routines/`, `scheduling/` ni `config/`). Los filtros
usan el ORM parametrizado (`accounts/views.py:91-93`,
`catalog/views.py:16-19`). Los IDs de ruta se validan con `<int:pk>`
(`accounts/urls.py:28-86`) y los formularios usan `ModelChoiceField`
(`routines/forms.py:26-36`).

**Estado:** mitigado / sin hallazgo.

### 3.2 A03 — Cross-Site Scripting (XSS)

#### 3.2.1 Escape automático en plantillas

Django autoescapa las variables `{{ ... }}` por defecto. Se verificó con un
nombre de alumno malicioso almacenado en base de datos
(`XSSMarkdownTests.test_stored_student_name_is_escaped_in_the_admin_list`):
`<script>alert(1)</script>` se muestra como
`&lt;script&gt;alert(1)&lt;/script&gt;` en `/panel/alumnos/`.

#### 3.2.2 Vulnerabilidad detectada antes de corregir: HTML crudo en el chat IA

**Flujo anterior:**

```python
# routines/views.py (versión previa a esta fase)
"advice": markdown.markdown(advice)
```

```django
{# templates/routines/partials/chat_bubble.html:12 #}
<div class="ai-chat-markdown mb-0">{{ advice|safe }}</div>
```

`python-markdown` **no sanitiza HTML**: deja pasar las etiquetas crudas. Sonda
ejecutada sobre la librería antes de aplicar la mitigación:

```text
markdown.markdown('<script>alert(1)</script>')
  -> <script>alert(1)</script>
markdown.markdown('<img src=x onerror=alert(1)>')
  -> <p><img src=x onerror=alert(1)></p>
markdown.markdown('[x](javascript:alert(1))')
  -> <p><a href="javascript:alert(1)">x</a></p>
```

Como el resultado se renderizaba con `|safe`, una respuesta del asistente IA
comprometida (o manipulada por prompt injection) podía ejecutar JavaScript en el
navegador del alumno. **Vulnerabilidad reportada como detectada antes de la
corrección.**

**Mitigación aplicada:** `routines/services.py:16-38`

- Se escapa el texto antes de pasarlo por Markdown:
  `html.escape(text, quote=False)` → `<` y `&` quedan como entidades.
- Se renderiza Markdown sobre el texto ya escapado (`routines/services.py:36-37`).
- Se inspeccionan los atributos `href`/`src` generados y se neutralizan esquemas
  peligrosos (`javascript:`, `data:`, `vbscript:`, URLs protocol-relative `//`),
  dejando `href="#"` (`routines/services.py:20-26`).
- El chat sigue usando `{{ advice|safe }}`, pero ahora recibe HTML ya saneado
  (`routines/views.py:58`).

**Pruebas de regresión XSS:**

- `qa_tests/test_security_owasp.py:181-241`: `<script>alert(1)</script>`,
  `<img src=x onerror=alert(1)>`, `[haz clic](javascript:alert(1))` y
  `![imagen](javascript:alert(1))` no aparecen crudos en la respuesta del chat.
- `routines/tests.py:609-654`: se preserva Markdown seguro (`**Fuerza**`,
  listas, enlaces `https://`), se escapa HTML crudo, se neutralizan
  `JaVaScRiPt:`, `data:` y `//host`, y se mantienen enlaces seguros.

**Estado:** detectado y mitigado.

### 3.3 A01 — Broken Access Control e IDOR

**Separación de roles:**

- `User.Role` con `admin` y `student` (`accounts/models.py:5-13`).
- Decoradores `admin_required` / `student_required`
  (`accounts/decorators.py:9-26`) basados en `login_required` + `PermissionDenied`.
- Mixins equivalentes para vistas de clase (`accounts/mixins.py:7-23`).

**Rutas administrativas protegidas con `@admin_required`:**

- Panel y alumnos: `accounts/views.py:85,113,138,153,215,239`
- Catálogo (listar, crear, editar, activar, desactivar): `catalog/views.py:14,37,58,81,93`
- Horarios (listar, crear, editar, cerrar, reabrir): `scheduling/views.py:15,39,59,79,100`

**Rutas de alumno protegidas con `@student_required`:**

- Rutina, armado de rutina, reservas, reservar y cancelar:
  `accounts/views.py:249,262,323,381,407`
- Chat IA: `routines/views.py:22-24`

**Pruebas:**

| Escenario | Resultado esperado | Resultado real |
| --- | --- | --- |
| Student GET a `/panel/`, alumnos, detalle, rutina, historial, pagos, bitácora, catálogo, horarios | 403 | 403 en todas |
| Student POST a crear/editar ejercicio, activar/desactivar, crear/editar/cerrar/reabrir bloque, crear alumno, asignar rutina | 403 | 403 en todos; datos sin cambios |
| Admin GET a `/mi/` y `/mi/reservas/` | 403 | 403 |
| Anónimo GET a panel, alumnos, `/mi/`, reservas | 302 a login | 302 + `Location` de login |
| Student intenta leer rutina/detalle de otro alumno | 403 / sin datos del otro | 403 y la rutina propia no expone datos de Bruno |
| Student intenta cancelar reserva de otro alumno (HTMX) | No modifica la reserva ajena | Mensaje "No tienes una reserva activa"; reserva de Bruno intacta |
| `ai_chat_view` con GET | 405 | 405 (`@require_POST`) |
| `ai_chat_view` con admin | 403 | 403 |
| `ai_chat_view` anónimo GET/POST | 302 a login | 302 |

**Aislamiento de datos por alumno:** las vistas de alumno consultan siempre
`request.user` y nunca un `pk` de otro alumno
(`accounts/views.py:252,265,273-274,338,388,414`). El detalle administrativo
filtra explícitamente `role=User.Role.STUDENT`
(`accounts/views.py:61-66`). No hay rutas de alumno que reciban el ID de otro
alumno como parámetro.

**Estado:** mitigado / sin hallazgo en los flujos probados.

### 3.4 A05 — Security Misconfiguration y CSRF

| Control | Evidencia | Resultado |
| --- | --- | --- |
| `CsrfViewMiddleware` activo | `config/settings.py:59` | Activo |
| Token en formularios | `templates/accounts/login.html:18`, `templates/student/_time_block_card.html:32,43`, `templates/catalog/exercise_form.html:20`, `templates/routines/workout_log_form.html:31`, `templates/scheduling/time_block_close.html:44` | Presente |
| POST/HTMX sin token | `CsrfAndConfigurationTests.test_post_without_csrf_token_is_rejected` | 403 (normal y HTMX); no se crea reserva |
| POST con token | `test_post_with_csrf_token_succeeds` | 200; reserva creada |
| Formulario admin sin token | `test_admin_forms_require_csrf_token` | 403; el ejercicio no se crea |
| `SECRET_KEY` desde entorno | `config/settings.py:16`; prueba `test_secrets_are_read_from_the_environment` | Sin valor hardcodeado |
| `DEEPSEEK_API_KEY` desde entorno | `config/settings.py:35` | Sin valor hardcodeado |
| Clave IA vacía en pruebas | `config/settings.py:37-39` | `settings.DEEPSEEK_API_KEY == ""` |
| `.env` y `db.sqlite3` fuera de Git | `.gitignore:2,6` | Ignorados |
| Cookies de sesión | `SESSION_COOKIE_HTTPONLY` por defecto de Django; `SESSION_COOKIE_SECURE`/`CSRF_COOKIE_SECURE` cuando `DEBUG=False` (`config/settings.py:31-33`) | `HttpOnly=True`, `SameSite=Lax`; `Secure` según entorno |
| Cabeceras | `SecurityMiddleware` (`config/settings.py:55`), `XFrameOptionsMiddleware` (`:62`) | `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff` |
| Proxy TLS | `SECURE_PROXY_SSL_HEADER` (`config/settings.py:29`) | Configurado para Render/HTTPS |
| Secretos hardcodeados | Búsqueda `sk-...`, `SECRET_KEY="..."` en el repo | Solo claves falsas en tests (`qa-fake-key`, `test-key`) |

**Nota:** `DEBUG=True` en el `.env` local es intencional para desarrollo. En
producción debe estar en `False`; con eso se activan cookies `Secure` y los
controles de `SecurityMiddleware`.

**Estado:** mitigado / sin hallazgo.

### 3.5 Tabla consolidada OWASP

| Vulnerabilidad | Estado | Evidencia | Mitigación |
| --- | --- | --- | --- |
| A03 SQL Injection en buscadores y filtros | Mitigado | `InjectionTests` (6 pruebas); 200/0 filas con payloads SQLi; sin SQL crudo en el código | ORM parametrizado, validación `<int:pk>`, `ModelChoiceField`, tests de regresión |
| A03 XSS almacenado en plantillas | Mitigado | `test_stored_student_name_is_escaped_in_the_admin_list` | Autoescape de Django; no se usa `|safe` en datos de usuario |
| A03 XSS en Markdown → HTML del chat IA (HTML crudo) | **Detectado y mitigado** | Sonda: `markdown.markdown('<script>...')` devolvía `<script>...`; `chat_bubble.html:12` usaba `|safe` | `render_ai_markdown()`: `html.escape()` antes de Markdown + saneo de `href`/`src` (`routines/services.py:16-38`) |
| A03 XSS por enlaces `javascript:` / `data:` / `//host` | Mitigado | `test_javascript_links_are_neutralized`, `test_obfuscated_and_dangerous_url_schemes_are_neutralized` | Lista blanca de esquemas (`http`, `https`, `mailto`, relativos, `#`, `?`); resto → `href="#"` |
| A01 Acceso a rutas administrativas por rol student | Mitigado | `test_student_cannot_read_admin_pages`, `test_student_cannot_post_to_admin_endpoints` | `@admin_required`, `AdminRequiredMixin`, 403 |
| A01 IDOR entre alumnos (rutinas/reservas) | Mitigado | `test_student_cannot_access_another_students_data`, `test_htmx_booking_with_another_students_reservation_is_safe` | Consultas por `request.user`; sin `pk` de alumno en rutas de alumno |
| A01 Acceso anónimo / método incorrecto al chat IA | Mitigado | `test_ai_chat_rejects_wrong_methods_and_roles`, `test_anonymous_users_are_redirected_to_login` | `@student_required` + `@require_POST`; 302/405/403 |
| A05 CSRF en POST y HTMX | Mitigado | `test_post_without_csrf_token_is_rejected`, `test_post_with_csrf_token_succeeds`, `test_admin_forms_require_csrf_token` | `CsrfViewMiddleware`, `{% csrf_token %}`, `HTTP_X_CSRFTOKEN` en HTMX |
| A05 Secretos hardcodeados | Sin hallazgo | `test_secrets_are_read_from_the_environment`; búsqueda de `sk-`/`SECRET_KEY=` | `django-environ`: `SECRET_KEY` y `DEEPSEEK_API_KEY` desde `.env`/entorno |
| A05 Cookies de sesión/CSRF inseguras | Mitigado | `test_session_and_csrf_cookie_flags` | `HttpOnly`, `SameSite=Lax`; `Secure` con `DEBUG=False` |
| A05 Cabeceras de seguridad ausentes | Sin hallazgo | `test_security_headers_are_present` | `SecurityMiddleware` + `XFrameOptionsMiddleware` |
| A05 Clave IA real durante pruebas | Mitigado | `test_secrets_...`; `settings.DEEPSEEK_API_KEY == ""` | `config/settings.py:37-39` fuerza vacío al correr `manage.py test` |
| A04 (no solicitado) Respuesta gigante sin paginar | Mitigado | OBS-07, sección 4 | `Paginator` de Django en listados administrativos |
| A05/Disponibilidad: bloqueo de SQLite local | Mitigado | `test_sqlite_has_a_busy_timeout_for_local_development` | `OPTIONS["timeout"] = 20` solo SQLite (`config/settings.py:86-91`) |

---

## 4. Cumplimiento ISO/IEC 27000 (evaluación de alineación, no certificación)

Referencias a ISO/IEC 27001:2013 Anexo A y buenas prácticas de ISO/IEC 27002.
Esta sección evalúa el código de la PoC; no constituye una auditoría de
certificación.

### 4.1 Control de acceso (A.9)

| Control | Evidencia exacta | Evaluación |
| --- | --- | --- |
| Roles diferenciados admin/student | `accounts/models.py:5-13` (`class User`, `class Role`, `role`) | Cumple |
| Restricción de acceso a funciones administrativas | `accounts/decorators.py:9-26` (`role_required`, `admin_required`, `student_required`) y `accounts/mixins.py:7-23` | Cumple |
| Rutas admin protegidas | `accounts/views.py:85,113,138,153,215,239`; `catalog/views.py:14,37,58,81,93`; `scheduling/views.py:15,39,59,79,100` | Cumple |
| Rutas de alumno protegidas | `accounts/views.py:249,262,323,381,407`; `routines/views.py:22-24` | Cumple |
| Aislamiento de datos por alumno | `accounts/views.py:61-66` (detalle admin filtra `role=STUDENT`); `accounts/views.py:252,265,273-274,338,388,414` (vistas de alumno usan `request.user`) | Cumple |
| Rechazo de anónimos | `accounts/decorators.py:13` (`@login_required`) y `accounts/mixins.py:7` (`LoginRequiredMixin`) | Cumple |

### 4.2 Integridad (A.14 / A.12)

| Control | Evidencia exacta | Evaluación |
| --- | --- | --- |
| Transacciones atómicas en reservas | `scheduling/services.py:22` (`@transaction.atomic`), `:25` (`select_for_update`), `:52` (cancelación atómica) | Cumple en PostgreSQL; en SQLite `select_for_update` es no-op |
| Validación de cupos | `scheduling/services.py:32-38` (`already_booked`, `spots_taken() >= capacity`); `scheduling/models.py:39-47` (`spots_taken`, `spots_left`) | Cumple a nivel de servicio |
| Capacidad por defecto = 6 | `scheduling/models.py:11` (`default=6`) | Cumple |
| Prevención de doble reserva | `scheduling/models.py:70-76` (`UniqueConstraint` condicional `cancelled_at__isnull=True`) | Cumple a nivel de base de datos |
| Reservas canceladas no ocupan cupo | `scheduling/services.py:32-34,60`; `scheduling/models.py:40` | Cumple |
| Restricción de ejercicios activos en rutinas nuevas | `routines/forms.py:71-76` (y `:185-190` en bitácora) | Cumple: solo `is_active=True`, salvo el ejercicio ya asociado a la instancia |
| Versionado de rutinas | `routines/services.py:102-134` (`@transaction.atomic`, `create_routine_version`); `routines/models.py:30-40` (`date_created`, `is_current`, `replaces`) | Cumple a nivel de aplicación: se crea nueva versión, la anterior pasa a `is_current=False` y se enlaza con `replaces`; no se sobrescriben ítems |
| Historial inmutable | `routines/models.py:30-40`; `accounts/views.py:153-213` (crea versión) | Cumple a nivel de aplicación; no hay constraint DB que impida un `UPDATE` administrativo directo. Se recomienda política de solo-inserción si se requiere inmutabilidad fuerte |
| Integridad de bitácora | `routines/views.py:98` (`transaction.atomic` al guardar log + entradas) | Cumple |
| Creación de cuentas y perfiles atómica | `accounts/services.py:62-99` (`@transaction.atomic`) | Cumple |

### 4.3 Confidencialidad (A.10 / A.13 / A.8)

| Control | Evidencia exacta | Evaluación |
| --- | --- | --- |
| Hashing PBKDF2 de contraseñas | Django default (`AUTH_PASSWORD_VALIDATORS` en `config/settings.py:99`); creación con `create_user` (`accounts/services.py:76`) y `set_password` (`accounts/services.py:48`); prueba `test_passwords_use_pbkdf2_by_default` (`qa_tests/test_security_owasp.py:517-529`) | Cumple (`pbkdf2_sha256$`) |
| Hasher rápido solo para rendimiento | `config/settings_perf.py` (MD5) | Exclusivo de la fase de carga; no se usa en producción ni en la suite funcional |
| `.env` fuera de Git | `.gitignore:2` | Cumple |
| Base de datos y cobertura fuera de Git | `.gitignore:6,8` | Cumple |
| Secretos por entorno | `config/settings.py:16,35` | Cumple |
| Envío mínimo de datos al asistente IA | `routines/services.py:49-63`: solo objetivo, peso, altura y lesiones; **no** envía nombre, email, teléfono ni historial | Cumple |
| Clave IA vacía si no está configurada | `routines/services.py:68-69` (`AIServiceError("missing_api_key")`) | Cumple |
| Aislamiento de datos entre alumnos | Sección 3.3 | Cumple |

**Observación:** el mensaje libre del alumno se envía al proveedor externo
(DeepSeek) por diseño del asistente. Si se requiere mayor confidencialidad, se
debe evaluar un proveedor con retención cero o un modo local.

### 4.4 Trazabilidad (A.12.4)

| Control | Evidencia exacta | Evaluación |
| --- | --- | --- |
| Marcas temporales de rutinas | `routines/models.py:30` (`date_created`, `auto_now_add=True`) | Cumple |
| Marcas temporales de reservas | `scheduling/models.py:63-64` (`created_at`, `cancelled_at`) | Cumple |
| Marcas temporales de actividad | `accounts/models.py:89` (`created_at`, `auto_now_add=True`) | Cumple |
| Historial de versiones de rutinas | `routines/models.py:32-40` (`is_current`, `replaces`); `routines/services.py:102-134` | Cumple a nivel de aplicación |
| Registro de auditoría funcional | `accounts/models.py:49-105` (`StudentActivityLog`); `accounts/services.py:8-15` (`log_activity`); eventos en `accounts/views.py:187,295`, `routines/views.py:104`, `scheduling/services.py:41,69` | Cumple para eventos de negocio |
| Logs de errores persistentes | No hay configuración `LOGGING` ni handler a archivo/DB en `config/settings.py` | **Parcial**: Django escribe a consola/stderr (capturado por Render). Se recomienda añadir logging estructurado y retención |
| Protección de logs | `StudentActivityLog` solo se crea; no hay endpoints de edición/borrado | Cumple a nivel de aplicación |

---

## 5. Correcciones de código y refactorización (Clean Code)

### 5.1 Rendimiento OBS-07 — Paginación de listados administrativos

**Implementación:**

- `accounts/views.py:28` (`PAGE_SIZE = 25`) y `accounts/views.py:98-108`
  (`Paginator`, `get_page`, `get_elided_page_range`).
- `catalog/views.py:11` (`PAGE_SIZE = 25`) y `catalog/views.py:21-36`.
- Partial reutilizable: `templates/partials/pagination.html` (links, rango
  elidido, contador y soporte HTMX).
- Inclusión en listados: `templates/accounts/student_list.html:69` y
  `templates/catalog/_exercise_list.html:55`.
- Compatibilidad con búsqueda: `{% querystring %}` conserva `q` y añade `page`.
- Compatibilidad HTMX: en catálogo, los links usan `hx-get`, `hx-target`,
  `hx-select` y `hx-swap` sobre `#exercise-list`.

**Datos medidos (10.096 y 100.096 filas, incluyendo la data demo):**

Escenario 10k (antes documentado en `02_rendimiento_estres.md`; después medido en esta fase):

| Vista | Bytes antes | Bytes después | Δ bytes | ms antes | ms después | Δ ms | Consultas |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `/panel/alumnos/` | 487.995 | **15.721** | **−96,78 %** | 121,72 | **12,10** | **−90,06 %** | 3 → 4 |
| `/panel/alumnos/?q=...` | 29.605 | 15.186 | −48,70 % | 9,59 | 12,56 | +30,97 %* | 3 → 4 |
| `/panel/catalogo/` | 193.064 | **29.356** | **−84,79 %** | 25,01 | **11,54** | **−53,86 %** | 3 → 4 |

Escenario 100k:

| Vista | Bytes antes | Bytes después | Δ bytes | ms antes | ms después | Δ ms | Consultas |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `/panel/alumnos/` | 4.853.939 | **15.761** | **−99,68 %** | 1.181,27 | **19,53** | **−98,35 %** | 3 → 4 |
| `/panel/alumnos/?q=...` | 38.283 | 15.465 | −59,60 % | 17,27 | 18,63 | −7,87 % | 3 → 4 |
| `/panel/catalogo/` | 1.780.581 | **28.623** | **−98,39 %** | 212,84 | **11,00** | **−94,83 %** | 3 → 4 |

\* La búsqueda con 10k tiene pocas coincidencias (63); la paginación agrega una
consulta `COUNT(*)` y renderiza 25 en vez de 63 filas. El tiempo absoluto sigue
siendo ~12 ms. La comparación de tiempos entre máquinas es indicativa; la
reducción de bytes y de filas renderizadas es determinista.

**Comparación controlada en la misma máquina (100k):** se renderizó el listado
sin paginar (queryset completo, mismo template) versus la respuesta paginada
real, 5 repeticiones:

| Vista | Bytes sin paginar | Bytes paginado | Δ bytes | ms sin paginar | ms paginado | Δ ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Alumnos (11.997 alumnos) | 4.834.682 | **15.761** | **−99,67 %** | 1.757,61 | **18,61** | **−98,94 %** |
| Catálogo (2.014 ejercicios) | 1.533.653 | **28.623** | **−98,13 %** | 296,98 | **10,75** | **−96,38 %** |

**Por qué:** el costo de `/panel/alumnos/` crecía linealmente con las filas
renderizadas (HTML + template). Al fijar 25 filas por página, el tamaño y el
tiempo dejan de depender del total de alumnos. La consulta adicional
(`COUNT(*)`) es de bajo costo frente al ahorro de renderizado.

**Bug detectado y corregido durante la regresión:** el tag `{% querystring %}`
de Django 5.2 ya incluye el `?` inicial. La primera versión del partial generaba
`href="??page=2"`. Se eliminó el `?` literal en
`templates/partials/pagination.html:8,9,28,29,40,41` y se agregaron aserciones
`assertNotContains(response, "??")` en `accounts/tests.py:303` y
`catalog/tests.py:139`.

### 5.2 Resiliencia SQLite OBS-06

**Antes:** `DATABASES = {"default": env.db("DATABASE_URL")}` sin opciones de
espera. En concurrencia, SQLite devolvía `database is locked` (ver
`02_rendimiento_estres.md`: 268 fallos de escritura).

**Después:** `config/settings.py:86-91`

```python
if DATABASES["default"]["ENGINE"] == "django.db.backends.sqlite3":
    DATABASES["default"].setdefault("OPTIONS", {})
    DATABASES["default"]["OPTIONS"].setdefault("timeout", 20)
```

Solo se aplica a SQLite; PostgreSQL conserva su configuración intacta. Prueba:
`qa_tests/test_security_owasp.py:510-515`.

**Limitación honesta:** `timeout` hace que las escrituras esperen hasta 20 s en
vez de fallar de inmediato, pero SQLite sigue serializando escrituras. Para
producción se mantiene la recomendación de PostgreSQL.

### 5.3 Seguridad OWASP — Sanitización del Markdown del chat IA

Ver sección 3.2.2. Cambios:

- `routines/services.py:1-38`: nuevos `render_ai_markdown` y
  `_sanitize_url_attribute`.
- `routines/views.py:12,58`: se reemplaza `markdown.markdown(advice)` por
  `render_ai_markdown(advice)`.
- `routines/tests.py:609-654`: pruebas unitarias de saneo.
- `qa_tests/test_security_owasp.py:181-241`: pruebas de integración del chat.

No se agregaron dependencias nuevas: se usan `html` y `re` de la biblioteca
estándar, más `markdown` que ya estaba en `pyproject.toml`.

### 5.4 Aislamiento de la IA durante pruebas

`config/settings.py:37-39` fuerza `DEEPSEEK_API_KEY = ""` cuando el argumento
`test` está presente. Así, aunque el `.env` local tuviera una clave real, la
suite no instancia el cliente OpenAI (`routines/services.py:68-69` corta con
`missing_api_key`). Las pruebas que necesitan simular una respuesta usan
`@patch("routines.views.get_ai_routine_advice")`.

### 5.5 Tabla “Antes vs. Después”

| # | Cambio | Archivo(s) modificado(s) | Antes | Después | Justificación técnica |
| ---: | --- | --- | --- | --- | --- |
| 1 | Paginación del listado de alumnos | `accounts/views.py:28,98-108`; `templates/accounts/student_list.html:69` | Renderizaba todos los alumnos (4,85 MB con 100k) | 25 por página; 15,7 KB constantes | OBS-07: elimina respuesta gigante y costo lineal |
| 2 | Paginación del catálogo | `catalog/views.py:11,21-36`; `templates/catalog/_exercise_list.html:55` | Renderizaba todos los ejercicios (1,78 MB con 100k) | 25 por página; 28,6 KB | Mismo problema en otro listado administrativo largo |
| 3 | Partial de paginación reutilizable | `templates/partials/pagination.html` (nuevo) | — | Contador, anterior/siguiente, rango elidido, HTMX opcional | Evita duplicar lógica y mantiene consistencia visual |
| 4 | Corrección de links `??page=` | `templates/partials/pagination.html:8,9,28,29,40,41` | `{% querystring %}` precedido de `?` generaba `??page=2` | Links válidos `?page=2` (y `?q=...&page=2`) | Bug funcional detectado por la suite de regresión |
| 5 | Timeout SQLite local | `config/settings.py:86-91` | Sin `timeout`; `database is locked` en concurrencia | `OPTIONS["timeout"] = 20` solo SQLite | OBS-06: resiliencia local sin afectar PostgreSQL |
| 6 | Clave IA vacía en tests | `config/settings.py:37-39` | Podía usar la clave del `.env` | `DEEPSEEK_API_KEY = ""` al correr `manage.py test` | Evita consumo de saldo real y llamadas externas |
| 7 | Sanitización Markdown → HTML | `routines/services.py:1-38`; `routines/views.py:12,58` | `markdown.markdown()` + `|safe` permitía `<script>`, `<img onerror>`, `javascript:` | Escapa HTML antes de Markdown y neutraliza URLs peligrosas | OWASP A03 XSS; el chat IA es un sink de HTML |
| 8 | Pruebas unitarias de paginación | `accounts/tests.py:263-313`; `catalog/tests.py:115-140` | Sin cobertura de paginación | 25 ítems, búsqueda preservada, página inválida, HTMX y links válidos | Regresión de OBS-07 |
| 9 | Pruebas unitarias de sanitización | `routines/tests.py:609-654` | Sin cobertura del flujo Markdown | HTML escapado, esquemas peligrosos neutralizados, Markdown seguro preservado | Regresión de la mitigación XSS |
| 10 | Suite OWASP | `qa_tests/test_security_owasp.py` (nuevo) | Sin auditoría automatizada | 25 pruebas A01/A03/A05 | Evidencia reproducible y prevención de regresiones |
| 11 | Allowlist de evidencia | `.gitignore:18` | El informe 03 quedaba ignorado | `03_seguridad_correcciones_regresion.md` versionado | Trazabilidad de la fase |

### 5.6 Calidad de código

```text
uv run ruff check . --fix   -> All checks passed!
uv run ruff format .        -> 69 files left unchanged
```

Reglas activas en `pyproject.toml`: `E`, `F`, `I`, `UP`, `B`.
Migraciones excluidas de Ruff (`extend-exclude = ["*/migrations/*"]`).

---

## 6. Pruebas de regresión final

### 6.1 Suite completa

```text
uv run coverage run manage.py test
...
Ran 286 tests in 93.295s

OK (skipped=1)
```

- **Total ejecutadas:** 286
- **Exitosas:** 285
- **Fallidas:** 0
- **Omitidas:** 1 (`BookingConcurrencyTests`, por
  `@skipUnlessDBFeature("has_select_for_update")`: SQLite no soporta
  `SELECT ... FOR UPDATE`; la prueba se ejecuta en PostgreSQL)
- **Errores:** 0

La suite incluye las 25 pruebas OWASP, las pruebas de paginación de
`accounts`/`catalog`, las de sanitización de `routines` y las 252 pruebas
preexistentes de las fases 1–3.

### 6.2 Cobertura

```text
uv run coverage report -m
TOTAL    3722    40    99%
```

- **Sentencias:** 3.722
- **Sin cubrir:** 40
- **Cobertura exacta:** **98,93 %** (`(3722 − 40) / 3722`)
- **Redondeo mostrado por coverage:** 99 %

Módulos críticos de seguridad con 100 % de cobertura de sentencias:
`accounts/decorators.py`, `accounts/mixins.py`, `accounts/services.py`,
`catalog/forms.py`, `catalog/views.py`, `routines/forms.py`,
`routines/services.py`, `routines/views.py`, `scheduling/models.py`,
`scheduling/services.py`, `scheduling/views.py`.

Líneas no cubiertas relevantes: ramas de `config/settings.py` que solo aplican en
PostgreSQL/producción (`config/settings.py:21,25-27,32-33`), el `if __name__`
de `manage.py` y el `TransactionTestCase` de concurrencia omitido en SQLite
(`scheduling/tests.py:633`).

### 6.3 Confirmación de estabilidad

- 0 fallos y 0 errores en 286 pruebas.
- La única omisión es intencional y depende del motor (PostgreSQL).
- `ruff check` y `ruff format` sin pendientes.
- La base local quedó restaurada con `seed_demo` (5 alumnos, 16 ejercicios,
  4 rutinas, 5 bloques, 9 reservas).
- No se modificó ningún servicio remoto (Supabase/Render) ni se llamó a
  DeepSeek.

---

## 7. Restauración de la base y cierre

```text
uv run python manage.py seed_demo

Demo data created.
Admin username: profesor
Admin password: gym-demo-2026

Verificación posterior:
engine          = django.db.backends.sqlite3
deepseek_empty  = True
students        = 5
exercises       = 16
routines        = 4
blocks          = 5
reservations    = 9
```

---

## 8. Riesgos residuales y recomendaciones

| Riesgo | Nivel | Recomendación |
| --- | --- | --- |
| SQLite serializa escrituras; `timeout=20` solo mitiga la espera | Medio (solo local) | Usar PostgreSQL en producción (ya soportado por `DATABASE_URL`) |
| `SELECT FOR UPDATE` no se prueba en SQLite | Medio | Ejecutar `BookingConcurrencyTests` en PostgreSQL en CI |
| No hay logging persistente de errores (solo consola/stderr) | Bajo/Medio | Configurar `LOGGING` con archivo rotativo o servicio externo y retención |
| Sin CSP (`Content-Security-Policy`) | Bajo | Añadir CSP como defensa en profundidad para XSS |
| Sin rate limiting en el chat IA | Bajo (PoC) | Limitar peticiones por alumno/IP si se expone a producción |
| `/mi/reservas/` no está paginado (lista de bloques del alumno) | Bajo | Paginar si el gimnasio crece; hoy son ~500 tarjetas con 100k filas sintéticas |
| `DEBUG=True` en `.env` local | Bajo | Asegurar `DEBUG=False` en Render/producción |
| Inmutabilidad de rutinas a nivel aplicación, no DB | Bajo | Si se requiere, añadir triggers/constraints o tabla append-only |

---

## 9. Anexo — Salidas clave

### 9.1 Suite OWASP

```text
Ran 25 tests in 10.785s

OK
Destroying test database for alias 'default'...
```

### 9.2 Suite completa y cobertura

```text
Ran 286 tests in 93.295s

OK (skipped=1)
...
TOTAL    3722    40    99%
```

### 9.3 Medición de rendimiento (extracto)

```text
label=after_10k
student_list: status=200 mean=12.1ms p95=12.4ms queries=4 bytes=15721
exercise_list: status=200 mean=11.54ms p95=12.56ms queries=4 bytes=29356

label=after_100k
student_list: status=200 mean=19.53ms p95=20.06ms queries=4 bytes=15761
exercise_list: status=200 mean=11.0ms p95=11.89ms queries=4 bytes=28623
```

### 9.4 Comparación controlada sin paginar vs paginado (100k)

```text
students_total=11997 exercises_total=2014
student_list BEFORE(unpaginated render) mean=1757.61ms bytes=4834682
student_list AFTER (paginated)         mean=18.61ms bytes=15761
student_list reduction: bytes=99.67% time=98.94%
exercise_list BEFORE(unpaginated render) mean=296.98ms bytes=1533653
exercise_list AFTER (paginated)          mean=10.75ms bytes=28623
exercise_list reduction: bytes=98.13% time=96.38%
```
