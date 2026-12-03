import threading
from datetime import date, time, timedelta

from django.db import IntegrityError, connection, transaction
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature
from django.urls import reverse
from django.utils import timezone

from accounts.models import StudentActivityLog, User

from .models import Reservation, TimeBlock
from .services import BookingError, book_block, cancel_reservation


class TimeBlockSpotsTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="admin-profesor",
            password="test-pass-123",
            role=User.Role.ADMIN,
        )
        self.student = User.objects.create_user(
            username="student-one",
            password="test-pass-123",
        )
        self.block = TimeBlock.objects.create(
            date=date(2026, 11, 10),
            start_time=time(9, 0),
            end_time=time(10, 0),
            created_by=self.admin,
        )

    def test_capacity_defaults_to_six(self):
        self.assertEqual(self.block.capacity, 6)

    def test_spots_taken_counts_only_active_reservations(self):
        Reservation.objects.create(student=self.student, block=self.block)

        self.assertEqual(self.block.spots_taken(), 1)
        self.assertEqual(self.block.spots_left, 5)

        Reservation.objects.filter(student=self.student).update(
            cancelled_at=timezone.now()
        )

        self.assertEqual(self.block.spots_taken(), 0)
        self.assertEqual(self.block.spots_left, 6)

    def test_spots_left_never_goes_negative(self):
        other = User.objects.create_user(
            username="student-two",
            password="test-pass-123",
        )
        self.block.capacity = 1
        self.block.save()

        Reservation.objects.create(student=self.student, block=self.block)
        Reservation.objects.create(student=other, block=self.block)

        self.assertEqual(self.block.spots_taken(), 2)
        self.assertEqual(self.block.spots_left, 0)

    def test_duplicate_active_reservation_is_rejected(self):
        Reservation.objects.create(student=self.student, block=self.block)

        with self.assertRaises(IntegrityError), transaction.atomic():
            Reservation.objects.create(student=self.student, block=self.block)

    def test_student_can_reserve_again_after_cancelling(self):
        reservation = Reservation.objects.create(
            student=self.student,
            block=self.block,
        )
        reservation.cancelled_at = timezone.now()
        reservation.save()

        Reservation.objects.create(student=self.student, block=self.block)

        self.assertEqual(self.block.spots_taken(), 1)
        self.assertEqual(
            Reservation.objects.filter(
                student=self.student,
                block=self.block,
                cancelled_at__isnull=True,
            ).count(),
            1,
        )


class TimeBlockFormTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username="admin-profesor",
            password="test-pass-123",
            role=User.Role.ADMIN,
        )
        cls.student = User.objects.create_user(
            username="student-ana",
            password="test-pass-123",
        )

    def setUp(self):
        self.client.force_login(self.admin)

    def test_end_time_must_be_after_start_time(self):
        for end_time in ("09:00", "08:00"):
            with self.subTest(end_time=end_time):
                response = self.client.post(
                    reverse("scheduling:time_block_create"),
                    {
                        "date": "2026-12-01",
                        "start_time": "09:00",
                        "end_time": end_time,
                        "capacity": "6",
                    },
                )

                self.assertEqual(response.status_code, 200)
                self.assertContains(
                    response,
                    "La hora de término debe ser posterior a la hora de inicio.",
                )
                self.assertFalse(TimeBlock.objects.exists())

    def test_create_uses_default_capacity_and_creator(self):
        response = self.client.post(
            reverse("scheduling:time_block_create"),
            {
                "date": "2026-12-01",
                "start_time": "09:00",
                "end_time": "10:00",
            },
        )

        self.assertRedirects(response, reverse("scheduling:time_block_list"))
        block = TimeBlock.objects.get()
        self.assertEqual(block.date, date(2026, 12, 1))
        self.assertEqual(block.start_time, time(9, 0))
        self.assertEqual(block.end_time, time(10, 0))
        self.assertEqual(block.capacity, 6)
        self.assertTrue(block.is_open)
        self.assertEqual(block.created_by, self.admin)

    def test_edit_updates_the_block(self):
        block = TimeBlock.objects.create(
            date=date(2026, 12, 1),
            start_time=time(9, 0),
            end_time=time(10, 0),
            created_by=self.admin,
        )

        response = self.client.post(
            reverse("scheduling:time_block_update", args=[block.pk]),
            {
                "date": "2026-12-02",
                "start_time": "11:00",
                "end_time": "12:30",
                "capacity": "8",
            },
        )

        self.assertRedirects(response, reverse("scheduling:time_block_list"))
        block.refresh_from_db()
        self.assertEqual(block.date, date(2026, 12, 2))
        self.assertEqual(block.start_time, time(11, 0))
        self.assertEqual(block.end_time, time(12, 30))
        self.assertEqual(block.capacity, 8)

    def test_student_cannot_manage_time_blocks(self):
        self.client.force_login(self.student)

        response = self.client.get(reverse("scheduling:time_block_list"))
        self.assertEqual(response.status_code, 403)

        response = self.client.post(
            reverse("scheduling:time_block_create"),
            {
                "date": "2026-12-01",
                "start_time": "09:00",
                "end_time": "10:00",
                "capacity": "6",
            },
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(TimeBlock.objects.exists())


class TimeBlockListTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username="admin-profesor",
            password="test-pass-123",
            role=User.Role.ADMIN,
        )
        cls.student = User.objects.create_user(
            username="student-ana",
            password="test-pass-123",
        )

    def setUp(self):
        self.client.force_login(self.admin)
        self.today = timezone.localdate()
        self.tomorrow = self.today + timedelta(days=1)
        self.yesterday = self.today - timedelta(days=1)

    def test_upcoming_blocks_are_grouped_by_date(self):
        today_block = TimeBlock.objects.create(
            date=self.today,
            start_time=time(9, 0),
            end_time=time(10, 0),
            created_by=self.admin,
        )
        TimeBlock.objects.create(
            date=self.today,
            start_time=time(11, 0),
            end_time=time(12, 0),
            created_by=self.admin,
        )
        TimeBlock.objects.create(
            date=self.tomorrow,
            start_time=time(9, 0),
            end_time=time(10, 0),
            created_by=self.admin,
        )
        past_block = TimeBlock.objects.create(
            date=self.yesterday,
            start_time=time(9, 0),
            end_time=time(10, 0),
            created_by=self.admin,
        )
        Reservation.objects.create(student=self.student, block=today_block)

        response = self.client.get(reverse("scheduling:time_block_list"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "scheduling/time_block_list.html")
        self.assertEqual(
            [group["date"] for group in response.context["grouped_blocks"]],
            [self.today, self.tomorrow],
        )
        self.assertEqual(
            len(response.context["grouped_blocks"][0]["blocks"]),
            2,
        )
        self.assertContains(response, "1/6")
        self.assertNotIn(past_block, response.context["grouped_blocks"][0]["blocks"])


class TimeBlockClosureTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username="admin-profesor",
            password="test-pass-123",
            role=User.Role.ADMIN,
        )
        cls.student_one = User.objects.create_user(
            username="student-ana",
            password="test-pass-123",
            first_name="Ana",
            last_name="Pérez",
        )
        cls.student_two = User.objects.create_user(
            username="student-bruno",
            password="test-pass-123",
            first_name="Bruno",
            last_name="Díaz",
        )
        cls.cancelled_student = User.objects.create_user(
            username="student-carla",
            password="test-pass-123",
            first_name="Carla",
            last_name="Soto",
        )
        cls.block = TimeBlock.objects.create(
            date=timezone.localdate() + timedelta(days=1),
            start_time=time(9, 0),
            end_time=time(10, 0),
            created_by=cls.admin,
        )
        Reservation.objects.create(student=cls.student_one, block=cls.block)
        Reservation.objects.create(student=cls.student_two, block=cls.block)
        Reservation.objects.create(
            student=cls.cancelled_student,
            block=cls.block,
            cancelled_at=timezone.now(),
        )

    def setUp(self):
        self.client.force_login(self.admin)

    def test_close_confirmation_warns_about_affected_students(self):
        response = self.client.get(
            reverse("scheduling:time_block_close", args=[self.block.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "scheduling/time_block_close.html")
        self.assertContains(
            response,
            "Si lo cierras, estos alumnos se verán afectados:",
        )
        self.assertContains(response, "Ana Pérez")
        self.assertContains(response, "Bruno Díaz")
        self.assertNotContains(response, "Carla Soto")

        self.block.refresh_from_db()
        self.assertTrue(self.block.is_open)

    def test_confirming_close_closes_the_block(self):
        response = self.client.post(
            reverse("scheduling:time_block_close", args=[self.block.pk])
        )

        self.assertRedirects(response, reverse("scheduling:time_block_list"))
        self.block.refresh_from_db()
        self.assertFalse(self.block.is_open)
        self.assertEqual(self.block.reservations.count(), 3)

    def test_reopen_view_reopens_the_block(self):
        self.block.is_open = False
        self.block.save(update_fields=["is_open"])

        response = self.client.post(
            reverse("scheduling:time_block_reopen", args=[self.block.pk])
        )

        self.assertRedirects(response, reverse("scheduling:time_block_list"))
        self.block.refresh_from_db()
        self.assertTrue(self.block.is_open)

    def test_close_without_reservations_has_no_warning_list(self):
        empty_block = TimeBlock.objects.create(
            date=timezone.localdate() + timedelta(days=2),
            start_time=time(9, 0),
            end_time=time(10, 0),
            created_by=self.admin,
        )

        response = self.client.get(
            reverse("scheduling:time_block_close", args=[empty_block.pk])
        )

        self.assertContains(response, "Este bloque no tiene reservas activas.")
        self.assertNotContains(response, "se verán afectados")


class BookingServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username="admin-profesor",
            password="test-pass-123",
            role=User.Role.ADMIN,
        )
        cls.student = User.objects.create_user(
            username="student-ana",
            password="test-pass-123",
        )
        cls.other_student = User.objects.create_user(
            username="student-bruno",
            password="test-pass-123",
        )
        cls.third_student = User.objects.create_user(
            username="student-carla",
            password="test-pass-123",
        )
        cls.block = TimeBlock.objects.create(
            date=timezone.localdate() + timedelta(days=1),
            start_time=time(9, 0),
            end_time=time(10, 0),
            capacity=2,
            created_by=cls.admin,
        )

    def test_book_block_creates_active_reservation(self):
        reservation = book_block(student=self.student, block=self.block)

        self.assertEqual(reservation.student, self.student)
        self.assertEqual(reservation.block, self.block)
        self.assertIsNone(reservation.cancelled_at)
        self.assertEqual(self.block.spots_left, 1)

    def test_book_block_rejects_full_block(self):
        Reservation.objects.create(student=self.student, block=self.block)
        Reservation.objects.create(student=self.other_student, block=self.block)

        with self.assertRaises(BookingError) as raised:
            book_block(student=self.third_student, block=self.block)

        self.assertEqual(raised.exception.code, "full")
        self.assertEqual(self.block.spots_taken(), 2)
        self.assertFalse(
            Reservation.objects.filter(student=self.third_student).exists()
        )

    def test_book_block_rejects_closed_block(self):
        self.block.is_open = False
        self.block.save(update_fields=["is_open"])

        with self.assertRaises(BookingError) as raised:
            book_block(student=self.student, block=self.block)

        self.assertEqual(raised.exception.code, "closed")
        self.assertFalse(Reservation.objects.filter(block=self.block).exists())

    def test_book_block_rejects_double_booking(self):
        book_block(student=self.student, block=self.block)

        with self.assertRaises(BookingError) as raised:
            book_block(student=self.student, block=self.block)

        self.assertEqual(raised.exception.code, "already_booked")
        self.assertEqual(
            Reservation.objects.filter(
                student=self.student,
                block=self.block,
                cancelled_at__isnull=True,
            ).count(),
            1,
        )

    def test_cancel_reservation_frees_a_spot(self):
        reservation = book_block(student=self.student, block=self.block)
        self.assertEqual(self.block.spots_left, 1)

        cancel_reservation(student=self.student, block=self.block)

        reservation.refresh_from_db()
        self.assertIsNotNone(reservation.cancelled_at)
        self.assertEqual(self.block.spots_left, 2)

    def test_cancel_without_active_reservation_is_rejected(self):
        with self.assertRaises(BookingError) as raised:
            cancel_reservation(student=self.student, block=self.block)

        self.assertEqual(raised.exception.code, "not_booked")

    def test_book_block_logs_student_activity(self):
        book_block(student=self.student, block=self.block)

        event = StudentActivityLog.objects.get(
            student=self.student,
            action_type=StudentActivityLog.ActionType.BOOKING_CREATED,
        )
        self.assertEqual(event.actor, self.student)
        self.assertIn(
            self.block.date.strftime("%d/%m/%Y"),
            event.description,
        )
        self.assertIn(
            self.block.start_time.strftime("%H:%M"),
            event.description,
        )

    def test_failed_booking_does_not_log_activity(self):
        self.block.is_open = False
        self.block.save(update_fields=["is_open"])

        with self.assertRaises(BookingError):
            book_block(student=self.student, block=self.block)

        self.assertFalse(StudentActivityLog.objects.exists())

    def test_cancel_reservation_logs_student_activity(self):
        book_block(student=self.student, block=self.block)

        cancel_reservation(student=self.student, block=self.block)

        event = StudentActivityLog.objects.get(
            student=self.student,
            action_type=StudentActivityLog.ActionType.BOOKING_CANCELED,
        )
        self.assertEqual(event.actor, self.student)
        self.assertIn(
            self.block.date.strftime("%d/%m/%Y"),
            event.description,
        )


class StudentReservationViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username="admin-profesor",
            password="test-pass-123",
            role=User.Role.ADMIN,
        )
        cls.student = User.objects.create_user(
            username="student-ana",
            password="test-pass-123",
        )
        cls.other_student = User.objects.create_user(
            username="student-bruno",
            password="test-pass-123",
        )
        today = timezone.localdate()
        cls.block = TimeBlock.objects.create(
            date=today + timedelta(days=1),
            start_time=time(9, 0),
            end_time=time(10, 0),
            capacity=2,
            created_by=cls.admin,
        )
        cls.closed_block = TimeBlock.objects.create(
            date=today + timedelta(days=1),
            start_time=time(8, 0),
            end_time=time(9, 0),
            is_open=False,
            created_by=cls.admin,
        )
        cls.past_block = TimeBlock.objects.create(
            date=today - timedelta(days=1),
            start_time=time(7, 0),
            end_time=time(8, 0),
            created_by=cls.admin,
        )

    def setUp(self):
        self.client.force_login(self.student)

    def test_list_shows_only_upcoming_open_blocks(self):
        response = self.client.get(reverse("student_reservations"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "student/reservations.html")
        self.assertContains(response, "2 de 2 cupos disponibles")
        self.assertNotContains(response, "08:00")
        self.assertNotContains(response, "07:00")

    def test_full_block_shows_sin_disponibilidad(self):
        self.block.capacity = 1
        self.block.save(update_fields=["capacity"])
        Reservation.objects.create(student=self.student, block=self.block)

        self.client.force_login(self.other_student)
        response = self.client.get(reverse("student_reservations"))

        self.assertContains(response, "Sin disponibilidad")
        self.assertNotContains(response, ">Reservar<")

    def test_own_reservation_shows_cancel_button(self):
        Reservation.objects.create(student=self.student, block=self.block)

        response = self.client.get(reverse("student_reservations"))

        self.assertContains(response, "Reservado")
        self.assertContains(response, "Cancelar reserva")

    def test_another_students_reservation_is_not_shown_as_own(self):
        Reservation.objects.create(student=self.other_student, block=self.block)

        response = self.client.get(reverse("student_reservations"))

        self.assertContains(response, "1 de 2 cupos disponibles")
        self.assertNotContains(response, "Cancelar reserva")
        self.assertContains(response, "Reservar")

    def test_htmx_booking_returns_only_the_swapped_card(self):
        response = self.client.post(
            reverse("student_book_block", args=[self.block.pk]),
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "student/_time_block_card.html")
        self.assertContains(response, f'id="time-block-{self.block.pk}"')
        self.assertContains(response, "Cancelar reserva")
        self.assertNotContains(response, "<html")
        self.assertTrue(
            Reservation.objects.filter(
                student=self.student,
                block=self.block,
                cancelled_at__isnull=True,
            ).exists()
        )

    def test_booking_without_htmx_redirects(self):
        response = self.client.post(reverse("student_book_block", args=[self.block.pk]))

        self.assertRedirects(response, reverse("student_reservations"))
        self.assertTrue(
            Reservation.objects.filter(
                student=self.student,
                block=self.block,
                cancelled_at__isnull=True,
            ).exists()
        )

    def test_htmx_cancel_frees_the_spot(self):
        Reservation.objects.create(student=self.student, block=self.block)

        response = self.client.post(
            reverse("student_cancel_reservation", args=[self.block.pk]),
            HTTP_HX_REQUEST="true",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "student/_time_block_card.html")
        self.assertContains(response, "2 de 2 cupos disponibles")
        self.assertContains(response, "Reservar")
        self.assertFalse(
            Reservation.objects.filter(
                student=self.student,
                block=self.block,
                cancelled_at__isnull=True,
            ).exists()
        )

    def test_booking_a_full_block_returns_warning(self):
        self.block.capacity = 1
        self.block.save(update_fields=["capacity"])
        Reservation.objects.create(student=self.other_student, block=self.block)

        response = self.client.post(
            reverse("student_book_block", args=[self.block.pk]),
            HTTP_HX_REQUEST="true",
        )

        self.assertContains(response, "Sin disponibilidad para este horario.")
        self.assertFalse(Reservation.objects.filter(student=self.student).exists())

    def test_admin_cannot_access_student_reservations(self):
        self.client.force_login(self.admin)

        response = self.client.get(reverse("student_reservations"))

        self.assertEqual(response.status_code, 403)


@skipUnlessDBFeature("has_select_for_update")
class BookingConcurrencyTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.admin = User.objects.create_user(
            username="admin-profesor",
            password="test-pass-123",
            role=User.Role.ADMIN,
        )
        self.block = TimeBlock.objects.create(
            date=timezone.localdate() + timedelta(days=1),
            start_time=time(9, 0),
            end_time=time(10, 0),
            capacity=6,
            created_by=self.admin,
        )
        self.students = [
            User.objects.create_user(
                username=f"student-concurrent-{index}",
                password="test-pass-123",
            )
            for index in range(8)
        ]

    def test_only_six_concurrent_bookings_succeed(self):
        barrier = threading.Barrier(len(self.students))
        results = []
        results_lock = threading.Lock()

        def worker(student_id):
            barrier.wait()
            try:
                student = User.objects.get(pk=student_id)
                book_block(student=student, block=self.block)
                outcome = "booked"
            except BookingError:
                outcome = "rejected"
            finally:
                connection.close()
            with results_lock:
                results.append(outcome)

        threads = [
            threading.Thread(target=worker, args=(student.pk,))
            for student in self.students
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual(results.count("booked"), 6)
        self.assertEqual(results.count("rejected"), 2)
        self.assertEqual(
            Reservation.objects.filter(
                block=self.block,
                cancelled_at__isnull=True,
            ).count(),
            6,
        )
