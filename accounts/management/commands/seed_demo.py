"""Create a complete demo dataset for local development."""

from datetime import time, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import StudentActivityLog, StudentProfile, User
from accounts.services import create_student
from catalog.models import Exercise
from routines.models import Routine, RoutineItem, WorkoutLog, WorkoutLogEntry
from routines.services import create_routine_version
from scheduling.models import Reservation, TimeBlock

ADMIN_USERNAME = "profesor"
ADMIN_PASSWORD = "gym-demo-2026"

EXERCISES = (
    ("Sentadilla", "Trabajo de piernas con barra.", True),
    ("Peso muerto", "Cadena posterior y fuerza general.", True),
    ("Press de banca", "Empuje de pecho con barra.", True),
    ("Remo con barra", "Traccion horizontal para espalda.", True),
    ("Dominadas", "Traccion vertical con peso corporal.", True),
    ("Press militar", "Empuje vertical de hombros.", True),
    ("Curl de biceps", "Flexion de codo con mancuernas.", True),
    ("Extension de triceps", "Trabajo de triceps en polea.", True),
    ("Zancadas", "Trabajo unilateral de piernas.", True),
    ("Hip thrust", "Extension de cadera con barra.", True),
    ("Plancha", "Trabajo de core isometrico.", True),
    ("Elevacion lateral", "Hombro con mancuernas.", True),
    ("Extensión de cuádriceps", "Trabajo de cuádriceps en polea.", True),
    ("Jalon al pecho", "Traccion vertical en polea.", False),
    ("Press tras nuca", "Variante de hombro retirada del catalogo.", False),
    ("Face pull", "Trabajo de espalda alta y rotadores.", False),
)

STUDENTS = (
    ("Ana", "Rojas", "+56 9 1111 1111", "62.50", 165, "Fuerza general", ""),
    ("Bruno", "Silva", "+56 9 2222 2222", "78.00", 178, "Ganar masa muscular", ""),
    (
        "Camila",
        "Torres",
        "+56 9 3333 3333",
        "58.20",
        160,
        "Tonificar",
        "Molestia lumbar",
    ),
    ("Felipe", "Fuentes", "+56 9 4444 4444", "85.40", 182, "Perder grasa", ""),
    (
        "Javiera",
        "Contreras",
        "+56 9 5555 5555",
        "64.10",
        168,
        "Resistencia",
        "Esguince de tobillo",
    ),
)

ROUTINE_ITEMS = (
    (
        "Rutina de fuerza base",
        (
            ("Sentadilla", 4, "20 kg"),
            ("Press de banca", 3, "20 kg"),
            ("Remo con barra", 3, "15 kg"),
            ("Plancha", 3, "30 s"),
        ),
    ),
    (
        "Rutina de tren superior",
        (
            ("Press militar", 4, "15 kg"),
            ("Dominadas", 3, "Peso corporal"),
            ("Elevacion lateral", 3, "5 kg"),
            ("Curl de biceps", 3, "8 kg"),
        ),
    ),
    (
        "Rutina de piernas y core",
        (
            ("Peso muerto", 4, "40 kg"),
            ("Zancadas", 3, "10 kg"),
            ("Hip thrust", 4, "30 kg"),
            ("Extensión de cuádriceps", 3, "15 kg"),
            ("Extension de triceps", 3, "10 kg"),
        ),
    ),
)


