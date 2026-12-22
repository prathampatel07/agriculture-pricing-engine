from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from app.core.config_loader import load_pricing_config
from app.core.exceptions import (
    ConfigurationError,
    CouponError,
    InvalidPricingInputError,
    ResourceNotFoundError,
)
from app.engines.pricing_engine import (
    CALCULATION_ORDER,
    PricingEngine,
    PricingInput,
    round_money,
)

SAMPLE_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "sample_pricing_rules.json"


def _make_config(
    *,
    discounts: list[dict] | None = None,
    coupons: list[dict] | None = None,
    gst_slabs: list[dict] | None = None,
) -> dict:
    return {
        "schema_version": 1,
        "discount_rules": discounts or [],
        "coupon_rules": coupons or [],
        "gst_slabs": gst_slabs or [],
    }


def test_normal_pricing_without_rules_or_gst():
    engine = PricingEngine(_make_config())

    result = engine.calculate(PricingInput(base_price="250.50", quantity=4))

    assert result.base_price == Decimal("250.50")
    assert result.quantity == 4
    assert result.subtotal == Decimal("1002.00")
    assert result.discount_amount == Decimal("0.00")
    assert result.amount_after_discounts == Decimal("1002.00")
    assert result.coupon_discount == Decimal("0.00")
    assert result.applied_coupon is None
    assert result.taxable_amount == Decimal("1002.00")
    assert result.gst_rate == Decimal("0")
    assert result.gst_amount == Decimal("0.00")
    assert result.final_amount == Decimal("1002.00")
    assert result.calculation_order == CALCULATION_ORDER


def test_percentage_discount_and_max_cap():
    config = _make_config(
        discounts=[
            {
                "id": "PCT_20",
                "name": "20% Off",
                "type": "percentage",
                "value": 20,
                "priority": 1,
                "is_active": True,
                "is_exclusive": False,
                "conditions": {"max_discount_amount": 150},
            }
        ]
    )
    engine = PricingEngine(config)

    result = engine.calculate(PricingInput(base_price="1000.00", quantity=1))

    assert result.discount_amount == Decimal("150.00")
    assert result.taxable_amount == Decimal("850.00")
    assert result.final_amount == Decimal("850.00")
    assert len(result.applied_discounts) == 1
    assert result.applied_discounts[0].applied_amount == Decimal("150.00")


def test_fixed_discount_is_capped_at_subtotal():
    config = _make_config(
        discounts=[
            {
                "id": "FLAT_500",
                "name": "Flat 500 Off",
                "type": "fixed_amount",
                "value": 500,
                "priority": 1,
                "is_active": True,
                "is_exclusive": False,
                "conditions": {},
            }
        ]
    )
    engine = PricingEngine(config)

    result = engine.calculate(PricingInput(base_price="200.00", quantity=1))

    assert result.subtotal == Decimal("200.00")
    assert result.discount_amount == Decimal("200.00")
    assert result.amount_after_discounts == Decimal("0.00")
    assert result.taxable_amount == Decimal("0.00")
    assert result.final_amount == Decimal("0.00")


def test_multiple_discounts_apply_sequentially_by_priority_and_id():
    config = _make_config(
        discounts=[
            {
                "id": "Z_PCT_10",
                "name": "Second 10%",
                "type": "percentage",
                "value": 10,
                "priority": 2,
                "is_active": True,
                "is_exclusive": False,
                "conditions": {},
            },
            {
                "id": "A_FLAT_100",
                "name": "First Flat 100",
                "type": "fixed_amount",
                "value": 100,
                "priority": 1,
                "is_active": True,
                "is_exclusive": False,
                "conditions": {},
            },
            {
                "id": "A_TIE_10",
                "name": "Tie-break 10%",
                "type": "percentage",
                "value": 10,
                "priority": 2,
                "is_active": True,
                "is_exclusive": False,
                "conditions": {},
            },
        ]
    )
    engine = PricingEngine(config)

    result = engine.calculate(PricingInput(base_price="1000.00", quantity=1))

    # Order: A_FLAT_100 (1000 -> 900), A_TIE_10 (900 -> 810), Z_PCT_10 (810 -> 729)
    assert [d.id for d in result.applied_discounts] == [
        "A_FLAT_100",
        "A_TIE_10",
        "Z_PCT_10",
    ]
    assert result.discount_amount == Decimal("271.00")
    assert result.amount_after_discounts == Decimal("729.00")
    assert result.final_amount == Decimal("729.00")


