import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.core.config_loader import load_pricing_config
from app.core.exceptions import (
    ConfigurationError,
    ConflictError,
    ResourceNotFoundError,
)
from app.core.settings import load_settings
from app.engines.pricing_engine import (
    CALCULATION_ORDER,
    AppliedRule,
    PricingBreakdown,
    PricingEngine,
    PricingInput,
    SkippedRule,
    round_money,
)
from app.models.pricing_record import PricingRecord
from app.repositories.pricing_repository import PricingRepository
from app.schemas.pricing import (
    AppliedRuleResponse,
    PricingCalculationRequest,
    PricingCalculationResponse,
    PricingConfigResponse,
    PricingRecordListResponse,
    PricingRecordResponse,
    SkippedRuleResponse,
)


def _ensure_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _add_years(dt: datetime, years: int) -> datetime:
    target_year = dt.year + years
    try:
        return dt.replace(year=target_year)
    except ValueError:
        # Handle Feb 29 on leap years safely.
        return dt.replace(year=target_year, day=28)


def _format_rate(rate: Decimal) -> Decimal:
    normalized = rate.normalize()
    if normalized == 0:
        return Decimal("0")
    # Avoid scientific notation (e.g., 1E+1 -> 10).
    return Decimal(format(normalized, "f"))


def _serialize_applied_rule(rule: AppliedRule) -> dict[str, Any]:
    return {
        "id": rule.id,
        "name": rule.name,
        "type": rule.rule_type,
        "configured_value": str(rule.configured_value),
        "applied_amount": str(round_money(rule.applied_amount)),
        "priority": rule.priority,
        "is_exclusive": rule.is_exclusive,
        "code": rule.code,
    }


def _serialize_skipped_rule(rule: SkippedRule) -> dict[str, str]:
    return {
        "id": rule.id,
        "name": rule.name,
        "reason": rule.reason,
    }


def _to_applied_rule_response(rule: AppliedRule) -> AppliedRuleResponse:
    return AppliedRuleResponse(
        id=rule.id,
        name=rule.name,
        type=rule.rule_type,  # type: ignore[arg-type]
        configured_value=rule.configured_value,
        applied_amount=round_money(rule.applied_amount),
        priority=rule.priority,
        is_exclusive=rule.is_exclusive,
        code=rule.code,
    )


def _to_skipped_rule_response(rule: SkippedRule) -> SkippedRuleResponse:
    return SkippedRuleResponse(
        id=rule.id,
        name=rule.name,
        reason=rule.reason,
    )


def _build_breakdown_json(breakdown: PricingBreakdown) -> str:
    payload = {
        "applied_discounts": [
            _serialize_applied_rule(rule)
            for rule in breakdown.applied_discounts
        ],
        "skipped_discounts": [
            _serialize_skipped_rule(rule)
            for rule in breakdown.skipped_discounts
        ],
        "applied_coupon": (
            _serialize_applied_rule(breakdown.applied_coupon)
            if breakdown.applied_coupon is not None
            else None
        ),
        "calculation_order": list(breakdown.calculation_order),
    }
    return json.dumps(payload)


