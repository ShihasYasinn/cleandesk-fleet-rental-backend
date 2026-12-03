import logging
from typing import Any, Optional

from django.core.exceptions import ObjectDoesNotExist
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import DatabaseError, IntegrityError
from django.http import Http404
from rest_framework import status as http_status
from rest_framework.exceptions import (
    APIException,
    AuthenticationFailed,
    MethodNotAllowed,
    NotAuthenticated,
    NotFound,
    ParseError,
    PermissionDenied,
    Throttled,
    ValidationError,
)
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from commons.services.responses import ApiResponse

logger = logging.getLogger(__name__)


class AppException(APIException):
    """Single unified exception class for all domain and API errors.

    Usage:
        raise AppException("VEHICLE_UNAVAILABLE_FOR_DATES")
        raise AppException("INVALID_DATE_RANGE", message="End date cannot precede start date.")
    """

    status_code = http_status.HTTP_400_BAD_REQUEST
    default_detail = "A business rule error occurred."
    default_code = "APPLICATION_ERROR"

    ERROR_CATALOG: dict[str, tuple[int, str]] = {
        "VEHICLE_UNAVAILABLE_FOR_DATES": (
            http_status.HTTP_409_CONFLICT,
            "The selected vehicle is unavailable for the requested dates.",
        ),
        "INVALID_DATE_RANGE": (
            http_status.HTTP_400_BAD_REQUEST,
            "The provided date range is invalid.",
        ),
        "DUPLICATE_REGISTRATION": (
            http_status.HTTP_409_CONFLICT,
            "A vehicle with this registration number already exists.",
        ),
        "UNAUTHORIZED_ROLE": (
            http_status.HTTP_403_FORBIDDEN,
            "You do not have permission to perform this action.",
        ),
        "INVALID_STATUS_TRANSITION": (
            http_status.HTTP_400_BAD_REQUEST,
            "This status transition is not allowed.",
        ),
    }

    def __init__(
        self,
        error_code: str = "APPLICATION_ERROR",
        message: Optional[str] = None,
        status_code: Optional[int] = None,
        errors: Any = None,
    ) -> None:
        default_status, default_message = self.ERROR_CATALOG.get(
            error_code,
            (self.status_code, self.default_detail),
        )
        self.error_code = error_code
        self.status_code = status_code if status_code is not None else default_status
        self.errors = errors
        super().__init__(detail=message or default_message, code=error_code)


def _extract_error_message(detail: Any, prefix: str = "") -> str:
    """Extract a concise, human-readable message from nested DRF error payloads."""
    if isinstance(detail, dict):
        for key, value in detail.items():
            if key in ("detail", "non_field_errors"):
                return _extract_error_message(value, prefix="")
            label = str(key).replace("_", " ").strip().capitalize()
            return _extract_error_message(value, prefix=label)
        return "Invalid input provided."

    if isinstance(detail, list):
        return _extract_error_message(detail[0], prefix=prefix) if detail else "Invalid input provided."

    text = str(detail)
    if prefix and not text.lower().startswith(prefix.lower()):
        return f"{prefix}: {text}"
    return text


def _detect_validation_error_code(detail: Any) -> str:
    """Map known serializer validation errors to domain error codes."""
    if isinstance(detail, dict) and "registration_number" in detail:
        raw_text = str(detail["registration_number"]).lower()
        if "already exists" in raw_text or "unique" in raw_text:
            return "DUPLICATE_REGISTRATION"
    return "VALIDATION_ERROR"


