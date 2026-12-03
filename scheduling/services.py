from django.db import transaction
from django.utils import timezone

from accounts.models import StudentActivityLog
from accounts.services import log_activity

from .models import Reservation, TimeBlock


def _block_label(block):
    return f"{block.date:%d/%m/%Y} de {block.start_time:%H:%M} a {block.end_time:%H:%M}"


class BookingError(Exception):
    """Raised when a booking action cannot be completed."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


@transaction.atomic
def book_block(*, student, block):
    """Create an active reservation if the block is open and has a free spot."""
    locked_block = TimeBlock.objects.select_for_update().get(pk=block.pk)

    if not locked_block.is_open:
        raise BookingError("closed")

    already_booked = locked_block.reservations.filter(
        student=student,
        cancelled_at__isnull=True,
    ).exists()
    if already_booked:
        raise BookingError("already_booked")

    if locked_block.spots_taken() >= locked_block.capacity:
        raise BookingError("full")

    reservation = Reservation.objects.create(student=student, block=locked_block)
    log_activity(
        student=student,
        actor=student,
        action_type=StudentActivityLog.ActionType.BOOKING_CREATED,
        description=(
            f"Reserva creada para el bloque del {_block_label(locked_block)}."
        ),
    )
    return reservation


@transaction.atomic
def cancel_reservation(*, student, block):
    """Cancel the student's active reservation on the given block."""
    reservation = (
        Reservation.objects.select_for_update()
        .filter(
            student=student,
            block=block,
            cancelled_at__isnull=True,
        )
        .first()
    )
    if reservation is None:
        raise BookingError("not_booked")

    reservation.cancelled_at = timezone.now()
    reservation.save(update_fields=["cancelled_at"])
    log_activity(
        student=student,
        actor=student,
        action_type=StudentActivityLog.ActionType.BOOKING_CANCELED,
        description=(f"Reserva cancelada del bloque del {_block_label(block)}."),
    )
    return reservation
