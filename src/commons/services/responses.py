from typing import Any, Optional

from rest_framework import status as http_status
from rest_framework.response import Response


class ApiResponse(Response):
    """Custom DRF Response enforcing the `{status, message, data}` contract.

    When pagination metadata is provided, `pagination` is appended last so it
    appears at the bottom of the serialized JSON payload.
    """

    def __init__(
        self,
        *,
        success: bool = True,
        message: str = "",
        data: Any = None,
        status_code: int = http_status.HTTP_200_OK,
        pagination: Optional[dict[str, Any]] = None,
        error_code: Optional[str] = None,
        errors: Any = None,
        headers: Optional[dict[str, str]] = None,
    ) -> None:
        payload: dict[str, Any] = {
            "status": success,
            "message": message,
            "data": data,
        }

        if error_code is not None:
            payload["error_code"] = error_code

        if errors is not None:
            payload["errors"] = errors

        if pagination is not None:
            payload["pagination"] = pagination

        super().__init__(data=payload, status=status_code, headers=headers)

    @classmethod
    def success(
        cls,
        data: Any = None,
        message: str = "Request successful.",
        status_code: int = http_status.HTTP_200_OK,
        pagination: Optional[dict[str, Any]] = None,
        headers: Optional[dict[str, str]] = None,
    ) -> "ApiResponse":
        """Build a standardized success response."""
        return cls(
            success=True,
            message=message,
            data=data,
            status_code=status_code,
            pagination=pagination,
            headers=headers,
        )

    @classmethod
    def created(
        cls,
        data: Any = None,
        message: str = "Resource created successfully.",
        headers: Optional[dict[str, str]] = None,
    ) -> "ApiResponse":
        """Build a standardized 201 Created response."""
        return cls.success(
            data=data,
            message=message,
            status_code=http_status.HTTP_201_CREATED,
            headers=headers,
        )

    @classmethod
    def error(
        cls,
        message: str = "An error occurred while processing your request.",
        status_code: int = http_status.HTTP_400_BAD_REQUEST,
        error_code: Optional[str] = None,
        errors: Any = None,
        data: Any = None,
        headers: Optional[dict[str, str]] = None,
    ) -> "ApiResponse":
        """Build a standardized error response."""
        return cls(
            success=False,
            message=message,
            data=data,
            status_code=status_code,
            error_code=error_code,
            errors=errors,
            headers=headers,
        )
