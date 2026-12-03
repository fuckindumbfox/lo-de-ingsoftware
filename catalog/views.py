from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import admin_required

from .forms import ExerciseForm
from .models import Exercise

PAGE_SIZE = 25


@admin_required
def exercise_list(request):
    query = (request.GET.get("q") or request.POST.get("q") or "").strip()
    exercises = Exercise.objects.all()
    if query:
        exercises = exercises.filter(name__icontains=query)

    paginator = Paginator(exercises, PAGE_SIZE)
    page_obj = paginator.get_page(request.GET.get("page"))

    is_htmx = request.headers.get("HX-Request") == "true"
    template_name = (
        "catalog/_exercise_list.html" if is_htmx else "catalog/exercise_list.html"
    )
    context = {
        "exercises": page_obj.object_list,
        "page_obj": page_obj,
        "page_range": paginator.get_elided_page_range(page_obj.number),
        "query": query,
    }
    return render(request, template_name, context)


@admin_required
def exercise_create(request):
    if request.method == "POST":
        form = ExerciseForm(request.POST)
        if form.is_valid():
            exercise = form.save()
            messages.success(
                request,
                f'El ejercicio "{exercise.name}" fue creado correctamente.',
            )
            return redirect("catalog:exercise_list")
    else:
        form = ExerciseForm()

    return render(
        request,
        "catalog/exercise_form.html",
        {"form": form, "title": "Nuevo ejercicio"},
    )


@admin_required
def exercise_update(request, pk):
    exercise = get_object_or_404(Exercise, pk=pk)

    if request.method == "POST":
        form = ExerciseForm(request.POST, instance=exercise)
        if form.is_valid():
            exercise = form.save()
            messages.success(
                request,
                f'El ejercicio "{exercise.name}" fue actualizado correctamente.',
            )
            return redirect("catalog:exercise_list")
    else:
        form = ExerciseForm(instance=exercise)

    return render(
        request,
        "catalog/exercise_form.html",
        {"form": form, "title": "Editar ejercicio", "exercise": exercise},
    )


@admin_required
@require_POST
def exercise_activate(request, pk):
    exercise = get_object_or_404(Exercise, pk=pk)
    exercise.activate()
    messages.success(
        request,
        f'El ejercicio "{exercise.name}" fue activado.',
    )
    return redirect("catalog:exercise_list")


@admin_required
@require_POST
def exercise_deactivate(request, pk):
    exercise = get_object_or_404(Exercise, pk=pk)
    exercise.deactivate()
    messages.success(
        request,
        f'El ejercicio "{exercise.name}" fue desactivado.',
    )
    return redirect("catalog:exercise_list")
