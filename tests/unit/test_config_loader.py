


import json

import pytest

from app.core.config_loader import (
    load_pricing_config,
    validate_pricing_config,
    validate_discount_rule,
    validate_coupon_rule,
    validate_gst_slab,
)


@pytest.fixture
def valid_config():
    return {
        "schema_version": 1,
        "discount_rules": [],
        "coupon_rules": [],
        "gst_slabs": [],
    }


def test_load_valid_configuration():
    config = load_pricing_config()

    assert config["schema_version"] == 1
    assert config["discount_rules"] == []
    assert config["coupon_rules"] == []
    assert config["gst_slabs"] == []


def test_valid_configuration_passes_validation(valid_config):
    validate_pricing_config(valid_config)


def test_non_object_configuration_is_rejected():
    with pytest.raises(ValueError, match="JSON object"):
        validate_pricing_config([])


def test_missing_schema_version_is_rejected(valid_config):
    del valid_config["schema_version"]

    with pytest.raises(ValueError, match="schema_version"):
        validate_pricing_config(valid_config)


def test_missing_discount_rules_is_rejected(valid_config):
    del valid_config["discount_rules"]

    with pytest.raises(ValueError, match="discount_rules"):
        validate_pricing_config(valid_config)


def test_discount_rules_must_be_a_list(valid_config):
    valid_config["discount_rules"] = {}

    with pytest.raises(ValueError, match="discount_rules"):
        validate_pricing_config(valid_config)


def test_unsupported_schema_version_is_rejected(valid_config):
    valid_config["schema_version"] = 2

    with pytest.raises(ValueError, match="Unsupported schema version"):
        validate_pricing_config(valid_config)


def test_boolean_schema_version_is_rejected(valid_config):
    valid_config["schema_version"] = True

    with pytest.raises(ValueError, match="schema_version"):
        validate_pricing_config(valid_config)


def test_invalid_json_is_rejected(tmp_path):
    config_file = tmp_path / "invalid.json"
    config_file.write_text("{ invalid json }", encoding="utf-8")

    with pytest.raises(json.JSONDecodeError):
        load_pricing_config(config_file)


def test_missing_config_file_is_rejected(tmp_path):
    config_file = tmp_path / "missing.json"

    with pytest.raises(FileNotFoundError):
        load_pricing_config(config_file)


# DISCOUNT RULE TESTS

@pytest.fixture
def valid_discount_rule():
    return {
        "id": "MEMBERSHIP_10",
        "name": "Membership Discount",
        "type": "percentage",
        "value": 10,
        "priority": 1,
        "is_active": True,
        "is_exclusive": False,
        "conditions": {},
    }


def test_valid_discount_rule(valid_discount_rule):
    validate_discount_rule(valid_discount_rule)


def test_invalid_discount_type(valid_discount_rule):
    valid_discount_rule["type"] = "invalid"

    with pytest.raises(ValueError, match="Discount type"):
        validate_discount_rule(valid_discount_rule)


def test_percentage_discount_cannot_exceed_100(valid_discount_rule):
    valid_discount_rule["value"] = 150

    with pytest.raises(ValueError, match="cannot exceed 100"):
        validate_discount_rule(valid_discount_rule)


def test_negative_discount_value_is_rejected(valid_discount_rule):
    valid_discount_rule["value"] = -10

    with pytest.raises(ValueError, match="positive finite"):
        validate_discount_rule(valid_discount_rule)


def test_zero_discount_value_is_rejected(valid_discount_rule):
    valid_discount_rule["value"] = 0

    with pytest.raises(ValueError, match="positive finite"):
        validate_discount_rule(valid_discount_rule)


def test_boolean_discount_value_is_rejected(valid_discount_rule):
    valid_discount_rule["value"] = True

    with pytest.raises(ValueError, match="must be a number"):
        validate_discount_rule(valid_discount_rule)


def test_negative_priority_is_rejected(valid_discount_rule):
    valid_discount_rule["priority"] = -1

    with pytest.raises(ValueError, match="cannot be negative"):
        validate_discount_rule(valid_discount_rule)


def test_missing_discount_id_is_rejected(valid_discount_rule):
    del valid_discount_rule["id"]

    with pytest.raises(ValueError, match="Missing required"):
        validate_discount_rule(valid_discount_rule)


def test_empty_discount_id_is_rejected(valid_discount_rule):
    valid_discount_rule["id"] = "   "

    with pytest.raises(ValueError, match="non-empty string"):
        validate_discount_rule(valid_discount_rule)


