"""Serializers for Vehicle fleet endpoints."""

from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from commons.services import AppException
from vehicles.models import Vehicle


class VehicleResponseSerializer(serializers.ModelSerializer):
    """Read serializer for vehicle records."""

    class Meta:
        model = Vehicle
        fields = (
            "id",
            "branch_name",
            "registration_number",
            "model_name",
            "category",
            "daily_rate",
            "status",
            "created_at",
        )
        read_only_fields = fields


class VehicleCreateSerializer(serializers.Serializer):
    """Input serializer for creating a vehicle."""

    branch_name = serializers.CharField(max_length=120, required=False)
    registration_number = serializers.CharField(max_length=50)
    model_name = serializers.CharField(max_length=150)
    category = serializers.CharField(max_length=20)
    daily_rate = serializers.DecimalField(max_digits=10, decimal_places=2)
    status = serializers.CharField(max_length=20, required=False, default=Vehicle.Status.AVAILABLE)

    def validate_branch_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Branch name cannot be blank.")
        return cleaned

    def validate_registration_number(self, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized:
            raise serializers.ValidationError("Registration number cannot be blank.")
        if Vehicle.objects.filter(registration_number=normalized).exists():
            raise AppException("DUPLICATE_REGISTRATION")
        return normalized

    def validate_model_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Model name cannot be blank.")
        return cleaned

    def validate_category(self, value: str) -> str:
        try:
            return Vehicle.normalize_category(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages[0]) from exc

    def validate_status(self, value: str) -> str:
        try:
            return Vehicle.normalize_status(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages[0]) from exc

    def validate_daily_rate(self, value: Decimal) -> Decimal:
        if value <= Decimal("0.00"):
            raise serializers.ValidationError("Daily rate must be greater than zero.")
        return value


class VehicleUpdateSerializer(serializers.Serializer):
    """Input serializer for editing a vehicle (supports partial updates)."""

    branch_name = serializers.CharField(max_length=120, required=False)
    registration_number = serializers.CharField(max_length=50, required=False)
    model_name = serializers.CharField(max_length=150, required=False)
    category = serializers.CharField(max_length=20, required=False)
    daily_rate = serializers.DecimalField(max_digits=10, decimal_places=2, required=False)
    status = serializers.CharField(max_length=20, required=False)

    def validate_branch_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Branch name cannot be blank.")
        return cleaned

    def validate_registration_number(self, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized:
            raise serializers.ValidationError("Registration number cannot be blank.")
        qs = Vehicle.objects.filter(registration_number=normalized)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise AppException("DUPLICATE_REGISTRATION")
        return normalized

    def validate_model_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Model name cannot be blank.")
        return cleaned

    def validate_category(self, value: str) -> str:
        try:
            return Vehicle.normalize_category(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages[0]) from exc

    def validate_status(self, value: str) -> str:
        try:
            return Vehicle.normalize_status(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages[0]) from exc

    def validate_daily_rate(self, value: Decimal) -> Decimal:
        if value <= Decimal("0.00"):
            raise serializers.ValidationError("Daily rate must be greater than zero.")
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if not attrs:
            raise serializers.ValidationError("Provide at least one field to update.")
        return attrs