def _record_to_response(record: PricingRecord) -> PricingRecordResponse:
    payload = json.loads(record.breakdown_json)
    created_at = _ensure_utc(record.created_at)
    updated_at = _ensure_utc(record.updated_at)
    retention_until = _ensure_utc(record.retention_until)
    assert created_at is not None
    assert updated_at is not None
    assert retention_until is not None

    applied_coupon_data = payload.get("applied_coupon")
    return PricingRecordResponse(
        id=record.id,
        reference_id=record.reference_id,
        product_name=record.product_name,
        product_category=record.product_category,
        customer_tier=record.customer_tier,
        base_price=round_money(Decimal(str(record.base_price))),
        quantity=record.quantity,
        subtotal=round_money(Decimal(str(record.subtotal))),
        applied_discounts=[
            AppliedRuleResponse.model_validate(item)
            for item in payload.get("applied_discounts", [])
        ],
        skipped_discounts=[
            SkippedRuleResponse.model_validate(item)
            for item in payload.get("skipped_discounts", [])
        ],
        discount_amount=round_money(Decimal(str(record.discount_amount))),
        amount_after_discounts=round_money(
            Decimal(str(record.amount_after_discounts))
        ),
        applied_coupon=(
            AppliedRuleResponse.model_validate(applied_coupon_data)
            if applied_coupon_data is not None
            else None
        ),
        coupon_discount=round_money(Decimal(str(record.coupon_discount))),
        taxable_amount=round_money(Decimal(str(record.taxable_amount))),
        gst_slab_id=record.gst_slab_id,
        gst_rate=_format_rate(Decimal(str(record.gst_rate))),
        gst_amount=round_money(Decimal(str(record.gst_amount))),
        final_amount=round_money(Decimal(str(record.final_amount))),
        calculation_order=payload.get(
            "calculation_order",
            list(CALCULATION_ORDER),
        ),
        is_deleted=record.is_deleted,
        deleted_at=_ensure_utc(record.deleted_at),
        retention_until=retention_until,
        created_at=created_at,
        updated_at=updated_at,
    )


