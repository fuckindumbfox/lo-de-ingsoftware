"""Project-level views for the PWA shell."""

from django.shortcuts import render
from django.template.response import TemplateResponse
from django.views.decorators.cache import never_cache


@never_cache
def service_worker(request):
    """Serve the Workbox service worker from the site root."""
    response = TemplateResponse(
        request,
        "sw.js",
        content_type="application/javascript",
    )
    response["Service-Worker-Allowed"] = "/"
    return response


def offline(request):
    """Standalone page shown when the browser cannot reach the network."""
    return render(request, "offline.html")
