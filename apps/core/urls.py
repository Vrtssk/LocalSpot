from django.urls import path

from apps.core.views import health_view

app_name = "core"

urlpatterns = [
    path("health/", health_view, name="health"),
]
