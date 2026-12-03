"""Serializers for User CRUD endpoints."""

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from users.models import User


class UserResponseSerializer(serializers.ModelSerializer):
    """Read serializer exposing safe user fields without password hashes."""

    class Meta:
        model = User
        fields = (
            "id",
            "name",
            "email",
            "role",
            "branch_name",
            "is_active",
            "is_superuser",
            "created_at",
        )
        read_only_fields = fields


class UserCreateSerializer(serializers.Serializer):
    """Input serializer for creating a new user."""

    name = serializers.CharField(max_length=150)
    email = serializers.EmailField(max_length=255)
    role = serializers.CharField(max_length=50)
    branch_name = serializers.CharField(max_length=120)
    password = serializers.CharField(write_only=True, min_length=6, trim_whitespace=False)

    def validate_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Name cannot be blank.")
        return cleaned

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        if User.objects.filter(email=normalized).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return normalized

    def validate_role(self, value: str) -> str:
        try:
            return User.normalize_role(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages[0]) from exc

    def validate_branch_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Branch name cannot be blank.")
        return cleaned


class UserUpdateSerializer(serializers.Serializer):
    """Input serializer for updating an existing user (supports partial updates)."""

    name = serializers.CharField(max_length=150, required=False)
    email = serializers.EmailField(max_length=255, required=False)
    role = serializers.CharField(max_length=50, required=False)
    branch_name = serializers.CharField(max_length=120, required=False)
    password = serializers.CharField(
        write_only=True,
        min_length=6,
        required=False,
        trim_whitespace=False,
    )
    is_active = serializers.BooleanField(required=False)

    def validate_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Name cannot be blank.")
        return cleaned

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        qs = User.objects.filter(email=normalized)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return normalized

    def validate_role(self, value: str) -> str:
        try:
            return User.normalize_role(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages[0]) from exc

    def validate_branch_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Branch name cannot be blank.")
        return cleaned

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if not attrs:
            raise serializers.ValidationError("Provide at least one field to update.")
        return attrs
