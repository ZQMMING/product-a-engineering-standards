"""Error envelope shared by the gateway and both product backends."""

from __future__ import annotations


class ApiError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        status: int = 422,
        field: str | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.field = field
        self.retryable = retryable

    def to_dict(self, correlation_id: str) -> dict:
        errors = []
        if self.field:
            errors.append({"field": self.field, "message": self.message})
        return {
            "code": self.code,
            "message": self.message,
            "correlation_id": correlation_id,
            "field_errors": errors,
            "retryable": self.retryable,
        }
