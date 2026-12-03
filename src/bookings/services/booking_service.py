"""Business logic service layer for booking workflow, availability, and incentives."""

from dataclasses import asdict
from typing import Any, Optional

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import QuerySet
from rest_framework import status as http_status
from rest_framework.request import Request

from bookings.models import Booking
from bookings.serializers import (
    BookingCreateSerializer,
    BookingPaymentSerializer,
    BookingResponseSerializer,
    BookingStatusUpdateSerializer,
)
from bookings.services.payment_service import MockRazorpayGateway, PaymentGateway
from bookings.utils import (
    broadcast_booking_update,
    calculate_booking_pricing,
    find_overlapping_bookings,
)
from commons.services import ApiResponse, AppException
from commons.utils import parse_date_range
from users.models import User
from vehicles.models import Vehicle


class BookingService:
    """Encapsulates atomic booking creation, date filtering, RBAC, and status updates."""

    @staticmethod
    def _get_booking_or_raise(booking_id: int) -> Booking:
        booking = (
            Booking.objects.select_related("vehicle", "coordinator")
            .filter(pk=booking_id)
            .first()
        )
        if booking is None:
            raise AppException(
                "NOT_FOUND",
                message="Booking not found.",
                status_code=http_status.HTTP_404_NOT_FOUND,
            )
        return booking

    @staticmethod
    def _assert_manager_branch(user: User, vehicle_branch: str) -> None:
        if user.is_superuser:
            return
        if user.is_manager and vehicle_branch.strip().lower() != user.branch_name.strip().lower():
            raise AppException(
                "UNAUTHORIZED_ROLE",
                message=f"Branch Managers can only manage bookings in their own branch ({user.branch_name}).",
            )

    @classmethod
    def _filter_bookings(cls, request: Request, *, only_own: bool = False) -> QuerySet[Booking]:
        queryset = Booking.objects.select_related("vehicle", "coordinator").all()
        user: User = request.user

        mine_param = (request.query_params.get("mine") or "").strip().lower()
        if only_own or mine_param in ("true", "1", "yes"):
            queryset = queryset.filter(coordinator=user)

        branch_param = request.query_params.get("branch_name")
        if user.is_manager and not user.is_superuser:
            if branch_param and branch_param.strip().lower() != user.branch_name.strip().lower():
                raise AppException(
                    "UNAUTHORIZED_ROLE",
                    message=f"Branch Managers can only view bookings in their own branch ({user.branch_name}).",
                )
            queryset = queryset.filter(vehicle__branch_name__iexact=user.branch_name.strip())
        elif branch_param:
            queryset = queryset.filter(vehicle__branch_name__iexact=branch_param.strip())

        status_param = request.query_params.get("status")
        if status_param:
            try:
                normalized_status = Booking.normalize_status(status_param)
            except DjangoValidationError as exc:
                raise AppException(
                    "VALIDATION_ERROR",
                    message=exc.messages[0],
                    status_code=http_status.HTTP_400_BAD_REQUEST,
                ) from exc
            queryset = queryset.filter(status=normalized_status)

        vehicle_param = request.query_params.get("vehicle_id")
        if vehicle_param:
            try:
                vehicle_id = int(vehicle_param)
            except ValueError as exc:
                raise AppException(
                    "VALIDATION_ERROR",
                    message="vehicle_id must be a valid integer.",
                    status_code=http_status.HTTP_400_BAD_REQUEST,
                ) from exc
            queryset = queryset.filter(vehicle_id=vehicle_id)

        from_raw = request.query_params.get("start_date") or request.query_params.get("from_date")
        to_raw = request.query_params.get("end_date") or request.query_params.get("to_date")
        date_range = parse_date_range(from_raw, to_raw, allow_empty=True, allow_past=True)
        if date_range is not None:
            range_start, range_end = date_range
            queryset = queryset.filter(
                start_date__lte=range_end,
                end_date__gte=range_start,
            )

        return queryset

    @classmethod
    def list_bookings(
        cls,
        request: Request,
        paginator: Any,
        *,
        only_own: bool = False,
    ) -> ApiResponse:
        """Return paginated bookings filtered by status, branch, vehicle, or date range."""
        queryset = cls._filter_bookings(request, only_own=only_own)
        if paginator is not None:
            page = paginator.paginate_queryset(queryset, request)
            if page is not None:
                serializer = BookingResponseSerializer(page, many=True)
                return paginator.get_paginated_response(serializer.data)

        serializer = BookingResponseSerializer(queryset, many=True)
        return ApiResponse.success(
            data=serializer.data,
            message="Bookings retrieved successfully.",
        )

    @classmethod
    def get_booking_detail(cls, user: User, booking_id: int) -> ApiResponse:
        """Return a single booking's detail respecting branch access for Managers."""
        booking = cls._get_booking_or_raise(booking_id)
        if user.is_manager and not user.is_superuser:
            cls._assert_manager_branch(user, booking.vehicle.branch_name)

        return ApiResponse.success(
            data=BookingResponseSerializer(booking).data,
            message="Booking retrieved successfully.",
        )

    @classmethod
    def create_booking(cls, user: User, data: dict[str, Any]) -> ApiResponse:
        """Create a booking atomically with row-level lock, overlap check, and WS broadcast."""
        if not getattr(user, "is_coordinator", False):
            raise AppException(
                "UNAUTHORIZED_ROLE",
                message="Only Booking Coordinators are allowed to create bookings.",
            )

        serializer = BookingCreateSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        validated = serializer.validated_data

        vehicle_id: int = validated["vehicle_id"]
        start_date = validated["start_date"]
        end_date = validated["end_date"]

        with transaction.atomic():
            vehicle = Vehicle.objects.select_for_update().filter(pk=vehicle_id).first()
            if vehicle is None:
                raise AppException(
                    "NOT_FOUND",
                    message="Vehicle not found.",
                    status_code=http_status.HTTP_404_NOT_FOUND,
                )

            if vehicle.status != Vehicle.Status.AVAILABLE:
                raise AppException(
                    "VEHICLE_UNAVAILABLE_FOR_DATES",
                    message=f"Vehicle {vehicle.registration_number} is currently {vehicle.status.lower()} and cannot be booked.",
                )

            if find_overlapping_bookings(vehicle.id, start_date, end_date).exists():
                raise AppException(
                    "VEHICLE_UNAVAILABLE_FOR_DATES",
                    message=f"Vehicle {vehicle.registration_number} is already booked between {start_date} and {end_date}.",
                )

            _, total_amount, coordinator_incentive = calculate_booking_pricing(
                vehicle.daily_rate,
                start_date,
                end_date,
            )

            booking = Booking.objects.create(
                vehicle=vehicle,
                coordinator=user,
                customer_name=validated["customer_name"],
                customer_phone=validated["customer_phone"],
                start_date=start_date,
                end_date=end_date,
                total_amount=total_amount,
                coordinator_incentive=coordinator_incentive,
                status=Booking.Status.PENDING,
            )
            booking.vehicle = vehicle
            booking.coordinator = user

            transaction.on_commit(
                lambda: broadcast_booking_update(
                    booking,
                    event_type="booking_created",
                    message=f"New booking #{booking.id} created for {vehicle.registration_number} ({start_date} to {end_date}).",
                )
            )

        return ApiResponse.created(
            data=BookingResponseSerializer(booking).data,
            message="Booking created successfully.",
        )

    @classmethod
    def update_booking_status(
        cls,
        user: User,
        booking_id: int,
        data: dict[str, Any],
    ) -> ApiResponse:
        """Confirm, cancel, or complete a booking (Branch Manager only) with WS sync."""
        serializer = BookingStatusUpdateSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        target_status: str = serializer.validated_data["status"]

        with transaction.atomic():
            booking = (
                Booking.objects.select_for_update()
                .select_related("vehicle", "coordinator")
                .filter(pk=booking_id)
                .first()
            )
            if booking is None:
                raise AppException(
                    "NOT_FOUND",
                    message="Booking not found.",
                    status_code=http_status.HTTP_404_NOT_FOUND,
                )

            cls._assert_manager_branch(user, booking.vehicle.branch_name)

            if not booking.can_transition_to(target_status):
                raise AppException(
                    "INVALID_STATUS_TRANSITION",
                    message=f"Cannot transition booking from {booking.status} to {target_status}.",
                )

            booking.status = target_status
            booking.save(update_fields=["status"])

            event_map = {
                Booking.Status.CONFIRMED: (
                    "booking_confirmed",
                    f"Booking #{booking.id} confirmed for {booking.vehicle.registration_number}.",
                ),
                Booking.Status.CANCELLED: (
                    "booking_cancelled",
                    f"Booking #{booking.id} cancelled. {booking.vehicle.registration_number} availability released.",
                ),
                Booking.Status.COMPLETED: (
                    "booking_completed",
                    f"Booking #{booking.id} marked as completed.",
                ),
            }
            event_type, ws_message = event_map[target_status]

            transaction.on_commit(
                lambda: broadcast_booking_update(
                    booking,
                    event_type=event_type,
                    message=ws_message,
                )
            )

        return ApiResponse.success(
            data=BookingResponseSerializer(booking).data,
            message=f"Booking status updated to {target_status}.",
        )

    @classmethod
    def pay_booking(
        cls,
        user: User,
        booking_id: int,
        data: dict[str, Any],
        *,
        gateway: Optional[PaymentGateway] = None,
    ) -> ApiResponse:
        """Process a simulated Razorpay payment callback and confirm the booking."""
        serializer = BookingPaymentSerializer(data=data or {})
        serializer.is_valid(raise_exception=True)
        validated = serializer.validated_data

        payment_gateway = gateway or MockRazorpayGateway()

        with transaction.atomic():
            booking = (
                Booking.objects.select_for_update()
                .select_related("vehicle", "coordinator")
                .filter(pk=booking_id)
                .first()
            )
            if booking is None:
                raise AppException(
                    "NOT_FOUND",
                    message="Booking not found.",
                    status_code=http_status.HTTP_404_NOT_FOUND,
                )

            if user.is_manager and not user.is_superuser:
                cls._assert_manager_branch(user, booking.vehicle.branch_name)

            if booking.status in (Booking.Status.CANCELLED, Booking.Status.COMPLETED):
                raise AppException(
                    "INVALID_STATUS_TRANSITION",
                    message=f"Cannot process payment for a {booking.status.lower()} booking.",
                )

            if booking.payment_ref:
                raise AppException(
                    "INVALID_STATUS_TRANSITION",
                    message=f"Booking #{booking.id} has already been paid (ref: {booking.payment_ref}).",
                )

            payment_result = payment_gateway.confirm_payment(
                booking,
                order_id=validated.get("razorpay_order_id"),
                payment_id=validated.get("razorpay_payment_id"),
                signature=validated.get("razorpay_signature"),
            )

            booking.payment_ref = payment_result.payment_id
            update_fields = ["payment_ref"]

            if booking.status == Booking.Status.PENDING and validated.get("auto_confirm", True):
                booking.status = Booking.Status.CONFIRMED
                update_fields.append("status")

            booking.save(update_fields=update_fields)

            transaction.on_commit(
                lambda: broadcast_booking_update(
                    booking,
                    event_type="booking_confirmed"
                    if booking.status == Booking.Status.CONFIRMED
                    else "payment_captured",
                    message=(
                        f"Payment {payment_result.payment_id} captured and booking #{booking.id} "
                        f"confirmed for {booking.vehicle.registration_number}."
                    ),
                )
            )

        return ApiResponse.success(
            data={
                "booking": BookingResponseSerializer(booking).data,
                "payment": asdict(payment_result),
            },
            message="Payment confirmed successfully.",
        )
