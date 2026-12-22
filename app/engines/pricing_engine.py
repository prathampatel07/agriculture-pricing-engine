from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from app.core.config_loader import parse_iso_bound, validate_pricing_config
from app.core.exceptions import (
    ConfigurationError,
    CouponError,
    InvalidPricingInputError,
    ResourceNotFoundError,
)

MONEY_QUANT = Decimal("0.01")
ZERO = Decimal("0.00")
HUNDRED = Decimal("100")

# Documented assumption for the default calculation order:
# 1. subtotal = round(base_price * quantity)
# 2. Eligible active discount rules applied sequentially in (priority ASC, id ASC)
#    order; an exclusive discount stops subsequent discount rules and cannot be
#    combined with an already applied discount.
# 3. Coupon rule validated (eligibility checked against original subtotal) and
#    applied against amount_after_discounts.
# 4. GST applied on taxable_amount (post-discount, post-coupon).
# 5. final_amount = taxable_amount + gst_amount.
CALCULATION_ORDER: tuple[str, ...] = (
    "subtotal",
    "eligible_discounts_sequential_by_priority",
    "coupon_after_discounts",
    "gst_on_taxable_amount",
    "final_payable_amount",
)


def round_money(value: Decimal) -> Decimal:
    """Round a Decimal monetary value to 2 decimal places using HALF_UP."""

    return value.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def to_decimal(
    value: Decimal | int | float | str,
    field_name: str,
) -> Decimal:
    """Safely convert numeric values to a finite Decimal without float drift."""

    if isinstance(value, bool):
        raise InvalidPricingInputError(f"'{field_name}' must be a number.")

    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise InvalidPricingInputError(
            f"'{field_name}' must be a valid decimal number."
        ) from exc

    if not dec.is_finite():
        raise InvalidPricingInputError(
            f"'{field_name}' must be a finite number."
        )

    return dec


