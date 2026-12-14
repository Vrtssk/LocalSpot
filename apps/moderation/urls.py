from django.urls import path

from apps.moderation import views

app_name = "moderation"

urlpatterns = [
    path("listings/<int:pk>/report/", views.report_create_view, name="report_create"),
    path("moderation/queue/", views.moderation_queue_view, name="queue"),
    path(
        "moderation/listings/<int:pk>/decision/",
        views.listing_decision_view,
        name="listing_decision",
    ),
    path("moderation/reports/", views.moderation_reports_view, name="reports"),
    path(
        "moderation/reports/<int:pk>/resolve/",
        views.report_resolve_view,
        name="report_resolve",
    ),
]
