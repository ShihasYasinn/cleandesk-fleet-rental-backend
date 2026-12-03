"""Custom User model and manager for multi-branch fleet operations."""

from typing import Any, Optional

from django.contrib.auth.models import (
    AbstractBaseUser,
    BaseUserManager,
    PermissionsMixin,
)
from django.core.exceptions import ValidationError
from django.db import models


class UserManager(BaseUserManager):
    """Custom manager using email as the unique login identifier."""

    def create_user(
        self,
        email: str,
        name: str,
        branch_name: str,
        password: Optional[str] = None,
        role: str = "COORDINATOR",
        **extra_fields: Any,
    ) -> "User":
        """Create and save a regular user with normalized email and role."""
        if not email:
            raise ValueError("Users must have an email address.")
        if not name or not name.strip():
            raise ValueError("Users must have a name.")
        if not branch_name or not branch_name.strip():
            raise ValueError("Users must belong to a branch.")

        normalized_email = self.normalize_email(email).strip().lower()
        normalized_role = User.normalize_role(role)

        user = self.model(
            email=normalized_email,
            name=name.strip(),
            branch_name=branch_name.strip(),
            role=normalized_role,
            **extra_fields,
        )
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(
        self,
        email: str,
        name: str,
        branch_name: str = "HQ",
        password: Optional[str] = None,
        **extra_fields: Any,
    ) -> "User":
        """Create and save a superuser with Branch Manager role and admin flags."""
        if not password:
            raise ValueError("Superusers must have a password.")

        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("role", User.Role.MANAGER)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        return self.create_user(
            email=email,
            name=name,
            branch_name=branch_name,
            password=password,
            **extra_fields,
        )


class User(AbstractBaseUser, PermissionsMixin):
    """Custom user supporting Branch Manager and Booking Coordinator roles."""

    class Role(models.TextChoices):
        MANAGER = "MANAGER", "Branch Manager"
        COORDINATOR = "COORDINATOR", "Booking Coordinator"

    _ROLE_ALIASES: dict[str, str] = {
        "MANAGER": Role.MANAGER,
        "BRANCH MANAGER": Role.MANAGER,
        "COORDINATOR": Role.COORDINATOR,
        "BOOKING COORDINATOR": Role.COORDINATOR,
    }

    name = models.CharField(max_length=150)
    email = models.EmailField(unique=True, max_length=255)
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.COORDINATOR,
        db_index=True,
    )
    branch_name = models.CharField(max_length=120, db_index=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name", "branch_name"]

    class Meta:
        db_table = "users"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["role", "branch_name"]),
        ]

    @classmethod
    def normalize_role(cls, value: str) -> str:
        """Normalize case-insensitive role names into canonical Role values."""
        if not isinstance(value, str) or not value.strip():
            raise ValidationError(
                "Role is required. Allowed values: 'BRANCH MANAGER' or 'BOOKING COORDINATOR'."
            )

        cleaned = " ".join(value.replace("_", " ").strip().upper().split())
        canonical = cls._ROLE_ALIASES.get(cleaned)
        if not canonical:
            raise ValidationError(
                f"Invalid role '{value}'. Allowed values: 'BRANCH MANAGER' (MANAGER) or 'BOOKING COORDINATOR' (COORDINATOR)."
            )
        return canonical

    @property
    def password_hash(self) -> str:
        """Expose Django's stored password hash under the schema name `password_hash`."""
        return self.password

    @property
    def is_manager(self) -> bool:
        """Return True if the user holds the Branch Manager role."""
        return self.role == self.Role.MANAGER

    @property
    def is_coordinator(self) -> bool:
        """Return True if the user holds the Booking Coordinator role."""
        return self.role == self.Role.COORDINATOR

    def clean(self) -> None:
        super().clean()
        if self.email:
            self.email = self.email.strip().lower()
        if self.name:
            self.name = self.name.strip()
        if self.branch_name:
            self.branch_name = self.branch_name.strip()
        if self.role:
            self.role = self.normalize_role(self.role)

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self.email:
            self.email = self.email.strip().lower()
        if self.name:
            self.name = self.name.strip()
        if self.branch_name:
            self.branch_name = self.branch_name.strip()
        if self.role:
            self.role = self.normalize_role(self.role)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.name} ({self.email}) - {self.role}"
