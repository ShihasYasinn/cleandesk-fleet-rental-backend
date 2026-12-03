from typing import Any

from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from commons.services.responses import ApiResponse


class StandardResultsSetPagination(PageNumberPagination):
    """Page-number pagination returning `{status, message, data, pagination}`."""

    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 100

    def get_paginated_response(self, data: Any) -> Response:
        """Return paginated items in `data` with pagination metadata at the bottom."""
        pagination_meta = {
            "total_items": self.page.paginator.count,
            "total_pages": self.page.paginator.num_pages,
            "current_page": self.page.number,
            "page_size": self.get_page_size(self.request),
            "has_next": self.page.has_next(),
            "has_previous": self.page.has_previous(),
            "next": self.get_next_link(),
            "previous": self.get_previous_link(),
        }

        return ApiResponse.success(
            data=data,
            message="Data retrieved successfully.",
            pagination=pagination_meta,
        )

    def get_paginated_response_schema(self, schema: dict[str, Any]) -> dict[str, Any]:
        """Describe the custom paginated envelope for OpenAPI schema generation."""
        return {
            "type": "object",
            "required": ["status", "message", "data", "pagination"],
            "properties": {
                "status": {"type": "boolean", "example": True},
                "message": {"type": "string", "example": "Data retrieved successfully."},
                "data": schema,
                "pagination": {
                    "type": "object",
                    "properties": {
                        "total_items": {"type": "integer", "example": 42},
                        "total_pages": {"type": "integer", "example": 5},
                        "current_page": {"type": "integer", "example": 1},
                        "page_size": {"type": "integer", "example": 10},
                        "has_next": {"type": "boolean", "example": True},
                        "has_previous": {"type": "boolean", "example": False},
                        "next": {"type": "string", "nullable": True},
                        "previous": {"type": "string", "nullable": True},
                    },
                },
            },
        }
