from datetime import date, time

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from accounts.models import User

from .models import Reservation, TimeBlock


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
