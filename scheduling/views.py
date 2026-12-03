from itertools import groupby

from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import admin_required

from .forms import TimeBlockForm
from .models import TimeBlock


@admin_required
def time_block_list(request):
    blocks = (
        TimeBlock.objects.filter(date__gte=timezone.localdate())
        .annotate(
            taken=Count(
                "reservations",
                filter=Q(reservations__cancelled_at__isnull=True),
            )
        )
        .order_by("date", "start_time")
    )
    grouped = [
        {"date": day, "blocks": list(day_blocks)}
        for day, day_blocks in groupby(blocks, key=lambda block: block.date)
    ]

    return render(
        request,
        "scheduling/time_block_list.html",
        {"grouped_blocks": grouped},
    )


@admin_required
def time_block_create(request):
    if request.method == "POST":
        form = TimeBlockForm(request.POST)
        if form.is_valid():
            block = form.save(commit=False)
            block.created_by = request.user
            block.save()
            messages.success(request, "Bloque horario creado correctamente.")
            return redirect("scheduling:time_block_list")
    else:
        form = TimeBlockForm()

    return render(
        request,
        "scheduling/time_block_form.html",
        {"form": form, "title": "Nuevo bloque horario"},
    )


@admin_required
def time_block_update(request, pk):
    block = get_object_or_404(TimeBlock, pk=pk)

    if request.method == "POST":
        form = TimeBlockForm(request.POST, instance=block)
        if form.is_valid():
            form.save()
            messages.success(request, "Bloque horario actualizado correctamente.")
            return redirect("scheduling:time_block_list")
    else:
        form = TimeBlockForm(instance=block)

    return render(
        request,
        "scheduling/time_block_form.html",
        {"form": form, "title": "Editar bloque horario", "time_block": block},
    )


@admin_required
def time_block_close(request, pk):
    block = get_object_or_404(TimeBlock, pk=pk)

    if request.method == "POST":
        block.is_open = False
        block.save(update_fields=["is_open"])
        messages.success(request, "Bloque horario cerrado.")
        return redirect("scheduling:time_block_list")

    reservations = block.reservations.filter(cancelled_at__isnull=True).select_related(
        "student"
    )

    return render(
        request,
        "scheduling/time_block_close.html",
        {"time_block": block, "reservations": reservations},
    )


@admin_required
@require_POST
def time_block_reopen(request, pk):
    block = get_object_or_404(TimeBlock, pk=pk)
    block.is_open = True
    block.save(update_fields=["is_open"])
    messages.success(request, "Bloque horario reabierto.")
    return redirect("scheduling:time_block_list")
