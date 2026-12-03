# Fase de rendimiento y pruebas de estrés

**Proyecto:** Gimnasio — PoC de gestión
**Rama:** `qa/testing-evidencias`
**Commit base:** `728233c` (`test: add QA unit, integration and UAT suite with evidence`)
**Fecha de ejecución:** 2026-12-03
**Entorno:** Windows 11 (10.0.26200), Intel64 Family 6 Model 158, 6 CPU lógicos
**Stack medido:** Python 3.15.2, Django 5.2.19, SQLite 3.53.1, Locust 2.48.0
**Base de datos:** `db.sqlite3` local (SQLite), configuración `config.settings_perf`

> **Declaración de aislamiento.** Todas las pruebas se ejecutaron contra el archivo local `db.sqlite3`. No se abrió conexión a Supabase, Render ni a `api.deepseek.com`. La clave de DeepSeek se forzó a cadena vacía y **no se consumió saldo real**. Al finalizar se restauró la base con `seed_demo`.

---

## 1. Resumen ejecutivo

| Hallazgo | Resultado |
| --- | --- |
| Seed masivo reproducible | 10.096 filas en ~1,0 s; 100.096 filas en ~9,0 s |
| Consultas por vista | Constantes (2 o 3), sin N+1 en los listados medidos |
| Vista más costosa con 100k | `/panel/alumnos/`: **1.181,27 ms** de media y **4,85 MB** de HTML |
| Segunda vista más costosa | `/panel/catalogo/`: **212,84 ms** y **1,78 MB** |
| Paneles de inicio | Estables: **2,35–3,83 ms** con 10k y 100k |
| Estrés: lecturas | **0 errores** en GET hasta 100 usuarios objetivo |
| Estrés: escrituras | **268 fallos**, todos por `database is locked` (263 HTTP 500 + 5 HTTP 400) |
| Concurrencia con <1 % de error | **8 usuarios** (4/406 = 0,99 %) |
| Concurrencia con 0 errores | No sostenible: incluso con 2 usuarios se observó 1/366 (0,27 %) |
| Techo de throughput | **~20–22 req/s**, alcanzado con 25 usuarios |
| Capacidad bajo concurrencia (CA-52) | Sin sobreventa, pero 11 de 12 reservas simultáneas fallaron por lock |

**Conclusión:** el código no presenta N+1 ni consultas lentas en las vistas medidas; el costo escala con el **tamaño del HTML y el renderizado de listados sin paginar**. El límite real del entorno es SQLite: las lecturas aguantan, pero las escrituras concurrentes se bloquean y devuelven HTTP 500. Para producción se requiere PostgreSQL y paginación.

---

## 2. Entorno y configuración

### 2.1 Hardware y software

| Elemento | Valor |
| --- | --- |
| Sistema operativo | Windows 11, 10.0.26200 |
| CPU | Intel64 Family 6 Model 158 Stepping 10, 6 CPU lógicos |
| Python | 3.15.2 (resuelto por `uv`) |
| Django | 5.2.19 |
| SQLite | 3.53.1 |
| Locust | 2.48.0 |
| Servidor | `manage.py runserver 127.0.0.1:8000 --noreload` (mono-proceso, multihilo, `DEBUG=True`) |
| Base de datos | `sqlite:///db.sqlite3` (archivo local) |

### 2.2 Configuración aislada

Se agregó `config/settings_perf.py`, que hereda de `config.settings` y fuerza `DEEPSEEK_API_KEY = ""`. Es necesario porque en Windows una variable de entorno vacía se elimina y `django-environ` vuelve a leer la clave real desde `.env`. El archivo también habilita el host `testserver` (usado por el cliente de pruebas) y un hasher MD5 para las cuentas de carga (el admin `profesor` se re-hashea temporalmente); `seed_demo` restaura después el hash PBKDF2.

Los scripts de seed y medición abortan si el motor no es SQLite local o si `settings.DEEPSEEK_API_KEY` no está vacía.

### 2.3 Base de partida

`uv run python manage.py seed_demo` deja: 6 usuarios (1 admin + 5 alumnos), 5 perfiles, 16 ejercicios, 4 rutinas, 15 ítems, 5 bloques y 9 reservas. Sobre esa base se agregaron los datos sintéticos.

---

## 3. Metodología

### 3.1 Generación de datos — `evidencias_qa/seed_rendimiento.py`

