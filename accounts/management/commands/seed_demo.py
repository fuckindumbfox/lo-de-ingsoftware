"""Create a complete demo dataset for local development."""

from datetime import time, timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import StudentProfile, User
from accounts.services import create_student
from catalog.models import Exercise
from routines.models import Routine, RoutineItem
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

        self.stdout.write(self.style.SUCCESS("Demo data created."))
        self.stdout.write(f"Admin username: {ADMIN_USERNAME}")
        self.stdout.write(f"Admin password: {ADMIN_PASSWORD}")
        self.stdout.write("Student logins:")
        for user, password in students:
            self.stdout.write(f"  {user.username} / {password}")

    def _wipe(self):
        Reservation.objects.all().delete()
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