def test_higher_priority_exclusive_discount_blocks_subsequent_rules():
    config = _make_config(
        discounts=[
            {
                "id": "EXCL_25",
                "name": "Exclusive 25%",
                "type": "percentage",
                "value": 25,
                "priority": 1,
                "is_active": True,
                "is_exclusive": True,
                "conditions": {},
            },
            {
                "id": "EXTRA_10",
                "name": "Extra 10%",
                "type": "percentage",
                "value": 10,
                "priority": 2,
                "is_active": True,
                "is_exclusive": False,
                "conditions": {},
            },
        ]
    )
    engine = PricingEngine(config)

    result = engine.calculate(PricingInput(base_price="1000.00", quantity=1))

    assert [d.id for d in result.applied_discounts] == ["EXCL_25"]
    assert result.discount_amount == Decimal("250.00")
    assert result.skipped_discounts[0].id == "EXTRA_10"
    assert result.skipped_discounts[0].reason == "exclusive_rule_applied"


def test_lower_priority_exclusive_discount_skipped_after_non_exclusive():
    config = _make_config(
        discounts=[
            {
                "id": "FIRST_10",
                "name": "Non-exclusive 10%",
                "type": "percentage",
                "value": 10,
                "priority": 1,
                "is_active": True,
                "is_exclusive": False,
                "conditions": {},
            },
            {
                "id": "LATER_EXCL_50",
                "name": "Exclusive 50%",
                "type": "percentage",
                "value": 50,
                "priority": 2,
                "is_active": True,
                "is_exclusive": True,
                "conditions": {},
            },
        ]
    )
    engine = PricingEngine(config)

    result = engine.calculate(PricingInput(base_price="1000.00", quantity=1))

    assert [d.id for d in result.applied_discounts] == ["FIRST_10"]
    assert result.discount_amount == Decimal("100.00")
    assert result.skipped_discounts[0].id == "LATER_EXCL_50"
    assert (
        result.skipped_discounts[0].reason
        == "cannot_combine_with_applied_discounts"
    )


def test_inactive_and_ineligible_rules_are_skipped_with_reasons():
    config = _make_config(
        discounts=[
            {
                "id": "OFF_RULE",
                "name": "Inactive",
                "type": "percentage",
                "value": 50,
                "priority": 1,
                "is_active": False,
                "is_exclusive": False,
                "conditions": {},
            },
            {
                "id": "HIGH_MIN",
                "name": "High Min Spend",
                "type": "fixed_amount",
                "value": 200,
                "priority": 2,
                "is_active": True,
                "is_exclusive": False,
                "conditions": {"min_purchase_amount": 5000},
            },
        ]
    )
    engine = PricingEngine(config)

    result = engine.calculate(PricingInput(base_price="100.00", quantity=2))

    assert result.applied_discounts == ()
    assert result.discount_amount == Decimal("0.00")
    reasons = {item.id: item.reason for item in result.skipped_discounts}
    assert reasons == {
        "OFF_RULE": "inactive",
        "HIGH_MIN": "condition_not_met",
    }


def test_coupon_case_insensitive_and_gst_combined_flow():
    config = _make_config(
        discounts=[
            {
                "id": "BULK_100",
                "name": "Bulk 100",
                "type": "fixed_amount",
                "value": 100,
                "priority": 1,
                "is_active": True,
                "is_exclusive": False,
                "conditions": {"min_quantity": 5},
            }
        ],
        coupons=[
            {
                "id": "C_WELCOME",
                "code": "WELCOME10",
                "name": "Welcome 10%",
                "type": "percentage",
                "value": 10,
                "is_active": True,
                "conditions": {"min_purchase_amount": 500},
            }
        ],
        gst_slabs=[{"id": "GST_5", "rate": 5}],
    )
    engine = PricingEngine(config)

    result = engine.calculate(
        PricingInput(
            base_price="200.00",
            quantity=5,
            coupon_code="  welcome10  ",
            gst_slab_id="GST_5",
        )
    )

    # subtotal = 1000.00 -> discount = 100.00 -> after = 900.00
    # coupon (10% of 900.00) = 90.00 -> taxable = 810.00
    # GST (5% of 810.00) = 40.50 -> final = 850.50
    assert result.subtotal == Decimal("1000.00")
    assert result.discount_amount == Decimal("100.00")
    assert result.amount_after_discounts == Decimal("900.00")
    assert result.applied_coupon is not None
    assert result.applied_coupon.code == "WELCOME10"
    assert result.coupon_discount == Decimal("90.00")
    assert result.taxable_amount == Decimal("810.00")
    assert result.gst_slab_id == "GST_5"
    assert result.gst_rate == Decimal("5")
    assert result.gst_amount == Decimal("40.50")
    assert result.final_amount == Decimal("850.50")


