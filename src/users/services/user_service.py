"""Business logic service layer for user management."""

from typing import Any, Optional

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q, QuerySet
from django.db.models.deletion import ProtectedError
from rest_framework import status as http_status
from rest_framework.request import Request

from commons.services import ApiResponse, AppException
from users.models import User
from users.serializers import (
    UserCreateSerializer,
    UserResponseSerializer,
    UserUpdateSerializer,
)


class UserService:
    """Encapsulates all user CRUD business logic, validation, and responses."""

    @staticmethod
    def _get_user_or_raise(user_id: int) -> User:
        user = User.objects.filter(pk=user_id).first()
        if user is None:
            raise AppException(
                "NOT_FOUND",
                message="User not found.",
                status_code=http_status.HTTP_404_NOT_FOUND,
            )
        return user

    @staticmethod
    def _filter_users(request: Request) -> QuerySet[User]:
        queryset = User.objects.all()

        role_param = request.query_params.get("role")
        if role_param:
            try:
                normalized_role = User.normalize_role(role_param)
            except DjangoValidationError as exc:
                raise AppException(
                    "VALIDATION_ERROR",
                    message=exc.messages[0],
                    status_code=http_status.HTTP_400_BAD_REQUEST,
                ) from exc
            queryset = queryset.filter(role=normalized_role)

        branch_param = request.query_params.get("branch_name")
        if branch_param:
            queryset = queryset.filter(branch_name__iexact=branch_param.strip())

        search_param = request.query_params.get("search")
        if search_param:
            term = search_param.strip()
            queryset = queryset.filter(
                Q(name__icontains=term) | Q(email__icontains=term)
            )

        return queryset

    @classmethod
    def list_users(cls, request: Request, paginator: Any) -> ApiResponse:
        """Return a paginated list of users with optional role, branch, and search filters."""
        queryset = cls._filter_users(request)
        if paginator is not None:
            page = paginator.paginate_queryset(queryset, request)
            if page is not None:
                serializer = UserResponseSerializer(page, many=True)
                return paginator.get_paginated_response(serializer.data)

        serializer = UserResponseSerializer(queryset, many=True)
        return ApiResponse.success(
            data=serializer.data,
            message="Users retrieved successfully.",
        )

    @classmethod
    def create_user(cls, data: dict[str, Any]) -> ApiResponse:
        """Validate payload and create a new user inside an atomic transaction."""
        serializer = UserCreateSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        validated = serializer.validated_data

        with transaction.atomic():
            user = User.objects.create_user(
                email=validated["email"],
                name=validated["name"],
                role=validated["role"],
                branch_name=validated["branch_name"],
                password=validated["password"],
            )

        return ApiResponse.created(
            data=UserResponseSerializer(user).data,
            message="User created successfully.",
        )

    @classmethod
    def get_user_detail(cls, user_id: int) -> ApiResponse:
        """Fetch and serialize a single user by primary key."""
        user = cls._get_user_or_raise(user_id)
        return ApiResponse.success(
            data=UserResponseSerializer(user).data,
            message="User retrieved successfully.",
        )

    @classmethod
    def update_user(
        cls,
        user_id: int,
        data: dict[str, Any],
        *,
        partial: bool = True,
    ) -> ApiResponse:
        """Validate and update an existing user's profile and optional password."""
        user = cls._get_user_or_raise(user_id)
        serializer = UserUpdateSerializer(instance=user, data=data, partial=partial)
        serializer.is_valid(raise_exception=True)
        validated = serializer.validated_data

        with transaction.atomic():
            password = validated.pop("password", None)
            for field, value in validated.items():
                setattr(user, field, value)
            if password is not None:
                user.set_password(password)
            user.save()

        return ApiResponse.success(
            data=UserResponseSerializer(user).data,
            message="User updated successfully.",
        )

    @classmethod
    def delete_user(
        cls,
        user_id: int,
        *,
        acting_user: Optional[User] = None,
    ) -> ApiResponse:
        """Delete a user while preventing self-deletion or broken foreign keys."""
        user = cls._get_user_or_raise(user_id)

        if acting_user is not None and user.pk == acting_user.pk:
            raise AppException(
                "INVALID_OPERATION",
                message="You cannot delete your own superadmin account.",
                status_code=http_status.HTTP_400_BAD_REQUEST,
            )

        try:
            with transaction.atomic():
                user.delete()
        except ProtectedError as exc:
            raise AppException(
                "DATA_CONFLICT",
                message="This user cannot be deleted because they have existing bookings or linked records.",
                status_code=http_status.HTTP_409_CONFLICT,
            ) from exc

        return ApiResponse.success(
            data=None,
            message="User deleted successfully.",
        )
