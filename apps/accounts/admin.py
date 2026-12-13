from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from apps.accounts.models import PasswordResetToken, User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "email", "role", "city", "is_active", "is_staff")
    list_filter = ("role", "is_staff", "is_active")
    search_fields = ("username", "email", "city")
    fieldsets = UserAdmin.fieldsets + (("LocalSpot", {"fields": ("role", "city")}),)
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("LocalSpot", {"fields": ("email", "role", "city")}),
    )


@admin.register(PasswordResetToken)
class PasswordResetTokenAdmin(admin.ModelAdmin):
    list_display = ("user", "expires_at", "used_at", "created_at")
    list_filter = ("used_at", "created_at")
    search_fields = ("user__username", "user__email")
    readonly_fields = ("user", "token_hash", "expires_at", "used_at", "created_at")
