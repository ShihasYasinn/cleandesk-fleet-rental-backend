"""Serializers for Booking endpoints."""

from datetime import date
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from rest_framework import serializers

from bookings.models import Booking
from commons.services import AppException


class BookingVehicleSummarySerializer(serializers.Serializer):
    """Lightweight vehicle snapshot embedded in booking responses."""

    id = serializers.IntegerField()
    branch_name = serializers.CharField()
    registration_number = serializers.CharField()
    model_name = serializers.CharField()
    category = serializers.CharField()
    daily_rate = serializers.DecimalField(max_digits=10, decimal_places=2)
    status = serializers.CharField()


class BookingResponseSerializer(serializers.ModelSerializer):
    """Read serializer for booking records."""

    vehicle_id = serializers.IntegerField(read_only=True)
    coordinator_id = serializers.IntegerField(read_only=True)
    coordinator_name = serializers.CharField(source="coordinator.name", read_only=True)
    coordinator_email = serializers.EmailField(source="coordinator.email", read_only=True)
    vehicle = BookingVehicleSummarySerializer(read_only=True)
    rental_days = serializers.IntegerField(read_only=True)

    class Meta:
        model = Booking
        fields = (
            "id",
            "vehicle_id",
            "vehicle",
            "coordinator_id",
            "coordinator_name",
            "coordinator_email",
            "customer_name",
            "customer_phone",
            "start_date",
            "end_date",
            "rental_days",
            "total_amount",
            "coordinator_incentive",
            "status",
            "payment_ref",
            "created_at",
        )
        read_only_fields = fields


class BookingCreateSerializer(serializers.Serializer):
    """Input serializer for creating a multi-day booking."""

    vehicle_id = serializers.IntegerField(min_value=1)
    customer_name = serializers.CharField(max_length=150)
    customer_phone = serializers.CharField(max_length=20)
    start_date = serializers.DateField()
    end_date = serializers.DateField()

    def validate_customer_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Customer name cannot be blank.")
        return cleaned

    def validate_customer_phone(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Customer phone cannot be blank.")
        return cleaned

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        start_date: date = attrs["start_date"]
        end_date: date = attrs["end_date"]

        if end_date < start_date:
            raise AppException(
                "INVALID_DATE_RANGE",
                message="End date cannot be earlier than start date.",
            )

        if start_date < timezone.localdate():
            raise AppException(
                "INVALID_DATE_RANGE",
                message="Start date cannot be in the past.",
            )

        return attrs


class BookingStatusUpdateSerializer(serializers.Serializer):
    """Input serializer for Manager booking confirmation/cancellation/completion."""

    status = serializers.CharField(max_length=20)

    def validate_status(self, value: str) -> str:
        try:
            return Booking.normalize_status(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages[0]) from exc


class BookingPaymentSerializer(serializers.Serializer):
    """Input serializer for simulated Razorpay order/payment confirmation callback."""

    razorpay_order_id = serializers.CharField(max_length=120, required=False, allow_blank=False)
    razorpay_payment_id = serializers.CharField(max_length=120, required=False, allow_blank=False)
    razorpay_signature = serializers.CharField(max_length=255, required=False, allow_blank=False)
    auto_confirm = serializers.BooleanField(required=False, default=True)
