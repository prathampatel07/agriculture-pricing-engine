from pathlib import Path

import pytest

from app.core.config_loader import (
    load_pricing_config,
    validate_conditions,
    validate_gst_slab,
    validate_pricing_config,
)


SAMPLE_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "sample_pricing_rules.json"


def test_load_sample_pricing_rules_is_valid():
    config = load_pricing_config(SAMPLE_CONFIG_PATH)

    assert config["schema_version"] == 1
    assert len(config["discount_rules"]) == 5
    assert len(config["coupon_rules"]) == 3
    assert len(config["gst_slabs"]) == 4


def test_duplicate_coupon_codes_case_insensitive_are_rejected():
    config = {
        "schema_version": 1,
        "discount_rules": [],
        "coupon_rules": [
            {
                "id": "C1",
                "code": "SAVE10",
                "name": "Save 10",
                "type": "percentage",
                "value": 10,
                "is_active": True,
                "conditions": {},
            },
            {
                "id": "C2",
                "code": " save10 ",
                "name": "Duplicate Save 10",
                "type": "fixed_amount",
                "value": 50,
                "is_active": True,
                "conditions": {},
            },
        ],
        "gst_slabs": [],
    }

    with pytest.raises(ValueError, match="Duplicate coupon code"):
        validate_pricing_config(config)


def test_validate_conditions_accepts_supported_fields():
    validate_conditions(
        {
            "min_purchase_amount": 500,
            "min_quantity": 2,
            "max_discount_amount": 250.5,
            "categories": ["seeds", "fertilizers"],
            "customer_tiers": ["gold"],
            "valid_from": "2026-01-01",
            "valid_until": "2026-12-31",
        }
    )


@pytest.mark.parametrize(
    "conditions,match",
    [
        ({"min_purchase_amount": -1}, "non-negative finite"),
        ({"min_purchase_amount": True}, "must be a number"),
        ({"min_purchase_amount": float("nan")}, "non-negative finite"),
        ({"min_quantity": 0}, "at least 1"),
        ({"min_quantity": True}, "must be an integer"),
        ({"max_discount_amount": 0}, "positive finite"),
        ({"categories": []}, "non-empty list"),
        ({"customer_tiers": ["   "]}, "non-empty string"),
        ({"valid_from": "not-a-date"}, "ISO-8601"),
        (
            {"valid_from": "2026-06-10", "valid_until": "2026-06-01"},
            "cannot be later",
        ),
        (
            {
                "valid_from": "2026-06-10T10:00:00Z",
                "valid_until": "2026-06-09",
            },
            "cannot be later",
        ),
    ],
)
def test_validate_conditions_rejects_invalid_values(conditions, match):
    with pytest.raises(ValueError, match=match):
        validate_conditions(conditions)


def test_gst_slab_rejects_empty_optional_name_or_description():
    with pytest.raises(ValueError, match="name"):
        validate_gst_slab({"id": "GST_5", "rate": 5, "name": "   "})

    with pytest.raises(ValueError, match="description"):
        validate_gst_slab({"id": "GST_5", "rate": 5, "description": ""})
