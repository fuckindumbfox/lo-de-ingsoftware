from django.contrib import admin

from .models import Reservation, TimeBlock


@admin.register(TimeBlock)
class TimeBlockAdmin(admin.ModelAdmin):
    list_display = (
        "date",
        "start_time",
        "end_time",
        "capacity",
        "spots_taken",
        "spots_left",
        "is_open",
    )
    list_filter = ("date", "is_open")
    search_fields = ("date",)


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = ("student", "block", "created_at", "cancelled_at")
    list_filter = ("cancelled_at", "block__date")
    search_fields = (
        "student__username",
        "student__first_name",
        "student__last_name",
    )
