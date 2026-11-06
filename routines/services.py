from django.db import transaction

from .models import Routine, RoutineItem


@transaction.atomic
def create_routine_version(
    *,
    student,
    created_by,
    previous,
    notes,
    items,
    kind=Routine.Kind.ASSIGNED,
):
    """Create a new routine version and deprecate the previous one."""
    if previous is not None:
        previous.is_current = False
        previous.save(update_fields=["is_current"])

    routine = Routine.objects.create(
        student=student,
        created_by=created_by,
        kind=kind,
        notes=notes,
        is_current=True,
        replaces=previous,
    )

    for order, item in enumerate(items, start=1):
        RoutineItem.objects.create(
            routine=routine,
            exercise=item["exercise"],
            sets=item["sets"],
            load=item["load"],
            order=order,
        )

    return routine
