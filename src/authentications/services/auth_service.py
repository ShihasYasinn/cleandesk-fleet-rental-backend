"""Authentication business logic for JWT login and logout."""

from typing import Any

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.models import update_last_login
from django.db import transaction
from rest_framework import status as http_status
from rest_framework.request import Request
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from authentications.serializers import LoginSerializer, LogoutSerializer
from commons.services import ApiResponse, AppException
from users.models import User
from users.serializers import UserCreateSerializer, UserResponseSerializer


class AuthService:
    """Encapsulates login credential verification, JWT generation, and logout."""

    @staticmethod
    def _build_tokens_for_user(user: User) -> dict[str, str]:
        """Generate access and refresh JWTs enriched with role and branch claims."""
        refresh = RefreshToken.for_user(user)
        refresh["name"] = user.name
        refresh["email"] = user.email
        refresh["role"] = user.role
        refresh["branch_name"] = user.branch_name
        refresh["is_superuser"] = user.is_superuser

        return {
            "access": str(refresh.access_token),
            "refresh": str(refresh),
        }

    @classmethod
    def register(cls, data: dict[str, Any]) -> ApiResponse:
        """Register a new Manager or Coordinator user and issue JWT tokens."""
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

        tokens = cls._build_tokens_for_user(user)
        return ApiResponse.created(
            data={
                "access": tokens["access"],
                "refresh": tokens["refresh"],
                "user": UserResponseSerializer(user).data,
            },
            message="User registered successfully.",
        )

    @classmethod
    def login(cls, request: Request, data: dict[str, Any]) -> ApiResponse:
        """Authenticate user by email and password and return JWT tokens + profile."""
        serializer = LoginSerializer(data=data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"]
        password = serializer.validated_data["password"]

        user = authenticate(request=request, username=email, password=password)
        if user is None:
            existing_user = User.objects.filter(email=email).only("is_active").first()
            if existing_user is not None and not existing_user.is_active:
                raise AppException(
                    "ACCOUNT_INACTIVE",
                    message="Your account has been deactivated. Please contact an administrator.",
                    status_code=http_status.HTTP_403_FORBIDDEN,
                )
            raise AppException(
                "INVALID_CREDENTIALS",
                message="Invalid email or password.",
                status_code=http_status.HTTP_401_UNAUTHORIZED,
            )

        update_last_login(None, user)
        tokens = cls._build_tokens_for_user(user)

        return ApiResponse.success(
            data={
                "access": tokens["access"],
                "refresh": tokens["refresh"],
                "user": UserResponseSerializer(user).data,
            },
            message="Login successful.",
        )

    @staticmethod
    def logout(data: dict[str, Any]) -> ApiResponse:
        """Blacklist the provided refresh token if token blacklisting is enabled."""
        serializer = LogoutSerializer(data=data)
        serializer.is_valid(raise_exception=True)

        refresh_token = serializer.validated_data.get("refresh")
        if refresh_token:
            try:
                token = RefreshToken(refresh_token)
                if "rest_framework_simplejwt.token_blacklist" in settings.INSTALLED_APPS:
                    token.blacklist()
            except TokenError as exc:
                raise AppException(
                    "INVALID_TOKEN",
                    message="Invalid or expired refresh token.",
                    status_code=http_status.HTTP_400_BAD_REQUEST,
                ) from exc

        return ApiResponse.success(
            data=None,
            message="Logout successful.",
        )
