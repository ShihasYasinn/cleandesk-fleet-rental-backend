"""Django Admin configuration for Booking records."""

from django.contrib import admin

from bookings.models import Booking


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    """Admin configuration for bookings."""

    list_display = (
        "id",
        "vehicle",
        "coordinator",
        "customer_name",
        "start_date",
        "end_date",
        "total_amount",
        "coordinator_incentive",
        "status",
        "payment_ref",
        "created_at",
    )
    list_filter = ("status", "start_date", "end_date")
    search_fields = (
        "customer_name",
        "customer_phone",
        "payment_ref",
        "vehicle__registration_number",
        "coordinator__email",
    )
    ordering = ("-created_at",)
    readonly_fields = ("created_at",)
