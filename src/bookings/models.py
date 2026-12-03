"""Booking model for multi-day vehicle reservations and coordinator incentives."""

from decimal import Decimal
from typing import Any

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class Booking(models.Model):
    """Reservation linking a Vehicle, a Booking Coordinator, customer details, and pricing."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        CONFIRMED = "CONFIRMED", "Confirmed"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    ACTIVE_BLOCKING_STATUSES: tuple[str, ...] = (Status.PENDING, Status.CONFIRMED)

    ALLOWED_TRANSITIONS: dict[str, set[str]] = {
        Status.PENDING: {Status.CONFIRMED, Status.CANCELLED},
        Status.CONFIRMED: {Status.COMPLETED, Status.CANCELLED},
        Status.COMPLETED: set(),
        Status.CANCELLED: set(),
    }

    vehicle = models.ForeignKey(
        "vehicles.Vehicle",
        on_delete=models.PROTECT,
        related_name="bookings",
    )
    coordinator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="bookings",
    )
    customer_name = models.CharField(max_length=150)
    customer_phone = models.CharField(max_length=20)
    start_date = models.DateField(db_index=True)
    end_date = models.DateField(db_index=True)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)
    coordinator_incentive = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    payment_ref = models.CharField(
        max_length=120,
        blank=True,
        null=True,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "bookings"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["vehicle", "status", "start_date", "end_date"]),
            models.Index(fields=["coordinator", "status"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_date__gte=models.F("start_date")),
                name="booking_end_date_gte_start_date",
            ),
            models.CheckConstraint(
                condition=models.Q(total_amount__gte=Decimal("0.00")),
                name="booking_total_amount_non_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(coordinator_incentive__gte=Decimal("0.00")),
                name="booking_incentive_non_negative",
            ),
        ]

    @classmethod
    def normalize_status(cls, value: str) -> str:
        """Normalize booking status string case-insensitively."""
        if not isinstance(value, str) or not value.strip():
            raise ValidationError(
                "Status is required. Allowed values: PENDING, CONFIRMED, COMPLETED, CANCELLED."
            )
        cleaned = value.strip().upper()
        if cleaned not in cls.Status.values:
            raise ValidationError(
                f"Invalid status '{value}'. Allowed values: PENDING, CONFIRMED, COMPLETED, CANCELLED."
            )
        return cleaned

    def can_transition_to(self, target_status: str) -> bool:
        """Return True if transitioning from current status to `target_status` is permitted."""
        return target_status in self.ALLOWED_TRANSITIONS.get(self.status, set())

    @property
    def rental_days(self) -> int:
        """Return inclusive rental duration in days."""
        return (self.end_date - self.start_date).days + 1

    def clean(self) -> None:
        super().clean()
        if self.customer_name:
            self.customer_name = self.customer_name.strip()
        if self.customer_phone:
            self.customer_phone = self.customer_phone.strip()
        if self.payment_ref is not None:
            cleaned_ref = self.payment_ref.strip()
            self.payment_ref = cleaned_ref or None
        if self.status:
            self.status = self.normalize_status(self.status)
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError("End date cannot be earlier than start date.")

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"Booking #{self.pk} - {self.vehicle.registration_number} ({self.status})"
