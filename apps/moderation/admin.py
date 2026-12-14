from django.contrib import admin

from apps.moderation.models import Report


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ("id", "listing", "reporter", "reason", "status", "resolved_by", "created_at")
    list_filter = ("status", "reason", "created_at")
    search_fields = ("listing__title", "reporter__username", "comment")