- `Faker("es_CL")` con semilla fija (`2026`) para reproducibilidad.
- `bulk_create(batch_size=2000)` en todas las tablas.
- Una sola contraseña precalculada (`gym-demo-2026`) para todas las cuentas `perf_*`.
- Distribución objetivo por modelo: alumnos/perfiles 12 %, rutinas 10 %, ítems 34 %, bloques 12 %, reservas 18 %, ejercicios 2 %.
- Reservas activas asignadas por cuota round-robin sobre bloques abiertos: nunca se supera `capacity` ni se duplica alumno/bloque.
- 100 bloques futuros dedicados al estrés (`06:00–07:00`, capacidad 6, fechas +7 a +106 días).
- El estado de cada corrida se guarda en `evidencias_qa/_perf_state.json`; la corrida siguiente borra los usuarios, rutinas, bloques y ejercicios `perf_*` anteriores. El dataset de demostración se conserva.

| Concepto | Escenario 10k | Escenario 100k |
| --- | --- | --- |
| Objetivo de filas | 10.000 | 100.000 |
| Filas finales (incluye demo) | **10.096** | **100.096** |
| Tiempo de seed | **~1,0 s** (0,91–1,31 s) | **~9,0 s** (8,97–9,29 s) |
| Alumnos | 1.197 | 11.997 |
| Perfiles | 1.197 | 11.997 |
| Ejercicios | 214 | 2.014 |
| Rutinas | 998 | 9.998 |
| Ítems de rutina | 3.394 | 33.994 |
| Bloques horarios | 1.297 | 12.097 |
| Reservas (activas) | 1.798 (1.797) | 17.998 (17.997) |

El archivo `db.sqlite3` midió 8.986.624 bytes en ambos escenarios porque SQLite reutiliza páginas y no reduce el archivo tras los `DELETE`; por eso el tamaño no se usa como indicador de volumen.

### 3.2 Medición de vistas — `evidencias_qa/measure_performance.py`

- Cliente de pruebas de Django en proceso (`Client` + `force_login`), sin pila HTTP ni latencia de red.
- Una petición de calentamiento y **10 repeticiones** por vista.
- Métricas: media, mediana, P95, mínimo, máximo, bytes de respuesta.
- Conteo de SQL con `CaptureQueriesContext` (total y distintas) y detalle de cada consulta con su tiempo.
- Usuario admin `profesor`; alumno `perf_000001`; búsqueda elegida con semilla fija dentro de una franja de 50–120 coincidencias.

Vistas medidas: `/panel/`, `/panel/alumnos/`, `/panel/alumnos/?q=…`, `/panel/catalogo/`, `/mi/`, `/mi/reservas/`.

> **Limitación:** al ser en proceso, los tiempos absolutos son optimistas frente a un móvil real. Locust (sección 7) aporta la medición extremo a extremo con HTTP.

### 3.3 Carga — `evidencias_qa/locustfile.py`

- `AdminUser` (peso 1): `GET /panel/`.
- `StudentUser` (peso 4): `GET /mi/` (peso 4), `GET /mi/reservas/` (peso 3) y un ciclo `POST reservar` + `POST cancelar` con HTMX (peso 2).
- Login real con token CSRF y cookie de sesión; 1.000 alumnos sintéticos en el pool.
- Cada sesión de alumno elige al azar uno de los 100 bloques de estrés (capacidad 6), de modo que el ciclo de escritura siempre opera sobre un bloque con cupo.
- Entre etapas se eliminan las reservas de los bloques de estrés para reiniciar el estado.
- Etapas de 40 s con rampa de 10 usuarios/s: 2, 3, 4, 5, 6, 8, 10, 25, 50 y 100 usuarios objetivo; las etapas 2–5 se repitieron para reducir el ruido.

---

## 4. Escenario 1 — ~10.000 filas

Búsqueda: `María`, 63 coincidencias.

| Vista | Ruta | Media (ms) | Mediana (ms) | P95 (ms) | Consultas | HTML (bytes) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Panel del entrenador | `GET /panel/` | 3,83 | 3,56 | 5,34 | 2 | 3.960 |
| Listado de alumnos | `GET /panel/alumnos/` | 121,72 | 118,23 | 150,93 | 3 | 487.995 |
| Búsqueda de alumnos | `GET /panel/alumnos/?q=María` | 9,59 | 9,53 | 9,87 | 3 | 29.605 |
| Catálogo | `GET /panel/catalogo/` | 25,01 | 24,71 | 26,46 | 3 | 193.064 |
| Panel del alumno | `GET /mi/` | 2,39 | 2,23 | 3,10 | 2 | 3.870 |
| Reservas del alumno | `GET /mi/reservas/` | 43,30 | 43,22 | 46,11 | 3 | 144.056 |