class Command(BaseCommand):
    help = "Reset the database and create demo data for the gym."

    @transaction.atomic
    def handle(self, *args, **options):
        self._wipe()
        admin = self._create_admin()
        students = self._create_students()

        exercises = self._create_exercises()
        self._create_routines(admin, students, exercises)
        self._create_time_blocks(admin, students)
        self._create_workout_logs(students)
        self._create_activity_logs(admin, students)

        self.stdout.write(self.style.SUCCESS("Demo data created."))
        self.stdout.write(f"Admin username: {ADMIN_USERNAME}")
        self.stdout.write(f"Admin password: {ADMIN_PASSWORD}")
        self.stdout.write("Student logins:")
        for user, password in students:
            self.stdout.write(f"  {user.username} / {password}")

    def _wipe(self):
        Reservation.objects.all().delete()
        WorkoutLog.objects.all().delete()
        RoutineItem.objects.all().delete()
        Routine.objects.all().delete()
        TimeBlock.objects.all().delete()
        StudentProfile.objects.all().delete()
        Exercise.objects.all().delete()
        User.objects.all().delete()

    def _create_admin(self):
        return User.objects.create_user(
            username=ADMIN_USERNAME,
            password=ADMIN_PASSWORD,
            role=User.Role.ADMIN,
        )

    def _create_students(self):
        created = []
        for first_name, last_name, phone, weight, height, goal, injuries in STUDENTS:
            user, password = create_student(
                first_name=first_name,
                phone=phone,
                weight_kg=weight,
                height_cm=height,
                goal=goal,
                injuries=injuries,
            )
            user.last_name = last_name
            user.save(update_fields=["last_name"])
            created.append((user, password))
        return created

    def _create_exercises(self):
        exercises = {}
        for name, description, is_active in EXERCISES:
            exercises[name] = Exercise.objects.create(
                name=name,
                description=description,
                is_active=is_active,
            )
        return exercises

    def _create_routines(self, admin, students, exercises):
        for (student, _password), (notes, items) in zip(
            students[:3],
            ROUTINE_ITEMS,
            strict=True,
        ):
            create_routine_version(
                student=student,
                created_by=admin,
                previous=None,
                notes=notes,
                items=[
                    {
                        "exercise": exercises[exercise_name],
                        "sets": sets,
                        "load": load,
                    }
                    for exercise_name, sets, load in items
                ],
            )

    def _create_time_blocks(self, admin, students):
        today = timezone.localdate()

        TimeBlock.objects.create(
            date=today + timedelta(days=1),
            start_time=time(9, 0),
            end_time=time(10, 0),
            capacity=6,
            created_by=admin,
        )

        full_block = TimeBlock.objects.create(
            date=today + timedelta(days=1),
            start_time=time(18, 0),
            end_time=time(19, 0),
            capacity=5,
            created_by=admin,
        )
        for student, _password in students:
            Reservation.objects.create(student=student, block=full_block)

        block_with_reservations = TimeBlock.objects.create(
            date=today + timedelta(days=2),
            start_time=time(9, 0),
            end_time=time(10, 0),
            capacity=6,
            created_by=admin,
        )
        Reservation.objects.create(
            student=students[0][0],
            block=block_with_reservations,
        )
        Reservation.objects.create(
            student=students[1][0],
            block=block_with_reservations,
        )

        closed_block = TimeBlock.objects.create(
            date=today + timedelta(days=2),
            start_time=time(19, 0),
            end_time=time(20, 0),
            capacity=6,
            is_open=False,
            created_by=admin,
        )
        Reservation.objects.create(
            student=students[2][0],
            block=closed_block,
        )

        TimeBlock.objects.create(
            date=today + timedelta(days=3),
            start_time=time(10, 0),
            end_time=time(11, 0),
            capacity=6,
            created_by=admin,
        )

    def _create_workout_logs(self, students):
        """Add three weeks of sample sessions for the first students."""
        today = timezone.localdate()
        current_monday = today - timedelta(days=today.weekday())
        notes_by_offset = {
            0: "Buen inicio de semana, completo todas las series.",
            2: "Subimos un poco la carga en el primer ejercicio.",
            4: "Sesion corta, sin molestias.",
        }

        for student, _password in students[:3]:
            routine = (
                student.routines.filter(
                    kind=Routine.Kind.ASSIGNED,
                    is_current=True,
                )
                .prefetch_related("items__exercise")
                .first()
            )
            if routine is None:
                continue

            profile = getattr(student, "student_profile", None)
            items = list(routine.items.all())

            for week in range(3):
                week_start = current_monday - timedelta(weeks=week)
                for offset in (0, 2, 4):
                    log_date = week_start + timedelta(days=offset)
                    if log_date > today:
                        continue

                    recorded_weight = None
                    if profile and profile.weight_kg:
                        recorded_weight = (
                            Decimal(profile.weight_kg) - Decimal("0.4") * week
                        )

                    log = WorkoutLog.objects.create(
                        student=student,
                        date=log_date,
                        recorded_weight_kg=recorded_weight,
                        notes=notes_by_offset[offset] if week == 0 else "",
                    )

                    for item in items:
                        WorkoutLogEntry.objects.create(
                            log=log,
                            exercise=item.exercise,
                            sets_reps=f"{item.sets}x10",
                            load=item.load,
                        )

            latest_log = student.workout_logs.first()
            if latest_log is not None:
                WorkoutLogEntry.objects.create(
                    log=latest_log,
                    custom_exercise_name="Remo con banda",
                    sets_reps="3x15",
                    load="Banda verde",
                )

    def _add_activity(
        self,
        *,
        student,
        actor,
        action_type,
        description,
        created_at,
    ):
        entry = StudentActivityLog.objects.create(
            student=student,
            actor=actor,
            action_type=action_type,
            description=description,
        )
        StudentActivityLog.objects.filter(pk=entry.pk).update(created_at=created_at)

    def _create_activity_logs(self, admin, students):
        """Create a realistic activity timeline for the demo students."""
        now = timezone.now()
        action = StudentActivityLog.ActionType

        for student, _password in students[:3]:
            self._add_activity(
                student=student,
                actor=admin,
                action_type=action.ACCOUNT_CREATED,
                description="Cuenta creada por el entrenador",
                created_at=now - timedelta(days=30),
            )

            routine = (
                student.routines.filter(
                    kind=Routine.Kind.ASSIGNED,
                    is_current=True,
                )
                .order_by("date_created")
                .first()
            )
            if routine is not None:
                self._add_activity(
                    student=student,
                    actor=admin,
                    action_type=action.ROUTINE_ASSIGNED,
                    description=f"Rutina asignada (versión #{routine.pk}).",
                    created_at=now - timedelta(days=21),
                )

            for log in student.workout_logs.all():
                days_ago = (timezone.localdate() - log.date).days
                self._add_activity(
                    student=student,
                    actor=admin,
                    action_type=action.WORKOUT_LOGGED,
                    description=(
                        f"Sesión del {log.date:%d/%m/%Y} registrada en la bitácora."
                    ),
                    created_at=now - timedelta(days=days_ago, hours=2),
                )

            for reservation in student.reservations.select_related("block"):
                block = reservation.block
                self._add_activity(
                    student=student,
                    actor=student,
                    action_type=action.BOOKING_CREATED,
                    description=(
                        "Reserva creada para el bloque del "
                        f"{block.date:%d/%m/%Y} "
                        f"a las {block.start_time:%H:%M}."
                    ),
                    created_at=now - timedelta(days=2, hours=1),
                )

        first_student = students[0][0]
        self._add_activity(
            student=first_student,
            actor=admin,
            action_type=action.PROFILE_UPDATED,
            description="Perfil actualizado: peso, altura y objetivo.",
            created_at=now - timedelta(days=25),
        )

        self_routine_student = students[3][0]
        self_routine = create_routine_version(
            student=self_routine_student,
            created_by=self_routine_student,
            previous=None,
            notes="Rutina para días libres.",
            items=[
                {
                    "exercise": Exercise.objects.get(name="Peso muerto"),
                    "sets": 3,
                    "load": "30 kg",
                },
                {
                    "exercise": Exercise.objects.get(name="Plancha"),
                    "sets": 3,
                    "load": "30 s",
                },
            ],
            kind=Routine.Kind.SELF,
        )
        self._add_activity(
            student=self_routine_student,
            actor=self_routine_student,
            action_type=action.ROUTINE_SELF_CREATED,
            description=(
                f"El alumno creó una rutina propia (versión #{self_routine.pk})."
            ),
            created_at=now - timedelta(days=10),
        )

        cancelled_student = students[4][0]
        block = TimeBlock.objects.filter(is_open=True).first()
        if block is not None:
            reservation = Reservation.objects.create(
                student=cancelled_student,
                block=block,
            )
            reservation.cancelled_at = now - timedelta(days=1)
            reservation.save(update_fields=["cancelled_at"])
            self._add_activity(
                student=cancelled_student,
                actor=cancelled_student,
                action_type=action.BOOKING_CREATED,
                description=(
                    "Reserva creada para el bloque del "
                    f"{block.date:%d/%m/%Y} "
                    f"a las {block.start_time:%H:%M}."
                ),
                created_at=now - timedelta(days=2),
            )
            self._add_activity(
                student=cancelled_student,
                actor=cancelled_student,
                action_type=action.BOOKING_CANCELED,
                description=(
                    "Reserva cancelada del bloque del "
                    f"{block.date:%d/%m/%Y} "
                    f"a las {block.start_time:%H:%M}."
                ),
                created_at=now - timedelta(days=1),
            )
