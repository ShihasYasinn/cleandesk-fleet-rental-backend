"""Django Admin configuration for Vehicle inventory."""

from django.contrib import admin

from vehicles.models import Vehicle


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    """Admin configuration for vehicles."""

    list_display = (
        "id",
        "registration_number",
        "model_name",
        "category",
        "branch_name",
        "daily_rate",
        "status",
        "created_at",
    )
    list_filter = ("branch_name", "category", "status")
    search_fields = ("registration_number", "model_name", "branch_name")
    ordering = ("-created_at",)
    readonly_fields = ("created_at",)