Estado HTTP: 200 en todas las vistas. El listado de alumnos ya muestra 1.197 tarjetas y 488 KB; `/mi/reservas/` muestra 141 tarjetas (41 bloques futuros normales + 100 bloques de estrés).

---

## 5. Escenario 2 — ~100.000 filas

Búsqueda: `Patricia`, 84 coincidencias.

| Vista | Ruta | Media (ms) | Mediana (ms) | P95 (ms) | Consultas | HTML (bytes) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Panel del entrenador | `GET /panel/` | 3,52 | 3,22 | 5,00 | 2 | 3.960 |
| Listado de alumnos | `GET /panel/alumnos/` | **1.181,27** | 1.186,77 | **1.238,08** | 3 | **4.853.939** |
| Búsqueda de alumnos | `GET /panel/alumnos/?q=Patricia` | 17,27 | 17,31 | 18,20 | 3 | 38.283 |
| Catálogo | `GET /panel/catalogo/` | **212,84** | 212,04 | **220,72** | 3 | **1.780.581** |
| Panel del alumno | `GET /mi/` | 2,35 | 2,19 | 2,75 | 2 | 3.870 |
| Reservas del alumno | `GET /mi/reservas/` | 125,81 | 125,20 | 129,39 | 3 | 485.554 |

Estado HTTP: 200 en todas las vistas. `/mi/reservas/` muestra 521 tarjetas (421 bloques futuros normales + 100 de estrés). Los paneles de inicio no cambian porque solo leen la sesión y el usuario.

---

## 6. Comparación y análisis

### 6.1 Escalamiento 10k → 100k

| Vista | Filas relevantes | Factor de filas | Media | Factor de tiempo | HTML | Factor de bytes |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Alumnos | 1.197 → 11.997 | 10,02× | 121,72 → 1.181,27 ms | **9,70×** | 488 KB → 4,85 MB | **9,95×** |
| Búsqueda | 63 → 84 coincidencias | 1,33× | 9,59 → 17,27 ms | 1,80× | 29,6 → 38,3 KB | 1,29× |
| Catálogo | 214 → 2.014 | 9,41× | 25,01 → 212,84 ms | **8,51×** | 193 KB → 1,78 MB | **9,22×** |
| Reservas | 141 → 521 tarjetas | 3,70× | 43,30 → 125,81 ms | 2,91× | 144 KB → 486 KB | 3,37× |
| Panel / Mi panel | 1 usuario | 1,00× | 3,83 / 2,39 → 3,52 / 2,35 ms | ~1× | 3,96 / 3,87 KB | 1× |

El crecimiento es **lineal con el número de filas renderizadas**, no con el volumen total de la base. Las pantallas que no listan datos (paneles de inicio) permanecen planas.

### 6.2 Consultas y N+1

Todas las vistas medidas ejecutan **2 consultas** (sesión + usuario) o **3** (sesión + usuario + datos). El conteo no cambia entre 10k y 100k:

| Vista | Consultas | Tiempo SQL de la consulta de datos (100k) |
| --- | ---: | ---: |
| `/panel/`, `/mi/` | 2 | — (solo auth) |
| `/panel/alumnos/` | 3 | **24 ms** (12.000 usuarios + JOIN al perfil) |
| `/panel/alumnos/?q=…` | 3 | 6 ms (84 coincidencias) |
| `/panel/catalogo/` | 3 | 1 ms (2.014 ejercicios) |
| `/mi/reservas/` | 3 | **4 ms** (521 bloques con `Count` + `Exists` anotados) |

No hay N+1:

- El listado de alumnos usa `select_related("student_profile")`; el perfil viaja en el mismo `SELECT`.
- `/mi/reservas/` anota `taken` con `Count(...)` e `is_booked` con `Exists(...)` en una sola consulta; `TimeBlock.spots_left` consume `taken` y no dispara consultas por tarjeta.
- Las tarjetas de bloque no consultan la base al renderizarse.

