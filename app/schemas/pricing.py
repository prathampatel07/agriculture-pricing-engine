from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class PricingCalculationRequest(BaseModel):
    """Request payload for calculating the final price of an agricultural product."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "product_name": "Organic Wheat Seeds",
                "product_category": "seeds",
                "customer_tier": "gold",
                "base_price": "500.00",
                "quantity": 10,
                "coupon_code": "WELCOME10",
                "gst_slab_id": "GST_5",
                "persist": True,
            }
        }
    )

    base_price: Decimal = Field(
        ...,
        ge=0,
        allow_inf_nan=False,
        description="Unit base price before discounts and GST (non-negative).",
    )
    quantity: int = Field(
        ...,
        gt=0,
        description="Number of units being purchased (must be at least 1).",
    )
    product_name: str | None = Field(default=None, max_length=200)
    product_category: str | None = Field(default=None, max_length=100)
    customer_tier: str | None = Field(default=None, max_length=100)
    coupon_code: str | None = Field(default=None, max_length=100)
    gst_slab_id: str | None = Field(default=None, max_length=100)
    pricing_date: datetime | None = Field(
        default=None,
        description="Optional ISO-8601 date/datetime used to evaluate rule validity.",
    )
    persist: bool = Field(
        default=True,
        description="Persist the calculated pricing breakdown to the database.",
    )

    @field_validator("base_price", mode="before")
    @classmethod
    def reject_bool_base_price(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("base_price must be a number, not a boolean.")
        return value

    @field_validator("quantity", mode="before")
    @classmethod
    def validate_strict_integer_quantity(cls, value: Any) -> Any:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("quantity must be an integer.")
        return value

    @field_validator(
        "product_name",
        "product_category",
        "customer_tier",
        "coupon_code",
        "gst_slab_id",
        mode="before",
    )
    @classmethod
    def normalize_optional_strings(cls, value: Any) -> Any:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("Field must be a string.")
        stripped = value.strip()
        return stripped or None


class AppliedRuleResponse(BaseModel):
    """Details of a single discount or coupon rule applied to a calculation."""

    id: str
    name: str
    type: Literal["percentage", "fixed_amount"]
    configured_value: Decimal
    applied_amount: Decimal
    priority: int | None = None
    is_exclusive: bool = False
    code: str | None = None


class SkippedRuleResponse(BaseModel):
    """Details of a discount rule skipped during calculation and why."""

    id: str
    name: str
    reason: str


class PricingCalculationResponse(BaseModel):
    """Response payload containing the full itemized pricing breakdown."""

    record_id: int | None = None
    reference_id: str | None = None
    product_name: str | None = None
    product_category: str | None = None
    customer_tier: str | None = None
    base_price: Decimal
    quantity: int
    subtotal: Decimal
    applied_discounts: list[AppliedRuleResponse]
    skipped_discounts: list[SkippedRuleResponse]
    discount_amount: Decimal
    amount_after_discounts: Decimal
    applied_coupon: AppliedRuleResponse | None = None
    coupon_discount: Decimal
    taxable_amount: Decimal
    gst_slab_id: str | None = None
    gst_rate: Decimal
    gst_amount: Decimal
    final_amount: Decimal
    calculation_order: list[str]
    persisted: bool
    created_at: datetime | None = None


class PricingRecordResponse(BaseModel):
    """Persisted pricing record including soft-delete and retention metadata."""

    id: int
    reference_id: str
    product_name: str | None = None
    product_category: str | None = None
    customer_tier: str | None = None
    base_price: Decimal
    quantity: int
    subtotal: Decimal
    applied_discounts: list[AppliedRuleResponse]
    skipped_discounts: list[SkippedRuleResponse]
    discount_amount: Decimal
    amount_after_discounts: Decimal
    applied_coupon: AppliedRuleResponse | None = None
    coupon_discount: Decimal
    taxable_amount: Decimal
    gst_slab_id: str | None = None
    gst_rate: Decimal
    gst_amount: Decimal
    final_amount: Decimal
    calculation_order: list[str]
    is_deleted: bool
    deleted_at: datetime | None = None
    retention_until: datetime
    created_at: datetime
    updated_at: datetime


class PricingRecordListResponse(BaseModel):
    """Paginated list of pricing records."""

    items: list[PricingRecordResponse]
    total: int
    limit: int
    offset: int


class PricingConfigResponse(BaseModel):
    """Active pricing configuration exposed through the API."""

    schema_version: int
    config_source: str
    discount_rules: list[dict[str, Any]]
    coupon_rules: list[dict[str, Any]]
    gst_slabs: list[dict[str, Any]]
    calculation_order: list[str]


class ErrorDetail(BaseModel):
    """Structured error body returned by all API error responses."""

    code: str
    message: str
    details: list[dict[str, Any]] | None = None


class ErrorResponse(BaseModel):
    """Standard error envelope returned on 4xx and 5xx API errors."""

    status: Literal["error"] = "error"
    error: ErrorDetail
