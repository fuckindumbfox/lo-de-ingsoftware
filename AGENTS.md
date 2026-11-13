# Project: Gym Management Web App (PoC)
Context: A single-trainer gym in Chile. Two roles: `admin` (the trainer, uses desktop) and `student` (alumno, uses a mobile phone). This is a functional PoC where the happy path must work perfectly. Do not over-engineer.

## Stack & Hard Rules
- **Backend:** Django 5.2 LTS. Python 3.13 (managed via `uv`).
- **Database:** PostgreSQL 17 via psycopg3. Configuration (DEBUG, SECRET_KEY, ALLOWED_HOSTS, DATABASE_URL) must be read from a `.env` file using `django-environ`. Fallback to SQLite is allowed ONLY if explicitly set in `DATABASE_URL`.
- **Frontend / UI:** Server-rendered Django templates. 
- **Interactivity:** HTMX is permitted for partial page updates (vendor it in `static/js/htmx.min.js`, NO CDNs). Vanilla JS is allowed where helpful. No TypeScript.
- **Strictly Banned:** React, Vue, Angular, Svelte, npm, Node.js, Webpack, Vite, or any SPA bundlers.
- **Styling:** Bootstrap 5, vendored in `static/`. Bootstrap CSS lives in `static/css/bootstrap.min.css`; `static/js/bootstrap.bundle.min.js` IS allowed and should be used for UI interactivity (modals, collapses, dropdowns, offcanvas). NO CDNs. Use `static/css/main.css` for overrides. Mobile-first and responsive. Navigation must function without JavaScript.

## Cross-Platform Constraints (Linux, macOS, Windows)
- Do not use bash-only scripts or Makefiles. All automation must be Python management commands or `uv run`.
- Use `pathlib` for all file paths. Never hardcode OS-specific path separators.
- Console output in management commands must be plain ASCII (no emojis or accents) to prevent Windows terminal crashes.
- Always open and write files with explicit `encoding="utf-8"`.

## Language & Terminology
- **UI Text:** All user-facing text, template content, error messages, and form labels must be in Spanish (Chile).
- **No hardcoded trainer name:** Never hardcode the trainer's name 'Diego' in templates, UI text, or any user-facing string. Refer to the trainer as 'tu profesor' or 'tu entrenador' instead.
- **Codebase:** All code, variables, models, comments, and commits must be in English.
- **Glossary Map:** bloque horario = TimeBlock; cupo = spot; alumno = student; rutina = routine; ejercicio = exercise; reserva = reservation; mensualidad = monthly membership.

## App Architecture & Business Rules
- **Apps:** `accounts`, `catalog`, `routines`, `scheduling`. Keep views thin; place business logic in model methods or `services.py`.
- **Booking Engine:** TimeBlock capacity defaults to 6. Remaining spots are strictly COMPUTED (capacity minus active reservations). Booking must execute inside `transaction.atomic()` with `select_for_update()` on the block (on Postgres). Prevent double-booking.
- **Routines:** Exercises require a name. Deactivated exercises cannot be added to new routines but remain in history. Routine items require `sets` and `load`. Editing a routine creates a new version and deprecates the old one (`replaces` FK).
- **Data Privacy:** Students only see their own data. The admin sees everything.

## Workflow Rules
- Do one task at a time. Keep diffs small.
- Run `uv run ruff check .` and `uv run ruff format .` before finalizing any task.
- Write tests for all business rules (`uv run python manage.py test`). Tests must pass.
- Never manually edit migration files. If a migration is flawed, delete it and run `makemigrations` again.
- After each task, explain what was done, why, and any assumptions made.