La consulta más lenta es el `SELECT` del listado de alumnos (**24 ms**), pero representa ~2 % del tiempo total: el 97-99 % restante es **renderizado de plantilla y transferencia del HTML**. El catálogo es el caso más claro: 1 ms de SQL frente a 212 ms de render para 2.014 filas.

### 6.3 Causa raíz del costo

1. `/panel/alumnos/` no pagina: renderiza **11.997 tarjetas** en una sola respuesta de **4,85 MB**.
2. `/panel/catalogo/` no pagina: **2.014 ejercicios** en **1,78 MB**.
3. `/mi/reservas/` no acota fechas: renderiza **todos los bloques futuros abiertos** (521 tarjetas, 486 KB en el escenario 100k). En un móvil, 486 KB de HTML por visita es un costo de datos y de tiempo relevante.
4. Los paneles de inicio no listan datos y se mantienen en ~2–4 ms.

---

## 7. Pruebas de estrés con Locust

### 7.1 Perfil de carga

- Mezcla 1 admin : 4 alumnos; cada usuario espera 0,5–2 s entre tareas.
- Lecturas: `/panel/`, `/mi/`, `/mi/reservas/`; escrituras: reservar y cancelar por HTMX (dos POST por ciclo).
- Objetivo: encontrar la concurrencia máxima estable sin HTTP 500 ni `database is locked`, y medir RPS, media, P95 y tasa de error.

### 7.2 Resultados por etapa

| Usuarios objetivo | Corridas | Peticiones | Fallos | Error | RPS | Media (ms) | P95 (ms) | Máx (ms) | Pico / activos al final |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 2 | 3 | 366 | 1 | 0,27 % | 3,14 | 54,26 | 160 | 270 | 2 / 2 |
| 3 | 2 | 312 | 1 | 0,32 % | 4,00 | 54,13 | 160 | 340 | 3 / 3 |
| 4 | 2 | 422 | 1 | 0,24 % | 5,40 | 56,64 | 190 | 430 | 4 / 4 |
| 5 | 3 | 806 | 4 | 0,50 % | 6,77 | 70,78 | 270 | 710 | 5 / 5 |
| 6 | 1 | 311 | 2 | 0,64 % | 7,88 | 76,76 | 250 | 800 | 6 / 6 |
| 8 | 1 | 406 | 4 | **0,99 %** | 10,32 | 81,73 | 250 | 1.200 | 8 / 8 |
| 10 | 1 | 491 | 7 | **1,43 %** | 12,57 | 113,70 | 320 | 1.400 | 10 / 10 |
| 25 | 1 | 881 | 63 | **7,15 %** | **22,29** | 423,33 | 1.900 | 5.761 | 25 / 25 |
| 50 | 1 | 799 | 76 | **9,51 %** | 20,22 | 1.190,26 | 6.700 | 11.701 | 50 / 37 |
| 100 | 1 | 883 | 109 | **12,34 %** | 22,43 | 1.804,07 | 8.700 | 16.000 | 100 / 51 |

Notas:

- Las etapas 2–5 se repitieron 2–3 veces; la tabla agrega todas las corridas (peticiones y fallos sumados, RPS mediana, media ponderada, P95 y máximo más altos).
- En 50 y 100 usuarios el **pico** se alcanzó, pero la cantidad activa cayó a 37 y 51 respectivamente porque los logins fallidos detuvieron usuarios durante la rampa. Por eso la tasa de error de esas filas es un **piso**, no un techo: con 100 usuarios realmente activos el deterioro sería mayor.
- Locust redondea los percentiles a decenas/centenas de ms.

### 7.3 Desglose de escrituras y logins

| Usuarios | Reservas OK/fallos | Cancelaciones OK/fallos | Logins OK/fallos | Fallos totales |
| ---: | ---: | ---: | ---: | ---: |
| 2 | 59/1 | 60/0 | 6/0 | 1 |
| 3 | 53/0 | 52/1 | 6/0 | 1 |
| 4 | 65/1 | 66/0 | 8/0 | 1 |
| 5 | 127/2 | 127/2 | 15/0 | 4 |
| 6 | 39/2 | 40/0 | 6/0 | 2 |
| 8 | 54/4 | 58/0 | 8/0 | 4 |
| 10 | 57/6 | 62/1 | 10/0 | 7 |
| 25 | 83/45 | 108/18 | 25/0 | 63 |
| 50 | 43/52 | 80/11 | 37/13 | 76 |
| 100 | 17/54 | 65/2 | 51/53 | 109 |