class PricingService:
    """Application service coordinating configuration, engine execution, and persistence."""

    def __init__(
        self,
        *,
        config_path: Path | None = None,
        retention_years: int | None = None,
    ) -> None:
        settings = load_settings()
        self._config_path = config_path or settings.pricing_config_path
        self._retention_years = (
            retention_years
            if retention_years is not None
            else settings.retention_years
        )

    def _load_config(self) -> dict[str, Any]:
        try:
            return load_pricing_config(self._config_path)
        except FileNotFoundError as exc:
            raise ConfigurationError(
                f"Pricing configuration file not found: '{self._config_path.name}'."
            ) from exc
        except json.JSONDecodeError as exc:
            raise ConfigurationError(
                f"Pricing configuration file contains invalid JSON: {exc.msg}."
            ) from exc
        except ValueError as exc:
            raise ConfigurationError(str(exc)) from exc

    def get_config(self) -> PricingConfigResponse:
        config = self._load_config()
        return PricingConfigResponse(
            schema_version=config["schema_version"],
            config_source=self._config_path.name,
            discount_rules=config["discount_rules"],
            coupon_rules=config["coupon_rules"],
            gst_slabs=config["gst_slabs"],
            calculation_order=list(CALCULATION_ORDER),
        )

    def calculate_price(
        self,
        request: PricingCalculationRequest,
        db: Session | None = None,
    ) -> PricingCalculationResponse:
        config = self._load_config()
        engine = PricingEngine(config)

        breakdown = engine.calculate(
            PricingInput(
                base_price=request.base_price,
                quantity=request.quantity,
                product_name=request.product_name,
                product_category=request.product_category,
                customer_tier=request.customer_tier,
                coupon_code=request.coupon_code,
                gst_slab_id=request.gst_slab_id,
                pricing_date=request.pricing_date,
            )
        )

        record_id: int | None = None
        reference_id: str | None = None
        created_at: datetime | None = None
        persisted = False

        if request.persist and db is not None:
            now = datetime.now(timezone.utc)
            record = PricingRecord(
                product_name=request.product_name,
                product_category=request.product_category,
                customer_tier=request.customer_tier,
                base_price=breakdown.base_price,
                quantity=breakdown.quantity,
                subtotal=breakdown.subtotal,
                discount_amount=breakdown.discount_amount,
                amount_after_discounts=breakdown.amount_after_discounts,
                coupon_code=(
                    breakdown.applied_coupon.code
                    if breakdown.applied_coupon is not None
                    else request.coupon_code
                ),
                coupon_discount=breakdown.coupon_discount,
                taxable_amount=breakdown.taxable_amount,
                gst_slab_id=breakdown.gst_slab_id,
                gst_rate=breakdown.gst_rate,
                gst_amount=breakdown.gst_amount,
                final_amount=breakdown.final_amount,
                breakdown_json=_build_breakdown_json(breakdown),
                is_deleted=False,
                deleted_at=None,
                retention_until=_add_years(now, self._retention_years),
                created_at=now,
                updated_at=now,
            )
            saved = PricingRepository(db).create(record)
            record_id = saved.id
            reference_id = saved.reference_id
            created_at = _ensure_utc(saved.created_at)
            persisted = True

        return PricingCalculationResponse(
            record_id=record_id,
            reference_id=reference_id,
            product_name=request.product_name,
            product_category=request.product_category,
            customer_tier=request.customer_tier,
            base_price=breakdown.base_price,
            quantity=breakdown.quantity,
            subtotal=breakdown.subtotal,
            applied_discounts=[
                _to_applied_rule_response(rule)
                for rule in breakdown.applied_discounts
            ],
            skipped_discounts=[
                _to_skipped_rule_response(rule)
                for rule in breakdown.skipped_discounts
            ],
            discount_amount=breakdown.discount_amount,
            amount_after_discounts=breakdown.amount_after_discounts,
            applied_coupon=(
                _to_applied_rule_response(breakdown.applied_coupon)
                if breakdown.applied_coupon is not None
                else None
            ),
            coupon_discount=breakdown.coupon_discount,
            taxable_amount=breakdown.taxable_amount,
            gst_slab_id=breakdown.gst_slab_id,
            gst_rate=_format_rate(breakdown.gst_rate),
            gst_amount=breakdown.gst_amount,
            final_amount=breakdown.final_amount,
            calculation_order=list(breakdown.calculation_order),
            persisted=persisted,
            created_at=created_at,
        )

    def get_record(
        self,
        record_id: int,
        db: Session,
        *,
        include_deleted: bool = False,
    ) -> PricingRecordResponse:
        record = PricingRepository(db).get_by_id(
            record_id,
            include_deleted=include_deleted,
        )
        if record is None:
            raise ResourceNotFoundError(
                f"Pricing record '{record_id}' was not found.",
                code="record_not_found",
            )
        return _record_to_response(record)

    def list_records(
        self,
        db: Session,
        *,
        status: str = "active",
        limit: int = 50,
        offset: int = 0,
    ) -> PricingRecordListResponse:
        items, total = PricingRepository(db).list_records(
            status=status,
            limit=limit,
            offset=offset,
        )
        return PricingRecordListResponse(
            items=[_record_to_response(record) for record in items],
            total=total,
            limit=limit,
            offset=offset,
        )

    def soft_delete_record(
        self,
        record_id: int,
        db: Session,
    ) -> PricingRecordResponse:
        repo = PricingRepository(db)
        record = repo.get_by_id(record_id, include_deleted=True)
        if record is None:
            raise ResourceNotFoundError(
                f"Pricing record '{record_id}' was not found.",
                code="record_not_found",
            )
        if record.is_deleted:
            raise ConflictError(
                f"Pricing record '{record_id}' is already archived.",
                code="record_already_archived",
            )
        updated = repo.soft_delete(record)
        return _record_to_response(updated)

    def restore_record(
        self,
        record_id: int,
        db: Session,
    ) -> PricingRecordResponse:
        repo = PricingRepository(db)
        record = repo.get_by_id(record_id, include_deleted=True)
        if record is None:
            raise ResourceNotFoundError(
                f"Pricing record '{record_id}' was not found.",
                code="record_not_found",
            )
        if not record.is_deleted:
            raise ConflictError(
                f"Pricing record '{record_id}' is already active.",
                code="record_already_active",
            )
        updated = repo.restore(record)
        return _record_to_response(updated)


def get_pricing_service() -> PricingService:
    """FastAPI dependency returning a PricingService using current settings."""

    return PricingService()