def _format_drf_exception(exc: APIException, response: Response) -> ApiResponse:
    """Convert DRF-handled exceptions into the standard ApiResponse format."""
    if isinstance(exc, AppException):
        return ApiResponse.error(
            message=str(exc.detail),
            status_code=exc.status_code,
            error_code=exc.error_code,
            errors=exc.errors,
        )

    if isinstance(exc, ValidationError):
        return ApiResponse.error(
            message=_extract_error_message(response.data),
            status_code=response.status_code,
            error_code=_detect_validation_error_code(response.data),
            errors=response.data,
        )

    if isinstance(exc, (NotAuthenticated, AuthenticationFailed)):
        return ApiResponse.error(
            message="Authentication failed. Please sign in with valid credentials.",
            status_code=response.status_code,
            error_code="AUTHENTICATION_FAILED",
        )

    if isinstance(exc, PermissionDenied):
        return ApiResponse.error(
            message="You do not have permission to perform this action.",
            status_code=http_status.HTTP_403_FORBIDDEN,
            error_code="UNAUTHORIZED_ROLE",
        )

    if isinstance(exc, NotFound):
        return ApiResponse.error(
            message=_extract_error_message(response.data) or "The requested resource was not found.",
            status_code=http_status.HTTP_404_NOT_FOUND,
            error_code="NOT_FOUND",
        )

    if isinstance(exc, MethodNotAllowed):
        return ApiResponse.error(
            message="This HTTP method is not allowed on this endpoint.",
            status_code=http_status.HTTP_405_METHOD_NOT_ALLOWED,
            error_code="METHOD_NOT_ALLOWED",
        )

    if isinstance(exc, ParseError):
        return ApiResponse.error(
            message="The request body could not be parsed. Please send valid JSON.",
            status_code=http_status.HTTP_400_BAD_REQUEST,
            error_code="INVALID_PAYLOAD",
        )

    if isinstance(exc, Throttled):
        wait_msg = f" Please retry in {int(exc.wait)} seconds." if exc.wait else ""
        return ApiResponse.error(
            message=f"Too many requests.{wait_msg}",
            status_code=http_status.HTTP_429_TOO_MANY_REQUESTS,
            error_code="RATE_LIMIT_EXCEEDED",
        )

    return ApiResponse.error(
        message=_extract_error_message(response.data),
        status_code=response.status_code,
        error_code=str(getattr(exc, "default_code", "REQUEST_ERROR")).upper(),
    )


def custom_exception_handler(exc: Exception, context: dict[str, Any]) -> Response:
    """Global exception handler preventing raw 500s or unhandled tracebacks."""
    if isinstance(exc, (Http404, ObjectDoesNotExist)):
        return ApiResponse.error(
            message="The requested resource was not found.",
            status_code=http_status.HTTP_404_NOT_FOUND,
            error_code="NOT_FOUND",
        )

    if isinstance(exc, DjangoValidationError):
        detail = exc.message_dict if hasattr(exc, "message_dict") else exc.messages
        return ApiResponse.error(
            message=_extract_error_message(detail),
            status_code=http_status.HTTP_400_BAD_REQUEST,
            error_code="VALIDATION_ERROR",
            errors=detail,
        )

    if isinstance(exc, IntegrityError):
        logger.warning("Database integrity error: %s", exc, exc_info=True)
        raw = str(exc).lower()
        if "registration_number" in raw:
            return ApiResponse.error(
                message="A vehicle with this registration number already exists.",
                status_code=http_status.HTTP_409_CONFLICT,
                error_code="DUPLICATE_REGISTRATION",
            )
        if "email" in raw:
            return ApiResponse.error(
                message="An account with this email address already exists.",
                status_code=http_status.HTTP_409_CONFLICT,
                error_code="DUPLICATE_EMAIL",
            )
        return ApiResponse.error(
            message="The operation could not be completed due to conflicting data.",
            status_code=http_status.HTTP_409_CONFLICT,
            error_code="DATA_CONFLICT",
        )

    if isinstance(exc, DatabaseError):
        logger.exception("Database error while handling request.")
        return ApiResponse.error(
            message="A temporary database issue prevented completing your request. Please try again shortly.",
            status_code=http_status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="DATABASE_UNAVAILABLE",
        )

    response = drf_exception_handler(exc, context)
    if response is not None and isinstance(exc, APIException):
        return _format_drf_exception(exc, response)

    logger.exception("Unhandled exception caught by custom_exception_handler.")
    return ApiResponse.error(
        message="Unable to process your request right now. Please verify your input or try again later.",
        status_code=http_status.HTTP_400_BAD_REQUEST,
        error_code="UNEXPECTED_ERROR",
    )