La falla se concentra en las **escrituras**: las reservas son el endpoint más afectado (en 50 usuarios falló el 55 % de los intentos), seguidas por cancelaciones y, desde 50 usuarios, por los logins. Ningún GET falló.

### 7.4 Análisis de errores

- **268 peticiones fallidas** en total: **263 HTTP 500** y **5 HTTP 400**.
- **Todas** las trazas del servidor son `sqlite3.OperationalError: database is locked` (306 trazas; algunas peticiones generan más de una entrada). No se registró `IntegrityError`, `ValidationError`, `KeyError` ni ninguna otra excepción.
- Los 5 HTTP 400 son logins: el guardado de la sesión (`UPDATE`) choca con el lock, Django lanza `SessionInterrupted` y responde 400. Es el mismo problema de fondo, no un fallo de autenticación.
- No hubo errores 403/404/405 ni respuestas 500 en lecturas.

### 7.5 Límite de concurrencia

Con los datos obtenidos:

- **0 errores no es sostenible:** con 2 usuarios (2 alumnos escribiendo) se observó 1 fallo en 366 peticiones (0,27 %). El fallo es probabilístico, no un umbral duro.
- **Hasta 8 usuarios** la tasa se mantiene por debajo del 1 % (0,24–0,99 %), con P95 ≤ 270 ms.
- **A partir de 10 usuarios** supera el 1 % (1,43 %), y desde 25 usuarios el sistema es claramente inestable (7,15 %), con P95 de 1,9 s.
- **Techo de throughput:** ~20–22 req/s con 25 usuarios o más. Al agregar carga solo suben la latencia y los errores: P95 pasa de 250 ms (8 usuarios) a 6,7 s (50) y 8,7 s (100); el máximo llega a 16 s.
- **Conclusión operativa:** para este entorno (SQLite + `runserver` + páginas de hasta 486 KB), el máximo razonable es **8 usuarios concurrentes con <1 % de error**. El “cero errores” solo se aproxima con 1–2 usuarios y aun así puede aparecer un lock aislado.

### 7.6 Capacidad y CA-52 (sin sobreventa, con locks)

Prueba puntual sobre el dataset de 100k: 12 alumnos intentan reservar **el mismo bloque** de capacidad 6, sincronizados con una barrera.

```text
block=13240 capacity=6 concurrent_students=12
perf_000001..perf_000011: error:OperationalError:database is locked
perf_000012: ok
summary: successes=1 active_reservations=1 capacity=6 overbooked=0
```

Interpretación:

- `select_for_update()` es un no-op en SQLite (confirmado por `connection.features.has_select_for_update = False`).
- No hubo sobreventa: el lock global de SQLite impidió que las 12 transacciones confirmaran a la vez. Pero **11 de 12 reservas fallaron con HTTP 500**, es decir, el motor “falla cerrado” en lugar de esperar y respetar la capacidad.
- CA-52 sigue siendo **N/A en SQLite**: la prueba demuestra que la capacidad no se superó en este escenario, pero no que el mecanismo de bloqueo por fila funcione. En PostgreSQL el `select_for_update()` serializa las reservas y la prueba debe repetirse allí.

---

## 8. Limpieza y restauración

```powershell
# servidor detenido; puerto 8000 libre
uv run python manage.py seed_demo
Remove-Item evidencias_qa\_perf_state.json
```

| Elemento | Antes del estrés | Después de `seed_demo` |
| --- | ---: | ---: |
| Usuarios | 11.998 | **6** |
| Alumnos | 11.997 | **5** |
| Perfiles | 11.997 | **5** |
| Ejercicios | 2.014 | **16** |
| Rutinas | 9.998 | **4** |
| Ítems | 33.994 | **15** |
| Bloques | 12.097 | **5** |
| Reservas | 17.998 | **9** |
| Usuarios `perf_*` | 11.837 | **0** |
| Hash del admin | MD5 (solo carga) | **PBKDF2** |

El servidor se detuvo, el puerto quedó libre y `_perf_state.json` se eliminó. Los JSON/CSV/HTML crudos de la fase quedan en `evidencias_qa/` como artefactos locales ignorados por Git.

---

## 9. Conclusiones y recomendaciones

