"""Shared role-based permission classes."""

from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView


class IsSuperAdmin(BasePermission):
    """Allow access only to authenticated superadmin users (`is_superuser=True`)."""

    message = "Only superadmin users are allowed to perform this action."

    def has_permission(self, request: Request, view: APIView) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_superuser
        )


class IsBranchManager(BasePermission):
    """Allow access only to Branch Managers (or superadmins)."""

    message = "Only Branch Managers are allowed to perform this action."

    def has_permission(self, request: Request, view: APIView) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.is_superuser or getattr(request.user, "is_manager", False))
        )


class IsBookingCoordinator(BasePermission):
    """Allow access only to Booking Coordinators."""

    message = "Only Booking Coordinators are allowed to perform this action."

    def has_permission(self, request: Request, view: APIView) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and getattr(request.user, "is_coordinator", False)
        )


class IsBranchManagerOrCoordinatorReadOnly(BasePermission):
    """Allow read access to Managers/Coordinators, and write access only to Managers."""

    message = "Only Branch Managers are allowed to modify fleet vehicles."

    def has_permission(self, request: Request, view: APIView) -> bool:
        user = request.user
        if not user or not user.is_authenticated:
            return False

        if user.is_superuser or getattr(user, "is_manager", False):
            return True

        if request.method in SAFE_METHODS and getattr(user, "is_coordinator", False):
            return True

        return False


class IsBookingListOrCoordinatorCreate(BasePermission):
    """Allow listing bookings for Managers/Coordinators, and creating only for Coordinators."""

    message = "Only Booking Coordinators are allowed to create bookings."

    def has_permission(self, request: Request, view: APIView) -> bool:
        user = request.user
        if not user or not user.is_authenticated:
            return False

        if request.method in SAFE_METHODS:
            return bool(
                user.is_superuser
                or getattr(user, "is_manager", False)
                or getattr(user, "is_coordinator", False)
            )

        return bool(getattr(user, "is_coordinator", False))