def _normalize_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _normalize_datetime(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


@dataclass(frozen=True)
class PricingInput:
    """Validated domain input passed into PricingEngine.calculate."""

    base_price: Decimal | int | float | str
    quantity: int
    product_name: str | None = None
    product_category: str | None = None
    customer_tier: str | None = None
    coupon_code: str | None = None
    gst_slab_id: str | None = None
    pricing_date: datetime | None = None


@dataclass(frozen=True)
class AppliedRule:
    """A discount or coupon rule applied during pricing calculation."""

    id: str
    name: str
    rule_type: str
    configured_value: Decimal
    applied_amount: Decimal
    priority: int | None = None
    is_exclusive: bool = False
    code: str | None = None


@dataclass(frozen=True)
class SkippedRule:
    """A discount rule that was not applied, along with the reason."""

    id: str
    name: str
    reason: str


@dataclass(frozen=True)
class PricingBreakdown:
    """Complete deterministic breakdown produced by the pricing engine."""

    base_price: Decimal
    quantity: int
    subtotal: Decimal
    applied_discounts: tuple[AppliedRule, ...]
    skipped_discounts: tuple[SkippedRule, ...]
    discount_amount: Decimal
    amount_after_discounts: Decimal
    applied_coupon: AppliedRule | None
    coupon_discount: Decimal
    taxable_amount: Decimal
    gst_slab_id: str | None
    gst_rate: Decimal
    gst_amount: Decimal
    final_amount: Decimal
    calculation_order: tuple[str, ...] = CALCULATION_ORDER


def _evaluate_conditions(
    conditions: dict[str, Any],
    *,
    subtotal: Decimal,
    quantity: int,
    product_category: str | None,
    customer_tier: str | None,
    evaluation_time: datetime,
) -> tuple[bool, str | None]:
    """Check whether all configured conditions on a rule are satisfied."""

    if "min_purchase_amount" in conditions:
        min_amount = to_decimal(
            conditions["min_purchase_amount"],
            "min_purchase_amount",
        )
        if subtotal < min_amount:
            return (
                False,
                f"Minimum purchase amount of {round_money(min_amount)} not met.",
            )

    if "min_quantity" in conditions:
        min_qty = conditions["min_quantity"]
        if quantity < min_qty:
            return (
                False,
                f"Minimum quantity of {min_qty} not met.",
            )

    if "categories" in conditions:
        allowed_categories = {
            item.strip().lower() for item in conditions["categories"]
        }
        actual_category = product_category.lower() if product_category else ""
        if actual_category not in allowed_categories:
            return (
                False,
                "Product category is not eligible for this rule.",
            )

    if "customer_tiers" in conditions:
        allowed_tiers = {
            item.strip().lower() for item in conditions["customer_tiers"]
        }
        actual_tier = customer_tier.lower() if customer_tier else ""
        if actual_tier not in allowed_tiers:
            return (
                False,
                "Customer tier is not eligible for this rule.",
            )

    if "valid_from" in conditions:
        valid_from = parse_iso_bound(conditions["valid_from"], "valid_from")
        if evaluation_time < valid_from:
            return (False, "Rule is not yet valid on the pricing date.")

    if "valid_until" in conditions:
        valid_until = parse_iso_bound(
            conditions["valid_until"],
            "valid_until",
            end_of_day=True,
        )
        if evaluation_time > valid_until:
            return (False, "Rule has expired on the pricing date.")

    return (True, None)


def _compute_rule_reduction(
    rule: dict[str, Any],
    base_amount: Decimal,
) -> Decimal:
    """Compute the capped monetary reduction for a discount or coupon rule."""

    if base_amount <= ZERO:
        return ZERO

    rule_type = rule["type"]
    value = to_decimal(rule["value"], f"{rule['id']}.value")

    if rule_type == "percentage":
        raw_reduction = round_money(base_amount * value / HUNDRED)
    elif rule_type == "fixed_amount":
        raw_reduction = round_money(value)
    else:
        raise ConfigurationError(f"Unsupported rule type: '{rule_type}'.")

    conditions = rule.get("conditions", {})
    if "max_discount_amount" in conditions:
        cap = round_money(
            to_decimal(conditions["max_discount_amount"], "max_discount_amount")
        )
        raw_reduction = min(raw_reduction, cap)

    return min(raw_reduction, base_amount)


class PricingEngine:
    """Deterministic, configuration-driven pricing engine using Decimal math."""

    def __init__(self, config: dict[str, Any]) -> None:
        try:
            validate_pricing_config(config)
        except ValueError as exc:
            raise ConfigurationError(str(exc)) from exc
        self._config = config

    def _validate_inputs(
        self,
        pricing_input: PricingInput,
    ) -> tuple[Decimal, int, str | None, str | None, str | None, str | None, datetime]:
        base_price = to_decimal(pricing_input.base_price, "base_price")
        if base_price < ZERO:
            raise InvalidPricingInputError(
                "'base_price' cannot be negative."
            )
        base_price = round_money(base_price)

        quantity = pricing_input.quantity
        if isinstance(quantity, bool) or not isinstance(quantity, int):
            raise InvalidPricingInputError("'quantity' must be an integer.")
        if quantity <= 0:
            raise InvalidPricingInputError(
                "'quantity' must be greater than zero."
            )

        product_category = _normalize_optional_text(
            pricing_input.product_category
        )
        customer_tier = _normalize_optional_text(pricing_input.customer_tier)
        coupon_code = _normalize_optional_text(pricing_input.coupon_code)
        gst_slab_id = _normalize_optional_text(pricing_input.gst_slab_id)
        evaluation_time = _normalize_datetime(pricing_input.pricing_date)

        return (
            base_price,
            quantity,
            product_category,
            customer_tier,
            coupon_code,
            gst_slab_id,
            evaluation_time,
        )

    def _resolve_gst_slab(
        self,
        gst_slab_id: str | None,
    ) -> tuple[str | None, Decimal]:
        if gst_slab_id is None:
            return (None, Decimal("0"))

        for slab in self._config["gst_slabs"]:
            if slab["id"] == gst_slab_id:
                return (
                    slab["id"],
                    to_decimal(slab["rate"], f"gst_slabs.{slab['id']}.rate"),
                )

        raise ResourceNotFoundError(
            f"GST slab '{gst_slab_id}' was not found in pricing configuration.",
            code="gst_slab_not_found",
        )

    def _apply_discounts(
        self,
        *,
        subtotal: Decimal,
        quantity: int,
        product_category: str | None,
        customer_tier: str | None,
        evaluation_time: datetime,
    ) -> tuple[tuple[AppliedRule, ...], tuple[SkippedRule, ...], Decimal]:
        eligible_rules: list[dict[str, Any]] = []
        skipped: list[SkippedRule] = []
        seen_ids: set[str] = set()

        for rule in self._config["discount_rules"]:
            rule_id = rule["id"]
            rule_name = rule["name"]

            if rule_id in seen_ids:
                skipped.append(
                    SkippedRule(rule_id, rule_name, "duplicate_rule_id")
                )
                continue
            seen_ids.add(rule_id)

            if not rule["is_active"]:
                skipped.append(SkippedRule(rule_id, rule_name, "inactive"))
                continue

            is_eligible, _ = _evaluate_conditions(
                rule["conditions"],
                subtotal=subtotal,
                quantity=quantity,
                product_category=product_category,
                customer_tier=customer_tier,
                evaluation_time=evaluation_time,
            )
            if not is_eligible:
                skipped.append(
                    SkippedRule(rule_id, rule_name, "condition_not_met")
                )
                continue

            eligible_rules.append(rule)

        # Lower numeric priority runs first; rule ID breaks ties deterministically.
        eligible_rules.sort(key=lambda item: (item["priority"], item["id"]))

        applied: list[AppliedRule] = []
        applied_ids: set[str] = set()
        remaining = subtotal
        exclusive_applied = False

        for rule in eligible_rules:
            rule_id = rule["id"]
            rule_name = rule["name"]

            if rule_id in applied_ids:
                skipped.append(
                    SkippedRule(rule_id, rule_name, "duplicate_rule_id")
                )
                continue

            if exclusive_applied:
                skipped.append(
                    SkippedRule(rule_id, rule_name, "exclusive_rule_applied")
                )
                continue

            if rule["is_exclusive"] and applied:
                skipped.append(
                    SkippedRule(
                        rule_id,
                        rule_name,
                        "cannot_combine_with_applied_discounts",
                    )
                )
                continue

            reduction = _compute_rule_reduction(rule, remaining)
            if reduction <= ZERO:
                skipped.append(
                    SkippedRule(rule_id, rule_name, "zero_remaining_amount")
                )
                continue

            applied.append(
                AppliedRule(
                    id=rule_id,
                    name=rule_name,
                    rule_type=rule["type"],
                    configured_value=to_decimal(rule["value"], f"{rule_id}.value"),
                    applied_amount=reduction,
                    priority=rule["priority"],
                    is_exclusive=rule["is_exclusive"],
                )
            )
            applied_ids.add(rule_id)
            remaining = round_money(remaining - reduction)

            if rule["is_exclusive"]:
                exclusive_applied = True

        total_discount = round_money(subtotal - remaining)
        return (tuple(applied), tuple(skipped), total_discount)

    def _apply_coupon(
        self,
        *,
        coupon_code: str | None,
        subtotal: Decimal,
        amount_after_discounts: Decimal,
        quantity: int,
        product_category: str | None,
        customer_tier: str | None,
        evaluation_time: datetime,
    ) -> tuple[AppliedRule | None, Decimal]:
        if coupon_code is None:
            return (None, ZERO)

        lookup_key = coupon_code.upper()
        matched_coupon: dict[str, Any] | None = None
        for rule in self._config["coupon_rules"]:
            if rule["code"].strip().upper() == lookup_key:
                matched_coupon = rule
                break

        if matched_coupon is None:
            raise CouponError(
                f"Coupon code '{coupon_code}' is invalid.",
                code="coupon_not_found",
            )

        if not matched_coupon["is_active"]:
            raise CouponError(
                f"Coupon code '{coupon_code}' is inactive.",
                code="coupon_inactive",
            )

        is_eligible, reason = _evaluate_conditions(
            matched_coupon["conditions"],
            subtotal=subtotal,
            quantity=quantity,
            product_category=product_category,
            customer_tier=customer_tier,
            evaluation_time=evaluation_time,
        )
        if not is_eligible:
            raise CouponError(
                f"Coupon code '{coupon_code}' is not eligible: {reason}",
                code="coupon_ineligible",
            )

        reduction = _compute_rule_reduction(
            matched_coupon,
            amount_after_discounts,
        )
        if reduction <= ZERO:
            return (None, ZERO)

        return (
            AppliedRule(
                id=matched_coupon["id"],
                name=matched_coupon["name"],
                rule_type=matched_coupon["type"],
                configured_value=to_decimal(
                    matched_coupon["value"],
                    f"{matched_coupon['id']}.value",
                ),
                applied_amount=reduction,
                code=matched_coupon["code"],
            ),
            reduction,
        )

    def calculate(self, pricing_input: PricingInput) -> PricingBreakdown:
        """Execute the full pricing workflow and return a detailed breakdown."""

        (
            base_price,
            quantity,
            product_category,
            customer_tier,
            coupon_code,
            gst_slab_id,
            evaluation_time,
        ) = self._validate_inputs(pricing_input)

        resolved_gst_id, gst_rate = self._resolve_gst_slab(gst_slab_id)

        subtotal = round_money(base_price * Decimal(quantity))

        applied_discounts, skipped_discounts, discount_amount = (
            self._apply_discounts(
                subtotal=subtotal,
                quantity=quantity,
                product_category=product_category,
                customer_tier=customer_tier,
                evaluation_time=evaluation_time,
            )
        )
        amount_after_discounts = round_money(subtotal - discount_amount)

        applied_coupon, coupon_discount = self._apply_coupon(
            coupon_code=coupon_code,
            subtotal=subtotal,
            amount_after_discounts=amount_after_discounts,
            quantity=quantity,
            product_category=product_category,
            customer_tier=customer_tier,
            evaluation_time=evaluation_time,
        )

        taxable_amount = round_money(amount_after_discounts - coupon_discount)
        gst_amount = round_money(taxable_amount * gst_rate / HUNDRED)
        final_amount = round_money(taxable_amount + gst_amount)

        return PricingBreakdown(
            base_price=base_price,
            quantity=quantity,
            subtotal=subtotal,
            applied_discounts=applied_discounts,
            skipped_discounts=skipped_discounts,
            discount_amount=discount_amount,
            amount_after_discounts=amount_after_discounts,
            applied_coupon=applied_coupon,
            coupon_discount=coupon_discount,
            taxable_amount=taxable_amount,
            gst_slab_id=resolved_gst_id,
            gst_rate=gst_rate,
            gst_amount=gst_amount,
            final_amount=final_amount,
        )
