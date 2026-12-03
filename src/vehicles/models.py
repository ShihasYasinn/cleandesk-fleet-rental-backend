"""Vehicle inventory model for multi-branch fleet operations."""

from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db import models


class Vehicle(models.Model):
    """Fleet vehicle belonging to a branch with category, pricing, and status."""

    class Category(models.TextChoices):
        SEDAN = "SEDAN", "Sedan"
        SUV = "SUV", "SUV"
        COMMERCIAL = "COMMERCIAL", "Commercial"
        LUXURY = "LUXURY", "Luxury"

    class Status(models.TextChoices):
        AVAILABLE = "AVAILABLE", "Available"
        MAINTENANCE = "MAINTENANCE", "Maintenance"
        INACTIVE = "INACTIVE", "Inactive"

    branch_name = models.CharField(max_length=120, db_index=True)
    registration_number = models.CharField(max_length=50, unique=True)
    model_name = models.CharField(max_length=150)
    category = models.CharField(
        max_length=20,
        choices=Category.choices,
        db_index=True,
    )
    daily_rate = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.AVAILABLE,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "vehicles"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["branch_name", "category", "status"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(daily_rate__gt=Decimal("0.00")),
                name="vehicle_daily_rate_positive",
            ),
        ]

    @classmethod
    def normalize_category(cls, value: str) -> str:
        """Normalize category string case-insensitively."""
        if not isinstance(value, str) or not value.strip():
            raise ValidationError(
                "Category is required. Allowed values: SEDAN, SUV, COMMERCIAL, LUXURY."
            )
        cleaned = value.strip().upper()
        if cleaned not in cls.Category.values:
            raise ValidationError(
                f"Invalid category '{value}'. Allowed values: SEDAN, SUV, COMMERCIAL, LUXURY."
            )
        return cleaned

    @classmethod
    def normalize_status(cls, value: str) -> str:
        """Normalize vehicle status string case-insensitively."""
        if not isinstance(value, str) or not value.strip():
            raise ValidationError(
                "Status is required. Allowed values: AVAILABLE, MAINTENANCE, INACTIVE."
            )
        cleaned = value.strip().upper()
        if cleaned not in cls.Status.values:
            raise ValidationError(
                f"Invalid status '{value}'. Allowed values: AVAILABLE, MAINTENANCE, INACTIVE."
            )
        return cleaned

    def clean(self) -> None:
        super().clean()
        if self.branch_name:
            self.branch_name = self.branch_name.strip()
        if self.registration_number:
            self.registration_number = self.registration_number.strip().upper()
        if self.model_name:
            self.model_name = self.model_name.strip()
        if self.category:
            self.category = self.normalize_category(self.category)
        if self.status:
            self.status = self.normalize_status(self.status)

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.model_name} ({self.registration_number}) - {self.branch_name}"
