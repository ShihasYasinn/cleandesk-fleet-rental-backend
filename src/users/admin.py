"""Django Admin configuration for the custom User model."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from users.models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Admin configuration tailored for email-based custom User."""

    model = User
    ordering = ("-created_at",)
    list_display = ("id", "email", "name", "role", "branch_name", "is_active", "is_staff", "created_at")
    list_filter = ("role", "branch_name", "is_active", "is_staff")
    search_fields = ("email", "name", "branch_name")
    readonly_fields = ("created_at", "last_login")

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Profile", {"fields": ("name", "role", "branch_name")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Audit", {"fields": ("last_login", "created_at")}),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "name", "branch_name", "role", "password1", "password2", "is_staff", "is_active"),
            },
        ),
    )
