# Gimnasio — PoC de gestión

Aplicación web para un gimnasio de un solo entrenador. Tiene dos roles:

- **Administrador (admin):** el entrenador. Usa el panel de escritorio en `/panel/`.
- **Alumno (student):** usa el área móvil en `/mi/`.

El backend es Django 5.2 LTS con plantillas renderizadas en servidor, Bootstrap 5 (solo CSS) y HTMX para actualizaciones parciales. No requiere Node.js, npm ni ningún framework SPA.

## Requisitos

- [uv](https://docs.astral.sh/uv/) instalado.
- Python 3.13 o superior (uv puede administrar la versión).
- PostgreSQL 17 (recomendado) o SQLite como respaldo local.
- Docker Desktop / Docker Engine solo si usarás PostgreSQL en contenedor.

## Configuración inicial (Linux y macOS)

```bash
git clone <url-del-repositorio>
cd gym-app
cp .env.example .env
uv sync
docker compose up -d
uv run python manage.py migrate
uv run python manage.py seed_demo
uv run python manage.py runserver
```

Abre `http://127.0.0.1:8000/`.

`seed_demo` **borra todos los datos existentes** y crea un conjunto de demostración. Al finalizar imprime las credenciales:

- Administrador: usuario `profesor`, contraseña `gym-demo-2026`.
- Alumnos: usuarios y contraseñas temporales impresas en la consola.

El administrador creado por `seed_demo` tiene rol de panel, no es superusuario de Django. Si necesitas entrar a `/admin/`, crea uno con:

```bash
uv run python manage.py createsuperuser
```

### Variables de entorno

El archivo `.env` (ignorado por Git) debe definir:

```env
DEBUG=True
SECRET_KEY=dev-only-change-me
ALLOWED_HOSTS=localhost,127.0.0.1,0.0.0.0
DATABASE_URL=postgres://gym:gym@127.0.0.1:5432/gym
```

Puedes partir de `.env.example`. `DATABASE_URL` es obligatorio; el respaldo SQLite solo se usa si se declara explícitamente.

## Configuración en Windows

Todos los comandos se ejecutan en **PowerShell** o **CMD**. No se necesitan scripts bash ni Makefiles.

### Opción A: PostgreSQL con Docker (recomendada)

1. Instala Docker Desktop y ábrelo.
2. En la raíz del proyecto:

   ```powershell
   Copy-Item .env.example .env
   uv sync
   docker compose up -d
   uv run python manage.py migrate
   uv run python manage.py seed_demo
   uv run python manage.py runserver
   ```

3. Verifica que `.env` tenga:

   ```env
   DATABASE_URL=postgres://gym:gym@127.0.0.1:5432/gym
   ```

### Opción B: PostgreSQL nativo

1. Instala PostgreSQL 17 desde el instalador oficial.
2. Con `psql` como superusuario, crea la base y el usuario:

   ```sql
   CREATE USER gym WITH PASSWORD 'gym';
   CREATE DATABASE gym OWNER gym;
   ```

3. Copia `.env.example` a `.env` y mantén:

   ```env
   DATABASE_URL=postgres://gym:gym@127.0.0.1:5432/gym
   ```

4. Ejecuta:

   ```powershell
   uv sync
   uv run python manage.py migrate
   uv run python manage.py seed_demo
   uv run python manage.py runserver
   ```

### Opción C: Respaldo con SQLite (sin PostgreSQL)

Útil si no puedes instalar Docker ni PostgreSQL. En `.env` cambia la base:

```env
DATABASE_URL=sqlite:///db.sqlite3
```

Luego:

```powershell
uv sync
uv run python manage.py migrate
uv run python manage.py seed_demo
uv run python manage.py runserver
```

> SQLite es solo un respaldo para el PoC local. El bloqueo con `select_for_update()` no aplica en SQLite, por lo que la prueba de concurrencia de reservas se omite automáticamente en ese motor. Para validar el comportamiento real de cupos usa PostgreSQL.

## Comandos principales

| Comando | Para qué sirve |
| --- | --- |
| `uv sync` | Instala las dependencias del proyecto. |
| `uv run python manage.py migrate` | Aplica las migraciones de base de datos. |
| `uv run python manage.py seed_demo` | Borra los datos y carga la demo (admin, alumnos, ejercicios, rutinas y horarios). |
| `uv run python manage.py runserver` | Levanta el servidor de desarrollo en `127.0.0.1:8000`. |
| `uv run python manage.py test` | Ejecuta la suite de pruebas. |
| `uv run ruff check .` | Revisa estilo y errores estáticos. |
| `uv run ruff format .` | Formatea el código Python. |

## Probar desde un teléfono en la red local

1. Averigua la IP LAN del computador:
   - Linux: `ip addr` o `hostname -I`.
   - macOS: `ipconfig getifaddr en0`.
   - Windows: `ipconfig` (busca la IPv4 de tu adaptador Wi-Fi).
2. Agrega esa IP a `ALLOWED_HOSTS` en `.env`. Por ejemplo, si tu IP es `192.168.1.50`:

   ```env
   ALLOWED_HOSTS=localhost,127.0.0.1,0.0.0.0,192.168.1.50
   ```

   `0.0.0.0` permite escuchar en todas las interfaces, pero el teléfono enviará como Host la IP real; por eso también debes incluirla.

3. Levanta el servidor escuchando en todas las interfaces:

   ```bash
   uv run python manage.py runserver 0.0.0.0:8000
   ```

4. Conecta el teléfono a la misma red Wi-Fi y abre:

   ```
   http://192.168.1.50:8000/
   ```

5. Si no carga, revisa el firewall del computador y permite el puerto `8000`.

## Historias cubiertas

- **HU1 — Acceso por rol:** inicio y cierre de sesión; el admin entra al panel y el alumno a `/mi/`.
- **HU2 — Gestión de alumnos:** listado, búsqueda, creación, detalle y perfil del alumno.
- **HU3 — Catálogo de ejercicios:** creación, edición, activación y desactivación. Los ejercicios inactivos no se ofrecen en rutinas nuevas.
- **HU4 — Rutinas asignadas:** el entrenador asigna y versiona rutinas; el alumno ve su rutina vigente en tarjetas.
- **HU5 — Rutina propia:** el alumno arma su rutina con ejercicios activos y conserva el historial de versiones.
- **HU7 — Horarios:** el admin ve los próximos bloques agrupados por fecha, crea/edita bloques y los cierra o reabre con advertencia de alumnos afectados.
- **HU10 — Reservas:** el alumno ve bloques abiertos, cupos restantes y su estado; reserva o cancela con actualización HTMX de la tarjeta.

## Fuera de alcance

- **Pagos y mensualidades:** la pestaña de pagos es solo un marcador; no hay cobros ni integración de pasarela.
- **Chat o mensajería:** no existe comunicación directa entre entrenador y alumnos.
- Notificaciones push, correo transaccional, reportes avanzados y aplicación móvil nativa tampoco forman parte de este PoC.

## Notas de arquitectura

- Apps: `accounts`, `catalog`, `routines`, `scheduling`.
- Los cupos se calculan siempre como `capacidad - reservas activas`; no se almacenan contadores.
- La reserva se ejecuta dentro de `transaction.atomic()` y usa `select_for_update()` sobre el bloque en PostgreSQL para evitar sobreventa.
- Bootstrap 5 CSS y HTMX están vendorizados en `static/`; no se usan CDNs ni el bundle JavaScript de Bootstrap.
- La navegación funciona sin JavaScript; HTMX solo mejora la reserva y la búsqueda del catálogo.