def test_fixed_coupon_exceeding_remaining_amount_never_goes_negative():
    config = _make_config(
        coupons=[
            {
                "id": "C_BIG",
                "code": "BIG500",
                "name": "Big 500",
                "type": "fixed_amount",
                "value": 500,
                "is_active": True,
                "conditions": {},
            }
        ],
        gst_slabs=[{"id": "GST_18", "rate": 18}],
    )
    engine = PricingEngine(config)

    result = engine.calculate(
        PricingInput(
            base_price="120.00",
            quantity=1,
            coupon_code="BIG500",
            gst_slab_id="GST_18",
        )
    )

    assert result.coupon_discount == Decimal("120.00")
    assert result.taxable_amount == Decimal("0.00")
    assert result.gst_amount == Decimal("0.00")
    assert result.final_amount == Decimal("0.00")


def test_coupon_errors_for_invalid_inactive_and_ineligible_codes():
    config = _make_config(
        coupons=[
            {
                "id": "C_OFF",
                "code": "OLD10",
                "name": "Old Coupon",
                "type": "percentage",
                "value": 10,
                "is_active": False,
                "conditions": {},
            },
            {
                "id": "C_DATED",
                "code": "SPRING26",
                "name": "Spring Promo",
                "type": "fixed_amount",
                "value": 50,
                "is_active": True,
                "conditions": {
                    "min_purchase_amount": 1000,
                    "valid_from": "2026-03-01",
                    "valid_until": "2026-03-31",
                },
            },
        ]
    )
    engine = PricingEngine(config)

    with pytest.raises(CouponError, match="invalid"):
        engine.calculate(PricingInput(base_price="500", quantity=1, coupon_code="NOPE"))

    with pytest.raises(CouponError, match="inactive"):
        engine.calculate(PricingInput(base_price="500", quantity=1, coupon_code="OLD10"))

    with pytest.raises(CouponError, match="Minimum purchase"):
        engine.calculate(
            PricingInput(
                base_price="500",
                quantity=1,
                coupon_code="SPRING26",
                pricing_date=datetime(2026, 3, 15, tzinfo=timezone.utc),
            )
        )

    with pytest.raises(CouponError, match="expired"):
        engine.calculate(
            PricingInput(
                base_price="1200",
                quantity=1,
                coupon_code="SPRING26",
                pricing_date=datetime(2026, 4, 1, 0, 0, tzinfo=timezone.utc),
            )
        )

    with pytest.raises(CouponError, match="not yet valid"):
        engine.calculate(
            PricingInput(
                base_price="1200",
                quantity=1,
                coupon_code="SPRING26",
                pricing_date=datetime(2026, 2, 28, 23, 59, tzinfo=timezone.utc),
            )
        )

    # Date-only valid_until is inclusive through end of day UTC.
    valid = engine.calculate(
        PricingInput(
            base_price="1200",
            quantity=1,
            coupon_code="SPRING26",
            pricing_date=datetime(2026, 3, 31, 23, 0, tzinfo=timezone.utc),
        )
    )
    assert valid.coupon_discount == Decimal("50.00")


def test_unknown_gst_slab_raises_not_found():
    engine = PricingEngine(_make_config(gst_slabs=[{"id": "GST_5", "rate": 5}]))

    with pytest.raises(ResourceNotFoundError, match="GST_12"):
        engine.calculate(
            PricingInput(base_price="100", quantity=1, gst_slab_id="GST_12")
        )


def test_zero_base_price_and_zero_remaining_coupon_behavior():
    config = _make_config(
        discounts=[
            {
                "id": "FLAT_10",
                "name": "Flat 10",
                "type": "fixed_amount",
                "value": 10,
                "priority": 1,
                "is_active": True,
                "is_exclusive": False,
                "conditions": {},
            }
        ],
        coupons=[
            {
                "id": "C_10",
                "code": "SAVE10",
                "name": "Save 10",
                "type": "percentage",
                "value": 10,
                "is_active": True,
                "conditions": {},
            }
        ],
        gst_slabs=[{"id": "GST_5", "rate": 5}],
    )
    engine = PricingEngine(config)

    result = engine.calculate(
        PricingInput(
            base_price="0.00",
            quantity=3,
            coupon_code="SAVE10",
            gst_slab_id="GST_5",
        )
    )

    assert result.subtotal == Decimal("0.00")
    assert result.discount_amount == Decimal("0.00")
    assert result.applied_coupon is None
    assert result.coupon_discount == Decimal("0.00")
    assert result.gst_amount == Decimal("0.00")
    assert result.final_amount == Decimal("0.00")