1. **Paginar `/panel/alumnos/` y `/panel/catalogo/`.** Es la corrección de mayor impacto: con 25–50 filas por página el tiempo y el peso dejan de crecer con la base. Hoy un listado de 12.000 alumnos tarda 1,18 s y pesa 4,85 MB.
2. **Acotar `/mi/reservas/` por fecha** (por ejemplo, próximos 14–30 días) o paginar por día. Con 521 tarjetas ya son 486 KB; en un móvil es la vista más pesada del alumno.
3. **Usar PostgreSQL en producción.** SQLite serializa las escrituras y convierte la contención en HTTP 500. Los 268 fallos del estrés son todos locks; las lecturas, en cambio, no fallaron.
4. **Mitigación local opcional:** WAL + `busy_timeout` y reintento controlado de `OperationalError` en reservas/cancelaciones. Reduce la ventana, pero no elimina la serialización de escrituras.
5. **No confiar en `select_for_update()` con SQLite.** Mantener la prueba de concurrencia de CA-52 para PostgreSQL; el resultado de SQLite debe documentarse como “sin sobreventa, pero con fallos por lock”.
6. **No se requieren índices nuevos para estas vistas.** El SQL es 1–24 ms; el cuello de botella es el renderizado y el tamaño de la respuesta.

---

## 10. Limitaciones

- Medición en proceso con el cliente de Django: sin pila HTTP, red ni latencia móvil; los valores absolutos son optimistas.
- 10 muestras por vista: el P95 es una estimación gruesa (percentil interpolado).
- Locust corrió contra `runserver` en `DEBUG=True`, no contra un servidor de producción (gunicorn/uvicorn + proxy).
- Una sola máquina y 6 CPU lógicos; no se midió CPU, memoria ni I/O por separado.
- Dataset sintético uniforme: no reproduce horarios “calientes” (por ejemplo, 19:00) donde se concentrarían reservas y locks.
- En las etapas de 50 y 100 usuarios, los logins fallidos redujeron la concurrencia efectiva a 37 y 51; los errores reportados son un piso.
- El tamaño de `db.sqlite3` no distingue escenarios por la reutilización de páginas de SQLite.

---

## Anexo A — Comandos de reproducción

```powershell
# 1. Base de demostración
uv run python manage.py seed_demo

# 2. Escenario 10k
uv run python evidencias_qa/seed_rendimiento.py --total 10000
uv run python evidencias_qa/measure_performance.py --label 10k

# 3. Escenario 100k
uv run python evidencias_qa/seed_rendimiento.py --total 100000
uv run python evidencias_qa/measure_performance.py --label 100k

# 4. Estrés (servidor en otra terminal)
uv run python manage.py runserver 127.0.0.1:8000 --noreload --settings=config.settings_perf
uv run python evidencias_qa/reset_stress.py
uv run locust -f evidencias_qa/locustfile.py --headless -u 8 -r 10 -t 40s `
  --host http://127.0.0.1:8000 --only-summary --csv evidencias_qa/_locust_u8

# 5. Restauración
uv run python manage.py seed_demo
```

> `seed_rendimiento.py`, `measure_performance.py` y `locustfile.py` usan `config.settings_perf` (clave DeepSeek vacía). No ejecutar el seed contra Supabase ni contra otra base.

## Anexo B — Archivos de la fase

| Archivo | Rol | Git |
| --- | --- | --- |
| `config/settings_perf.py` | Settings locales aislados (clave vacía, `testserver`, hash de carga) | Versionado |
| `evidencias_qa/seed_rendimiento.py` | Generación masiva reproducible | Versionado |
| `evidencias_qa/measure_performance.py` | Medición de tiempos y consultas | Versionado |
| `evidencias_qa/locustfile.py` | Perfil de carga con login y HTMX | Versionado |
| `evidencias_qa/reset_stress.py` | Limpia las reservas de los bloques de estrés entre etapas | Versionado |
| `evidencias_qa/_perf_10k.json`, `_perf_100k.json` | Métricas crudas por escenario | Ignorado |
| `evidencias_qa/_locust_u*_stats.csv`, `_failures.csv`, `_summary.json` | Resultados crudos del estrés | Ignorado |
| `evidencias_qa/_server_stdout.log` | Log del servidor con las trazas de lock | Ignorado |

**Estado final:** base restaurada, servidor detenido, sin cambios en lógica de negocio ni en plantillas.