def test_duplicate_discount_rule_ids_are_rejected(valid_config):
    discount_rule = {
        "id": "MEMBERSHIP_10",
        "name": "Membership Discount",
        "type": "percentage",
        "value": 10,
        "priority": 1,
        "is_active": True,
        "is_exclusive": False,
        "conditions": {},
    }

    valid_config["discount_rules"] = [
        discount_rule,
        discount_rule.copy(),
    ]

    with pytest.raises(ValueError, match="Duplicate discount rule ID"):
        validate_pricing_config(valid_config)


# COUPON RULE TESTS

@pytest.fixture
def valid_coupon_rule():
    return {
        "id": "WELCOME_10",
        "code": "WELCOME10",
        "name": "Welcome Coupon",
        "type": "percentage",
        "value": 10,
        "is_active": True,
        "conditions": {},
    }


def test_valid_coupon_rule(valid_coupon_rule):
    validate_coupon_rule(valid_coupon_rule)


def test_invalid_coupon_type(valid_coupon_rule):
    valid_coupon_rule["type"] = "invalid"

    with pytest.raises(ValueError, match="Coupon type"):
        validate_coupon_rule(valid_coupon_rule)


def test_coupon_percentage_cannot_exceed_100(valid_coupon_rule):
    valid_coupon_rule["value"] = 150

    with pytest.raises(ValueError, match="cannot exceed 100"):
        validate_coupon_rule(valid_coupon_rule)


def test_negative_coupon_value_is_rejected(valid_coupon_rule):
    valid_coupon_rule["value"] = -10

    with pytest.raises(ValueError, match="positive finite"):
        validate_coupon_rule(valid_coupon_rule)


def test_zero_coupon_value_is_rejected(valid_coupon_rule):
    valid_coupon_rule["value"] = 0

    with pytest.raises(ValueError, match="positive finite"):
        validate_coupon_rule(valid_coupon_rule)


def test_boolean_coupon_value_is_rejected(valid_coupon_rule):
    valid_coupon_rule["value"] = True

    with pytest.raises(ValueError, match="must be a number"):
        validate_coupon_rule(valid_coupon_rule)


def test_missing_coupon_code_is_rejected(valid_coupon_rule):
    del valid_coupon_rule["code"]

    with pytest.raises(ValueError, match="Missing required"):
        validate_coupon_rule(valid_coupon_rule)


def test_empty_coupon_code_is_rejected(valid_coupon_rule):
    valid_coupon_rule["code"] = "   "

    with pytest.raises(ValueError, match="non-empty string"):
        validate_coupon_rule(valid_coupon_rule)


def test_duplicate_coupon_rule_ids_are_rejected(valid_config):
    coupon_rule = {
        "id": "WELCOME_10",
        "code": "WELCOME10",
        "name": "Welcome Coupon",
        "type": "percentage",
        "value": 10,
        "is_active": True,
        "conditions": {},
    }

    valid_config["coupon_rules"] = [
        coupon_rule,
        coupon_rule.copy(),
    ]

    with pytest.raises(ValueError, match="Duplicate coupon rule ID"):
        validate_pricing_config(valid_config)


# GST SLAB TESTS

@pytest.fixture
def valid_gst_slab():
    return {
        "id": "GST_5",
        "rate": 5,
    }


def test_valid_gst_slab(valid_gst_slab):
    validate_gst_slab(valid_gst_slab)


def test_invalid_gst_slab_type():
    with pytest.raises(ValueError, match="JSON object"):
        validate_gst_slab([])


def test_missing_gst_slab_id(valid_gst_slab):
    del valid_gst_slab["id"]

    with pytest.raises(ValueError, match="Missing required"):
        validate_gst_slab(valid_gst_slab)


def test_empty_gst_slab_id(valid_gst_slab):
    valid_gst_slab["id"] = "   "

    with pytest.raises(ValueError, match="non-empty string"):
        validate_gst_slab(valid_gst_slab)


def test_negative_gst_rate_is_rejected(valid_gst_slab):
    valid_gst_slab["rate"] = -5

    with pytest.raises(ValueError, match="between 0 and 100"):
        validate_gst_slab(valid_gst_slab)


def test_gst_rate_above_100_is_rejected(valid_gst_slab):
    valid_gst_slab["rate"] = 105

    with pytest.raises(ValueError, match="between 0 and 100"):
        validate_gst_slab(valid_gst_slab)


def test_boolean_gst_rate_is_rejected(valid_gst_slab):
    valid_gst_slab["rate"] = True

    with pytest.raises(ValueError, match="must be a number"):
        validate_gst_slab(valid_gst_slab)


def test_duplicate_gst_slab_ids_are_rejected(valid_config):
    gst_slab = {
        "id": "GST_5",
        "rate": 5,
    }

    valid_config["gst_slabs"] = [
        gst_slab,
        gst_slab.copy(),
    ]

    with pytest.raises(ValueError, match="Duplicate GST slab ID"):
        validate_pricing_config(valid_config)