@pytest.mark.parametrize(
    "base_price,quantity,match",
    [
        ("-10.00", 1, "cannot be negative"),
        ("100.00", 0, "greater than zero"),
        ("100.00", -2, "greater than zero"),
        ("100.00", True, "must be an integer"),
        ("100.00", 1.5, "must be an integer"),
        (True, 1, "must be a number"),
        ("NaN", 1, "finite"),
        ("Infinity", 1, "finite"),
        ("abc", 1, "valid decimal"),
    ],
)
def test_invalid_inputs_are_rejected(base_price, quantity, match):
    engine = PricingEngine(_make_config())

    with pytest.raises(InvalidPricingInputError, match=match):
        engine.calculate(PricingInput(base_price=base_price, quantity=quantity))


def test_decimal_precision_and_round_half_up():
    assert round_money(Decimal("10.005")) == Decimal("10.01")
    assert round_money(Decimal("10.004")) == Decimal("10.00")

    config = _make_config(
        discounts=[
            {
                "id": "PCT_33",
                "name": "Third Off",
                "type": "percentage",
                "value": 33.33,
                "priority": 1,
                "is_active": True,
                "is_exclusive": False,
                "conditions": {},
            }
        ],
        gst_slabs=[{"id": "GST_2_5", "rate": 2.5}],
    )
    engine = PricingEngine(config)

    # 0.10 * 3 = 0.30 (exact Decimal, no float 0.30000000000000004)
    small = engine.calculate(PricingInput(base_price="0.10", quantity=3))
    assert small.subtotal == Decimal("0.30")

    result = engine.calculate(
        PricingInput(base_price="19.99", quantity=3, gst_slab_id="GST_2_5")
    )
    # subtotal = 59.97; discount = 59.97 * 33.33 / 100 = 19.988001 -> 19.99
    # taxable = 39.98; gst = 39.98 * 2.5 / 100 = 0.9995 -> 1.00; final = 40.98
    assert result.subtotal == Decimal("59.97")
    assert result.discount_amount == Decimal("19.99")
    assert result.taxable_amount == Decimal("39.98")
    assert result.gst_amount == Decimal("1.00")
    assert result.final_amount == Decimal("40.98")
    # Breakdown identity invariant:
    assert result.subtotal - result.discount_amount == result.amount_after_discounts
    assert result.amount_after_discounts - result.coupon_discount == result.taxable_amount
    assert result.taxable_amount + result.gst_amount == result.final_amount


def test_engine_rejects_invalid_configuration():
    with pytest.raises(ConfigurationError):
        PricingEngine({"schema_version": 99})


def test_sample_config_full_scenario_is_deterministic():
    config = load_pricing_config(SAMPLE_CONFIG_PATH)
    engine = PricingEngine(config)
    payload = PricingInput(
        base_price="500.00",
        quantity=6,
        product_category="seeds",
        customer_tier="gold",
        coupon_code="WELCOME10",
        gst_slab_id="GST_5",
    )

    first = engine.calculate(payload)
    second = engine.calculate(payload)

    assert first == second
    # subtotal = 3000 (< 5000 so SEASONAL_EXCLUSIVE_20 skipped; qty 6 < 10 so BULK_FLAT_250 skipped)
    # MEMBER_10: 3000 -> 2700 (300.00 off)
    # SEEDS_5: 2700 -> 2565 (135.00 off)
    # WELCOME10: 2565 -> 2308.50 (256.50 off)
    # GST_5: 2308.50 * 0.05 = 115.425 -> 115.43 (HALF_UP)
    # final = 2423.93
    assert [d.id for d in first.applied_discounts] == ["MEMBER_10", "SEEDS_5"]
    assert first.discount_amount == Decimal("435.00")
    assert first.coupon_discount == Decimal("256.50")
    assert first.taxable_amount == Decimal("2308.50")
    assert first.gst_amount == Decimal("115.43")
    assert first.final_amount == Decimal("2423.93")
