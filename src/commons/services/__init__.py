"""Shared service utilities for responses, pagination, permissions, and exception handling."""

from commons.services.exceptions import AppException, custom_exception_handler
from commons.services.pagination import StandardResultsSetPagination
from commons.services.permissions import (
    IsBookingCoordinator,
    IsBookingListOrCoordinatorCreate,
    IsBranchManager,
    IsBranchManagerOrCoordinatorReadOnly,
    IsSuperAdmin,
)
from commons.services.responses import ApiResponse

__all__ = [
    "ApiResponse",
    "AppException",
    "IsBookingCoordinator",
    "IsBookingListOrCoordinatorCreate",
    "IsBranchManager",
    "IsBranchManagerOrCoordinatorReadOnly",
    "IsSuperAdmin",
    "StandardResultsSetPagination",
    "custom_exception_handler",
]
