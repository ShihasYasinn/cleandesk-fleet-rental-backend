"""Business logic service layer for fleet vehicle management."""

from typing import Any, Optional

from django.apps import apps
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q, QuerySet
from django.db.models.deletion import ProtectedError
from rest_framework import status as http_status
from rest_framework.request import Request

from commons.services import ApiResponse, AppException
from commons.utils import parse_date_range
from users.models import User
from vehicles.models import Vehicle
from vehicles.serializers import (
    VehicleCreateSerializer,
    VehicleResponseSerializer,
    VehicleUpdateSerializer,
)


class VehicleService:
    """Encapsulates vehicle CRUD, branch-level RBAC, and availability filtering."""

    @staticmethod
    def _get_vehicle_or_raise(vehicle_id: int) -> Vehicle:
        vehicle = Vehicle.objects.filter(pk=vehicle_id).first()
        if vehicle is None:
            raise AppException(
                "NOT_FOUND",
                message="Vehicle not found.",
                status_code=http_status.HTTP_404_NOT_FOUND,
            )
        return vehicle

    @staticmethod
    def _assert_manager_branch(user: User, target_branch: str, action: str) -> None:
        """Ensure Branch Managers only operate on vehicles within their assigned branch."""
        if user.is_superuser:
            return
        if user.is_manager and target_branch.strip().lower() != user.branch_name.strip().lower():
            raise AppException(
                "UNAUTHORIZED_ROLE",
                message=f"Branch Managers can only {action} vehicles in their own branch ({user.branch_name}).",
            )

    @classmethod
    def _filter_vehicles(
        cls,
        request: Request,
        branch_name: Optional[str] = None,
    ) -> QuerySet[Vehicle]:
        queryset = Vehicle.objects.all()
        user: User = request.user

        requested_branch = branch_name or request.query_params.get("branch_name")
        if user.is_manager and not user.is_superuser:
            if requested_branch and requested_branch.strip().lower() != user.branch_name.strip().lower():
                raise AppException(
                    "UNAUTHORIZED_ROLE",
                    message=f"Branch Managers can only list vehicles in their own branch ({user.branch_name}).",
                )
            queryset = queryset.filter(branch_name__iexact=user.branch_name.strip())
        elif requested_branch:
            queryset = queryset.filter(branch_name__iexact=requested_branch.strip())

        category_param = request.query_params.get("category")
        if category_param:
            try:
                normalized_category = Vehicle.normalize_category(category_param)
            except DjangoValidationError as exc:
                raise AppException(
                    "VALIDATION_ERROR",
                    message=exc.messages[0],
                    status_code=http_status.HTTP_400_BAD_REQUEST,
                ) from exc
            queryset = queryset.filter(category=normalized_category)

        status_param = request.query_params.get("status")
        if status_param:
            try:
                normalized_status = Vehicle.normalize_status(status_param)
            except DjangoValidationError as exc:
                raise AppException(
                    "VALIDATION_ERROR",
                    message=exc.messages[0],
                    status_code=http_status.HTTP_400_BAD_REQUEST,
                ) from exc
            queryset = queryset.filter(status=normalized_status)

        search_param = request.query_params.get("search")
        if search_param:
            term = search_param.strip()
            queryset = queryset.filter(
                Q(model_name__icontains=term) | Q(registration_number__icontains=term)
            )

        date_range = parse_date_range(
            request.query_params.get("available_from"),
            request.query_params.get("available_to"),
            allow_empty=True,
            allow_past=True,
        )
        if date_range is not None:
            start_date, end_date = date_range
            queryset = queryset.filter(status=Vehicle.Status.AVAILABLE)
            try:
                Booking = apps.get_model("bookings", "Booking")
                overlapping_vehicle_ids = Booking.objects.filter(
                    status__in=["PENDING", "CONFIRMED"],
                    start_date__lte=end_date,
                    end_date__gte=start_date,
                ).values_list("vehicle_id", flat=True)
                queryset = queryset.exclude(id__in=overlapping_vehicle_ids)
            except LookupError:
                pass

        return queryset

    @classmethod
    def list_vehicles(
        cls,
        request: Request,
        paginator: Any,
        *,
        branch_name: Optional[str] = None,
    ) -> ApiResponse:
        """Return paginated vehicles scoped by user role and optional filters."""
        queryset = cls._filter_vehicles(request, branch_name=branch_name)
        if paginator is not None:
            page = paginator.paginate_queryset(queryset, request)
            if page is not None:
                serializer = VehicleResponseSerializer(page, many=True)
                return paginator.get_paginated_response(serializer.data)

        serializer = VehicleResponseSerializer(queryset, many=True)
        return ApiResponse.success(
            data=serializer.data,
            message="Vehicles retrieved successfully.",
        )

    @classmethod
    def create_vehicle(cls, user: User, data: dict[str, Any]) -> ApiResponse:
        """Create a new vehicle inside the Branch Manager's branch."""
        serializer = VehicleCreateSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        validated = serializer.validated_data

        branch = validated.get("branch_name")
        if user.is_superuser:
            if not branch:
                raise AppException(
                    "VALIDATION_ERROR",
                    message="Branch name is required.",
                    status_code=http_status.HTTP_400_BAD_REQUEST,
                )
        else:
            branch = branch or user.branch_name
            cls._assert_manager_branch(user, branch, action="create")

        with transaction.atomic():
            vehicle = Vehicle.objects.create(
                branch_name=branch,
                registration_number=validated["registration_number"],
                model_name=validated["model_name"],
                category=validated["category"],
                daily_rate=validated["daily_rate"],
                status=validated["status"],
            )

        return ApiResponse.created(
            data=VehicleResponseSerializer(vehicle).data,
            message="Vehicle created successfully.",
        )

    @classmethod
    def get_vehicle_detail(cls, user: User, vehicle_id: int) -> ApiResponse:
        """Retrieve vehicle detail (Managers scoped to own branch; Coordinators any branch)."""
        vehicle = cls._get_vehicle_or_raise(vehicle_id)
        if user.is_manager and not user.is_superuser:
            cls._assert_manager_branch(user, vehicle.branch_name, action="view")

        return ApiResponse.success(
            data=VehicleResponseSerializer(vehicle).data,
            message="Vehicle retrieved successfully.",
        )

    @classmethod
    def update_vehicle(
        cls,
        user: User,
        vehicle_id: int,
        data: dict[str, Any],
        *,
        partial: bool = True,
    ) -> ApiResponse:
        """Update a vehicle within the Branch Manager's branch."""
        vehicle = cls._get_vehicle_or_raise(vehicle_id)
        cls._assert_manager_branch(user, vehicle.branch_name, action="update")

        serializer = VehicleUpdateSerializer(instance=vehicle, data=data, partial=partial)
        serializer.is_valid(raise_exception=True)
        validated = serializer.validated_data

        if "branch_name" in validated:
            cls._assert_manager_branch(user, validated["branch_name"], action="move")

        with transaction.atomic():
            for field, value in validated.items():
                setattr(vehicle, field, value)
            vehicle.save()

        return ApiResponse.success(
            data=VehicleResponseSerializer(vehicle).data,
            message="Vehicle updated successfully.",
        )

    @classmethod
    def delete_vehicle(cls, user: User, vehicle_id: int) -> ApiResponse:
        """Delete a vehicle within the Branch Manager's branch."""
        vehicle = cls._get_vehicle_or_raise(vehicle_id)
        cls._assert_manager_branch(user, vehicle.branch_name, action="delete")

        try:
            with transaction.atomic():
                vehicle.delete()
        except ProtectedError as exc:
            raise AppException(
                "DATA_CONFLICT",
                message="This vehicle cannot be deleted because it has existing bookings.",
                status_code=http_status.HTTP_409_CONFLICT,
            ) from exc

        return ApiResponse.success(
            data=None,
            message="Vehicle deleted successfully.",
        )
