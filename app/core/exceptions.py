from typing import Any


class PricingError(Exception):
    """Base domain exception mapped to structured HTTP error responses."""

    status_code: int = 400
    code: str = "pricing_error"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        self.details = details


class ConfigurationError(PricingError):
    """Raised when pricing configuration cannot be loaded or is invalid."""

    status_code = 500
    code = "configuration_error"


class InvalidPricingInputError(PricingError):
    """Raised when pricing input values violate domain constraints."""

    status_code = 400
    code = "invalid_pricing_input"


class CouponError(PricingError):
    """Raised when a coupon code is unknown, inactive, or ineligible."""

    status_code = 400
    code = "invalid_coupon"


class ResourceNotFoundError(PricingError):
    """Raised when a requested resource (e.g., GST slab or record) does not exist."""

    status_code = 404
    code = "not_found"


class ConflictError(PricingError):
    """Raised when an operation conflicts with the current state of a resource."""

    status_code = 409
    code = "conflict"
