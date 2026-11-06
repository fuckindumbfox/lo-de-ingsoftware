from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.generic import TemplateView

from .decorators import admin_required, student_required
from .forms import SpanishAuthenticationForm
from .mixins import AdminRequiredMixin, StudentRequiredMixin
from .models import User


class RoleBasedLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = SpanishAuthenticationForm
    redirect_authenticated_user = True

    def get_success_url(self):
        redirect_url = self.get_redirect_url()
        if redirect_url:
            return redirect_url
        if self.request.user.role == User.Role.ADMIN:
            return reverse("panel_home")
        return reverse("student_home")


def home_redirect(request):
    if not request.user.is_authenticated:
        return redirect("login")
    if request.user.role == User.Role.ADMIN:
        return redirect("panel_home")
    return redirect("student_home")


class PanelHomeView(AdminRequiredMixin, TemplateView):
    template_name = "panel/home.html"


class StudentHomeView(StudentRequiredMixin, TemplateView):
    template_name = "student/home.html"


@admin_required
def panel_placeholder(request, section):
    return render(request, "shared/placeholder.html", {"section": section})


@student_required
def student_placeholder(request, section):
    return render(request, "shared/placeholder.html", {"section": section})
