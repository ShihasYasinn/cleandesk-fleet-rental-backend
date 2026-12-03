"""Serializers for authentication endpoints."""

from rest_framework import serializers


class LoginSerializer(serializers.Serializer):
    """Validate email and password credentials for login."""

    email = serializers.EmailField(max_length=255)
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_email(self, value: str) -> str:
        return value.strip().lower()


class LogoutSerializer(serializers.Serializer):
    """Validate optional refresh token for JWT blacklisting on logout."""

    refresh = serializers.CharField(required=False, allow_blank=False, trim_whitespace=True)
